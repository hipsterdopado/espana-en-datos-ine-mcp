import asyncio
import copy
import json
import logging
import os
import time
from collections import OrderedDict, deque
from contextlib import asynccontextmanager, suppress
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import ine
from .analysis import calculate
from .llm import resolve_ambiguous
from .models import AnalysisResult
from .recipes import RECIPES, Unresolved, intent_from_plan, route
from .verifier import detect_indicators, verify_claim, verify_multi_indicator

ROOT = Path(__file__).resolve().parents[1]
TTL = float(os.getenv("CACHE_TTL", "900"))
RATE = int(os.getenv("RATE_PER_MINUTE", "12"))
SLOTS = asyncio.Semaphore(int(os.getenv("CONCURRENT_QUERIES", "3")))
CACHE = OrderedDict()
VISITS = OrderedDict()
LOGGER = logging.getLogger(__name__)
MCP_PROBE_TIMEOUT = 20
MCP_RETRY_INTERVAL = 30
MCP_RECHECK_INTERVAL = 120


async def probe_mcp():
    if not ine.installed():
        LOGGER.warning("MCP health probe failed: executable not installed")
        return False
    try:
        async with asyncio.timeout(MCP_PROBE_TIMEOUT), ine.session() as client:
            tools = await client.list_tools()
    except Exception as exc:
        # SDK task groups can wrap the underlying exception. Log its type only.
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        LOGGER.warning("MCP health probe failed: %s", type(exc).__name__)
        return False
    missing = set(ine.TOOLS) - {tool.name for tool in tools.tools}
    if missing:
        LOGGER.warning("MCP health probe failed: missing expected tools: %s", ", ".join(sorted(missing)))
    return not missing


async def monitor_mcp(state):
    while True:
        started = time.monotonic()
        ready = await probe_mcp()
        # A failed probe must not overwrite a successful query completed while it ran.
        if ready or getattr(state, "mcp_last_query_success", 0) <= started:
            state.mcp_ready = ready
        await asyncio.sleep(MCP_RECHECK_INTERVAL if ready else MCP_RETRY_INTERVAL)


@asynccontextmanager
async def lifespan(app):
    app.state.mcp_ready = False
    app.state.mcp_last_query_success = 0
    monitor = asyncio.create_task(monitor_mcp(app.state))
    try:
        yield
    finally:
        monitor.cancel()
        with suppress(asyncio.CancelledError):
            await monitor


app = FastAPI(title="España en datos", lifespan=lifespan)
app.add_middleware(CORSMiddleware,
                   allow_origins=[x.strip() for x in os.getenv("CORS_ORIGINS", "").split(",") if x.strip()],
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


@app.middleware("http")
async def security_headers(request, call_next):
    length = request.headers.get("content-length")
    if length and length.isdecimal() and int(length) > 16_384:
        return JSONResponse({"status": "request_too_large", "answer": "La solicitud es demasiado grande."},
                            status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=3, max_length=400)
    context: dict | None = None
    reset_context: bool = False
    plan_override: dict | None = None


class ClaimRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    claim: str = Field(min_length=3, max_length=800)


@app.get("/health")
async def health(request: Request):
    ready = getattr(request.app.state, "mcp_ready", False)
    return {"status": "ok", "mcp": "ready" if ready else "unavailable"}


@app.get("/api/domains")
def domains():
    return [{"id": r.key, "label": r.label, "indicator": r.indicator, "question": r.example}
            for r in RECIPES]


@app.get("/api/examples")
def examples():
    return json.loads((ROOT / "frontend/examples.json").read_text())


def number(value):
    raw = format(Decimal(str(value)).normalize(), "f")
    integer, _, decimals = raw.partition(".")
    sign = "−" if integer.startswith("-") else ""
    whole = f"{abs(int(integer)):,}".replace(",", " ")
    return sign + whole + (f",{decimals}" if decimals else "")


def calculations(rows, intent):
    return calculate(rows, intent)


def base_change_warning(intent):
    """Advierte si la ventana cruza un cambio de base o metodología."""
    from .capabilities import REGISTRY

    window = REGISTRY.windows.get(intent.recipe.key)
    if window is None:
        return None
    if intent.date_range:
        start_year, end_year = int(intent.date_range[0][:4]), int(intent.date_range[1][:4])
    elif intent.years:
        start_year, end_year = intent.years[0], intent.years[-1]
    else:
        return None
    crossed = [year for year in window.base_changes if start_year < year <= end_year]
    if not crossed:
        return None
    years = ", ".join(map(str, crossed))
    return (f"La ventana cruza un cambio de base o de metodología ({years}) en "
            f"{intent.recipe.label.lower()}: el INE enlaza la serie, pero la "
            "metodología puede haber cambiado.")


def build_result(intent, rows, source, trace):
    latest = [next(r for r in reversed(rows) if r["territory"] == territory)
              for territory in intent.territories]
    periods = [{r["period"] for r in rows if r["territory"] == territory} for territory in intent.territories]
    common = set.intersection(*periods)
    if common:
        latest = [r for r in rows if r["period"] == max(common)]
    lines = [f'{r["territory"]}: {number(r["value"])} {r["unit"]} ({r["period"]})' for r in latest]
    metrics = calculations(rows, intent)
    primary = next((metric for metric in metrics if metric["kind"] == "territorial_gap"), None)
    if primary is None and len(intent.territories) == 1:
        primary = next((metric for metric in metrics if metric["kind"] == "difference"), None)
    answer = " · ".join(lines) + "."
    if primary:
        answer += f' {primary["label"]}: {number(primary["value"])} {primary["unit"]}'.rstrip(".") + "."
    warnings = list(intent.resolved.compatibility) if intent.resolved else []
    base_warning = base_change_warning(intent)
    if base_warning:
        warnings.append(base_warning)
    if intent.open_range and intent.years and any(max(p)[:4] != str(intent.years[-1]) for p in periods):
        warnings.append("Alguna serie aún no tiene observaciones para el año actual. Se muestra hasta el último dato publicado.")
    if intent.open_range and intent.date_range and any(max(p) < intent.date_range[1] for p in periods):
        warnings.append("Alguna serie aún no tiene observaciones hasta el mes actual. Se muestra hasta el último dato publicado.")
    if len(periods) > 1 and any(p != periods[0] for p in periods):
        warnings.append("Las series cubren periodos distintos. Las comparaciones territoriales usan únicamente fechas comunes.")
    return AnalysisResult(
        status="ok", answer=answer, interpretation=intent.interpretation,
        answer_inputs=[r["id"] for r in latest] + (primary["inputs"] if primary else []),
        series=[{"name": t, "points": [r for r in rows if r["territory"] == t]}
                for t in intent.territories],
        table=rows, chart={"type": "line" if any(len(p) > 1 for p in periods) else "bar",
                           "title": intent.recipe.indicator},
        source=source, calculations=metrics, warnings=warnings, trace=trace,
        plan=intent.resolved.plan.model_dump(mode="json") if intent.resolved else None,
    ).model_dump()


async def query_mcp(intent, trace, request):
    async with SLOTS:
        rows, source = await ine.query(intent, trace)
    request.app.state.mcp_last_query_success = time.monotonic()
    request.app.state.mcp_ready = True
    return rows, source


async def execute_query(question: str, request: Request, context: dict | None = None,
                      plan_override: dict | None = None, reset_context: bool = False) -> dict:
    """Pipeline completo de una pregunta, reutilizable por /api/query y Telegram.

    Devuelve el mismo dict de resultado que la API web (ok, ambiguous,
    unsupported, no_data, ine_error...). No aplica límite de ritmo: eso lo
    hace cada entrada (la API por IP, Telegram por chat).
    """
    now = time.monotonic()
    trace, warnings, previous = [], [], None
    try:
        try:
            from .models import QueryPlan
            previous = None if reset_context or not context else QueryPlan.model_validate(context)
            intent = (intent_from_plan(QueryPlan.model_validate(plan_override))
                      if plan_override else route(question, previous_plan=previous))
        except Unresolved as exc:
            if plan_override is not None:
                raise
            # Las frases cortas («IPC noviembre») las rechaza el enrutador
            # antes de que el planificador las vea. Si el LLM propone un
            # plan, pasa por la misma validación determinista de siempre
            # (fidelidad, registro de capacidades y guardas); si no hay LLM
            # o el plan no valida, se mantiene la respuesta original.
            intent, warnings = await resolve_ambiguous(question, previous)
            if intent is None:
                raise exc
        if intent.resolved is None:
            raise Unresolved("ine_error", "La consulta no tiene un plan validado.")
        cache_key = intent.resolved.cache_key
        if cache_key in CACHE:
            expiry, payload = CACHE[cache_key]
            if expiry > now:
                CACHE.move_to_end(cache_key)
                payload = copy.deepcopy(payload)
                payload["source"]["cached"] = True
                return payload
            del CACHE[cache_key]
        if SLOTS.locked():
            raise Unresolved("busy", "El servicio está atendiendo otras consultas. Inténtalo en unos segundos.")
        rows, source = await query_mcp(intent, trace, request)
        result = build_result(intent, rows, source, trace)
        CACHE[cache_key] = (time.monotonic() + TTL, result)
        if len(CACHE) > 128:
            CACHE.popitem(last=False)
        return result
    except Unresolved as exc:
        return {"status": exc.status, "answer": str(exc), "interpretation": "", "series": [],
                "table": [], "chart": None, "source": None, "calculations": [],
                "trace": trace, "warnings": warnings,
                "plan": previous.model_dump(mode="json") if previous is not None else None}
    except ValidationError:
        return {"status": "ambiguous", "answer": "El plan editado contiene valores incompatibles.",
                "interpretation": "", "series": [], "table": [], "chart": None,
                "source": None, "calculations": [], "trace": trace, "warnings": warnings,
                "plan": previous.model_dump(mode="json") if previous is not None else None}


@app.post("/api/query")
async def query(body: Question, request: Request):
    now = time.monotonic()
    ip = request.client.host if request.client else "unknown"
    if ip not in VISITS and len(VISITS) >= 4096:
        VISITS.popitem(last=False)
    visits = VISITS.setdefault(ip, deque())
    VISITS.move_to_end(ip)
    while visits and now - visits[0] >= 60:
        visits.popleft()
    if len(visits) >= RATE:
        return JSONResponse({"status": "rate_limited", "answer": "Hay demasiadas consultas. Inténtalo en un minuto."},
                            status_code=429, headers={"Retry-After": "60"})
    visits.append(now)
    return await execute_query(body.question, request, context=body.context,
                               plan_override=body.plan_override, reset_context=body.reset_context)


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request):
    """Webhook de Telegram. Sin el secreto no se procesa nada (403).

    Telegram reintenta si no recibe un 200, así que la respuesta se envía
    solo después de procesar el update; las consultas al INE pueden tardar
    unos segundos por el arranque del MCP.
    """
    import hmac

    from . import telegram

    secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
    header = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not secret or not hmac.compare_digest(header, secret):
        return JSONResponse({"ok": False}, status_code=403)
    try:
        update = await request.json()
    except Exception:
        return JSONResponse({"ok": False}, status_code=400)
    if not isinstance(update, dict):
        return {"ok": True}
    await telegram.handle_update(update, request)
    return {"ok": True}


@app.post("/api/verify")
async def verify(body: ClaimRequest, request: Request):
    trace = []
    try:
        indicators = detect_indicators(body.claim)
        if len(indicators) >= 2:
            # Verificador multi-indicador (Fase 4): una consulta por
            # indicador, cada una con su propio contrato, y un veredicto
            # conjunto sobre todas las cifras de la afirmación.
            results = []
            for key in indicators:
                intent = route(body.claim, hint=key)
                if SLOTS.locked():
                    raise Unresolved("busy", "El servicio está atendiendo otras consultas.")
                rows, source = await query_mcp(intent, trace, request)
                results.append(build_result(intent, rows, source, trace))
            verdict = verify_multi_indicator(body.claim, results)
            return {**verdict.model_dump(mode="json"), "status": "ok", "result": results}
        intent = route(body.claim)
        if SLOTS.locked():
            raise Unresolved("busy", "El servicio está atendiendo otras consultas.")
        rows, source = await query_mcp(intent, trace, request)
        result = build_result(intent, rows, source, trace)
        verdict = verify_claim(body.claim, result)
        return {**verdict.model_dump(mode="json"), "status": "ok", "result": result}
    except Unresolved as exc:
        verdict = {"claim": body.claim, "verdict": "no_verificable", "explanation": str(exc),
                   "observation_ids": [], "calculation_ids": []}
        return {**verdict, "status": exc.status, "result": None}


if os.getenv("SERVE_FRONTEND", "1") == "1":
    app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
