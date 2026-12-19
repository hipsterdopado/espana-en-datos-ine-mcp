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
from starlette.datastructures import UploadFile

from . import ine
from .alerts import AlertCreate
from .analysis import calculate
from .llm import resolve_ambiguous
from .models import AnalysisResult, PeriodSelection
from .recipes import RECIPES, Unresolved, _format_date_range, intent_from_plan, route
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
    # El audio de voz puede pesar hasta 5 MB; el resto sigue en 16 KB.
    limit = 5_000_000 if request.url.path == "/api/voice/ask" else 16_384
    if length and length.isdecimal() and int(length) > limit:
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


class ExplorerDataRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    operation_id: str = Field(min_length=1, max_length=12)
    tv: list[list[str]] = Field(min_length=1, max_length=5)
    nult: int = Field(default=1, ge=1, le=6)


def _rate_limited(request: Request) -> bool:
    """Límite por IP y minuto, compartido por /api/query, el explorador,
    la voz (API de pago por uso) y la comprobación de alertas."""
    now = time.monotonic()
    ip = request.client.host if request.client else "unknown"
    if ip not in VISITS and len(VISITS) >= 4096:
        VISITS.popitem(last=False)
    visits = VISITS.setdefault(ip, deque())
    VISITS.move_to_end(ip)
    while visits and now - visits[0] >= 60:
        visits.popleft()
    if len(visits) >= RATE:
        return True
    visits.append(now)
    return False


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
                           "title": intent.indicator_label},
        source=source, calculations=metrics, warnings=warnings, trace=trace,
        plan=intent.resolved.plan.model_dump(mode="json") if intent.resolved else None,
    ).model_dump()


async def query_mcp(intent, trace, request):
    async with SLOTS:
        rows, source = await ine.query(intent, trace)
    request.app.state.mcp_last_query_success = time.monotonic()
    request.app.state.mcp_ready = True
    return rows, source


DEFAULT_TERRITORY_WARNING = ("Sin territorio en la pregunta: se muestra el dato "
                             "de España (media nacional).")


def _with_default_warning(payload, question, intent):
    """Etiqueta el territorio por defecto cuando la pregunta no lo dice.

    La media nacional es el ámbito por defecto, pero la respuesta tiene
    que decirlo: si la pregunta mencionaba España (o el plan viene de un
    seguimiento con otro territorio), no hay nada que advertir. Se aplica
    sobre una copia: la caché guarda el resultado limpio.
    """
    from .recipes import mentioned_territory_values

    if intent.territories == ("España",) and not mentioned_territory_values(question):
        return {**payload, "warnings": [*payload.get("warnings", []), DEFAULT_TERRITORY_WARNING]}
    return payload


def _indicator_label(intent):
    """Etiqueta completa del indicador, con el desglose («... · Alimentos y
    bebidas no alcohólicas»), como la primera parte de `interpretation`."""
    detail = " · ".join(item.value for item in (intent.resolved.plan.breakdowns if intent.resolved else ())
                        if item.dimension not in ("Tipo de dato", "Medidas y percentiles")
                        or item.value not in ("Variación mensual", "Mediana"))
    return intent.indicator_label + (f" · {detail}" if detail else "")


def _requested_period_text(intent):
    """El periodo pedido, en llano: «2026», «2024 y 2025» o «marzo a junio de 2024»."""
    if intent.date_range is not None:
        return _format_date_range(*intent.date_range, open_range=intent.open_range)
    if intent.years:
        if intent.open_range:
            return f"desde {intent.years[0]}"
        return " y ".join(map(str, intent.years))
    return ""


def _format_latest_period(period, frequency):
    """El periodo del último dato, en llano: «2025» o «noviembre de 2026»."""
    if frequency == "Anual":
        return period[:4]
    return _format_date_range(period, period)


async def _latest_available(intent, trace, request):
    """La misma consulta sin restricción de periodo: los últimos datos
    publicados para ese indicador y territorio, o None si tampoco hay.

    Solo se reintenta cuando la pregunta pedía un periodo concreto; si ya
    pedía lo último, no hay nada que relajar. Un solo intento, sin caché:
    es el camino de excepción del `no_data`, y cualquier fallo del
    reintento devuelve None en vez de romper la respuesta.
    """
    if intent.resolved is None:
        return None
    if not intent.years and intent.date_range is None:
        return None
    if SLOTS.locked():
        return None
    relaxed_plan = intent.resolved.plan.model_copy(update={"period": PeriodSelection()})
    try:
        relaxed = intent_from_plan(relaxed_plan)
        rows, source = await query_mcp(relaxed, trace, request)
        return build_result(relaxed, rows, source, trace)
    except Exception:
        return None


async def _no_data_result(intent, trace, warnings, request):
    """Respuesta en llano para un `no_data`.

    El texto técnico del MCP no llega nunca al usuario: la causa real suele
    ser que el periodo pedido aún no está publicado (una tabla anual no
    tiene 2026 hasta febrero del año siguiente), y eso se dice así. Cuando
    existe, se ofrece el último dato publicado para ese mismo indicador y
    territorio. El `status` se mantiene en `no_data` (las alertas lo tratan
    como «sin dato nuevo») y el `plan` es el de la pregunta original, para
    que un seguimiento («¿Y en 2025?») herede indicador y territorio.
    """
    territories = ", ".join(intent.territories)
    requested = _requested_period_text(intent)
    period_text = f" en {requested}" if requested else ""
    plan = intent.resolved.plan.model_dump(mode="json") if intent.resolved else None
    latest = await _latest_available(intent, trace, request)
    if latest is not None and latest.get("table"):
        table = latest["table"]
        latest_rows = []
        for territory in intent.territories:
            rows = [row for row in table if row["territory"] == territory]
            if rows:
                latest_rows.append(max(rows, key=lambda row: row["period"]))
        if latest_rows:
            frequency = intent.resolved.frequency if intent.resolved else None
            requested_end = None
            if intent.years:
                requested_end = max(intent.years)
            elif intent.date_range is not None:
                requested_end = int(intent.date_range[1][:4])
            if requested_end is not None and all(int(row["period"][:4]) < requested_end
                                                 for row in latest_rows):
                headline = f"Para {territories}, el dato de {requested} aún no está publicado."
            else:
                headline = (f"El INE no tiene datos de {_indicator_label(intent)} "
                            f"para {territories}{period_text}.")
            if len(latest_rows) == 1:
                row = latest_rows[0]
                latest_text = (f"El último disponible es "
                               f"{_format_latest_period(row['period'], frequency)}: "
                               f"{number(row['value'])} {row['unit']}.")
            else:
                bits = " · ".join(
                    f"{row['territory']}: {number(row['value'])} {row['unit']} "
                    f"({_format_latest_period(row['period'], frequency)})" for row in latest_rows)
                latest_text = f"Los últimos disponibles son: {bits}."
            return {**latest, "status": "no_data", "answer": f"{headline} {latest_text}",
                    "warnings": [*latest.get("warnings", []), *warnings], "plan": plan}
    answer = (f"El INE no tiene datos de {_indicator_label(intent)} para {territories}{period_text}. "
              "Prueba con otro periodo o territorio.")
    return {"status": "no_data", "answer": answer, "interpretation": "", "series": [],
            "table": [], "chart": None, "source": None, "calculations": [],
            "trace": trace, "warnings": warnings, "plan": plan}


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
            # Fallo de cobertura con plan concreto (p. ej. el seguimiento
            # «Y Alcalá de Henares?»): preguntar por el ámbito más cercano
            # ANTES de que el LLM pueda volver a proponer el territorio
            # anterior — la fidelidad lo permite en seguimientos — y
            # repetir la respuesta vieja.
            if exc.status == "unsupported" and getattr(exc, "plan", None) is not None:
                from .recipes import nearest_question
                found = nearest_question(exc.plan)
                if found is not None:
                    text, pending = found
                    return {"status": "unsupported", "answer": text, "interpretation": "",
                            "series": [], "table": [], "chart": None, "source": None,
                            "calculations": [], "trace": trace, "warnings": warnings,
                            "plan": pending.model_dump(mode="json")}
            # Las frases cortas («IPC noviembre») las rechaza el enrutador
            # antes de que el planificador las vea. Si el LLM propone un
            # plan, pasa por la misma validación determinista de siempre
            # (fidelidad, registro de capacidades y guardas); si no hay LLM
            # o el plan no valida, se mantiene la respuesta original.
            # Si el plan era concreto pero el indicador no se publica en
            # ese ámbito, se pregunta por el más cercano en vez de la
            # respuesta genérica.
            attempted = []
            intent, warnings = await resolve_ambiguous(question, previous, attempted)
            if intent is None:
                candidate = getattr(exc, "plan", None) or (attempted[0] if attempted else None)
                if candidate is not None:
                    from .recipes import nearest_question
                    found = nearest_question(candidate)
                    if found is not None:
                        text, pending = found
                        return {"status": "unsupported", "answer": text, "interpretation": "",
                                "series": [], "table": [], "chart": None, "source": None,
                                "calculations": [], "trace": trace, "warnings": warnings,
                                "plan": pending.model_dump(mode="json")}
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
                return _with_default_warning(payload, question, intent)
            del CACHE[cache_key]
        if SLOTS.locked():
            raise Unresolved("busy", "El servicio está atendiendo otras consultas. Inténtalo en unos segundos.")
        try:
            rows, source = await query_mcp(intent, trace, request)
        except Unresolved as exc:
            if exc.status == "no_data":
                return await _no_data_result(intent, trace, warnings, request)
            raise
        result = build_result(intent, rows, source, trace)
        CACHE[cache_key] = (time.monotonic() + TTL, result)
        if len(CACHE) > 128:
            CACHE.popitem(last=False)
        return _with_default_warning(result, question, intent)
    except Unresolved as exc:
        answer = str(exc)
        if exc.status == "no_data":
            # Red de seguridad: el texto técnico del MCP no llega nunca al
            # usuario tal cual. El camino normal lo traduce en _no_data_result.
            answer = "El INE no tiene datos para esa selección. Prueba con otro periodo o territorio."
        return {"status": exc.status, "answer": answer, "interpretation": "", "series": [],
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
    if _rate_limited(request):
        return JSONResponse({"status": "rate_limited", "answer": "Hay demasiadas consultas. Inténtalo en un minuto."},
                            status_code=429, headers={"Retry-After": "60"})
    return await execute_query(body.question, request, context=body.context,
                               plan_override=body.plan_override, reset_context=body.reset_context)


EXPLORER_WARNING = ("Explorador del catálogo: datos sin verificar. Sirven para descubrir "
                    "qué publica el INE, no para afirmar cifras: ningún resultado de "
                    "aquí pasa por el registro de capacidades ni por el verificador.")


def _explorer_response(payload):
    return {"status": "ok", "verified": False, "warning": EXPLORER_WARNING, **payload}


@app.get("/api/explorer/operations")
async def explorer_operations(request: Request, q: str | None = None):
    if _rate_limited(request):
        return JSONResponse({"status": "rate_limited", "answer": "Hay demasiadas consultas. Inténtalo en un minuto."},
                            status_code=429, headers={"Retry-After": "60"})
    from . import explorer

    try:
        operations = await explorer.list_operations(q)
    except Unresolved as exc:
        return {"status": exc.status, "answer": str(exc), "verified": False}
    return _explorer_response({"operations": operations})


@app.get("/api/explorer/operations/{operation_id}/tables")
async def explorer_tables(request: Request, operation_id: str, q: str | None = None, top_n: int = 100):
    if _rate_limited(request):
        return JSONResponse({"status": "rate_limited", "answer": "Hay demasiadas consultas. Inténtalo en un minuto."},
                            status_code=429, headers={"Retry-After": "60"})
    from . import explorer

    try:
        tables = await explorer.list_tables(operation_id, q, top_n)
    except Unresolved as exc:
        return {"status": exc.status, "answer": str(exc), "verified": False}
    return _explorer_response({"tables": tables})


@app.get("/api/explorer/tables/{table_id}/groups")
async def explorer_groups(request: Request, table_id: str, operation_id: str):
    if _rate_limited(request):
        return JSONResponse({"status": "rate_limited", "answer": "Hay demasiadas consultas. Inténtalo en un minuto."},
                            status_code=429, headers={"Retry-After": "60"})
    from . import explorer

    try:
        groups = await explorer.list_groups(operation_id, table_id)
    except Unresolved as exc:
        return {"status": exc.status, "answer": str(exc), "verified": False}
    return _explorer_response({"groups": groups})


@app.get("/api/explorer/tables/{table_id}/values")
async def explorer_values(request: Request, table_id: str, operation_id: str, group_id: str,
                          q: str | None = None, top_n: int = 100):
    if _rate_limited(request):
        return JSONResponse({"status": "rate_limited", "answer": "Hay demasiadas consultas. Inténtalo en un minuto."},
                            status_code=429, headers={"Retry-After": "60"})
    from . import explorer

    try:
        values = await explorer.list_values(operation_id, table_id, group_id, q, top_n)
    except Unresolved as exc:
        return {"status": exc.status, "answer": str(exc), "verified": False}
    return _explorer_response({"values": values})


@app.post("/api/explorer/tables/{table_id}/data")
async def explorer_data(request: Request, table_id: str, body: ExplorerDataRequest):
    if _rate_limited(request):
        return JSONResponse({"status": "rate_limited", "answer": "Hay demasiadas consultas. Inténtalo en un minuto."},
                            status_code=429, headers={"Retry-After": "60"})
    from . import explorer

    try:
        series = await explorer.preview_data(body.operation_id, table_id, body.tv, body.nult)
    except Unresolved as exc:
        return {"status": exc.status, "answer": str(exc), "verified": False}
    return _explorer_response({"series": series})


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


@app.get("/api/alerts")
def alerts_list():
    from . import alerts

    return {"status": "ok", "alerts": [item.model_dump(mode="json") for item in alerts.list_alerts()]}


@app.post("/api/alerts")
async def alerts_create(body: AlertCreate, request: Request):
    from . import alerts

    try:
        # La pregunta debe resolverse contra el registro antes de guardarla.
        route(body.question)
    except Unresolved as exc:
        return JSONResponse({"status": exc.status, "answer": str(exc)}, status_code=422)
    try:
        alert = alerts.create_alert(body)
    except ValueError as exc:
        return JSONResponse({"status": "unsupported", "answer": str(exc)}, status_code=422)
    return {"status": "ok", "alert": alert.model_dump(mode="json")}


@app.delete("/api/alerts/{alert_id}")
def alerts_delete(alert_id: str):
    from . import alerts

    if not alerts.delete_alert(alert_id):
        return JSONResponse({"status": "no_data", "answer": "No existe una alerta con ese identificador."},
                            status_code=404)
    return {"status": "ok"}


@app.post("/api/alerts/check")
async def alerts_check(request: Request):
    if _rate_limited(request):
        return JSONResponse({"status": "rate_limited", "answer": "Hay demasiadas consultas. Inténtalo en un minuto."},
                            status_code=429, headers={"Retry-After": "60"})
    from . import alerts

    result = await alerts.check_alerts(execute_query, request)
    return {"status": "ok", "delivery": "pending",
            "note": ("Las alertas vencidas se devuelven sin enviar: el envío por "
                     "Telegram o WhatsApp lo hace el proceso documentado en docs/alertas.md."),
            **result}


@app.get("/api/voice/status")
def voice_status():
    from . import voice

    return {"status": "ok", **voice.status()}


@app.post("/api/voice/ask")
async def voice_ask(request: Request):
    """Pregunta por voz: transcribe con ElevenLabs y responde el pipeline."""
    if _rate_limited(request):
        return JSONResponse({"status": "rate_limited", "answer": "Hay demasiadas consultas. Inténtalo en un minuto."},
                            status_code=429, headers={"Retry-After": "60"})
    from . import voice

    try:
        form = await request.form()
    except Exception:
        return JSONResponse({"status": "unsupported", "answer": "No se recibió el audio."},
                            status_code=400)
    upload = form.get("audio")
    if not isinstance(upload, UploadFile):
        return JSONResponse({"status": "unsupported", "answer": "Falta el campo de audio."},
                            status_code=400)
    try:
        audio = await upload.read()
        text = await voice.transcribe(audio, upload.filename or "pregunta.webm")
    except voice.VoiceUnavailable as exc:
        return JSONResponse({"status": "voice_unavailable", "answer": str(exc)}, status_code=503)
    except voice.VoiceError as exc:
        return JSONResponse({"status": "voice_error", "answer": str(exc)}, status_code=502)
    if len(text) > 400:
        return {"status": "unsupported", "answer": "La pregunta transcrita es demasiado larga.",
                "transcript": text}
    result = await execute_query(text, request)
    return {"status": "ok", "transcript": text, "result": result}


class VoiceSpeakRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    answer: str = Field(min_length=1, max_length=2000)
    interpretation: str = Field(default="", max_length=2000)


@app.post("/api/voice/speak")
async def voice_speak(body: VoiceSpeakRequest, request: Request):
    """Sintetiza el resumen hablado de un resultado ya validado."""
    if _rate_limited(request):
        return JSONResponse({"status": "rate_limited", "answer": "Hay demasiadas consultas. Inténtalo en un minuto."},
                            status_code=429, headers={"Retry-After": "60"})
    from fastapi.responses import Response

    from . import voice

    try:
        audio = await voice.speak(voice.spoken_summary(body.model_dump()))
    except voice.VoiceUnavailable as exc:
        return JSONResponse({"status": "voice_unavailable", "answer": str(exc)}, status_code=503)
    except voice.VoiceError as exc:
        return JSONResponse({"status": "voice_error", "answer": str(exc)}, status_code=502)
    return Response(content=audio, media_type="audio/mpeg")


@app.get("/whatsapp/webhook")
async def whatsapp_verify(request: Request):
    """Verificación del webhook de Meta: devuelve el challenge si el token coincide."""
    from fastapi.responses import PlainTextResponse

    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    expected = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
    if mode == "subscribe" and expected and token == expected and challenge:
        return PlainTextResponse(challenge)
    return JSONResponse({"ok": False}, status_code=403)


@app.post("/whatsapp/webhook")
async def whatsapp_webhook(request: Request):
    """Webhook de WhatsApp. Sin el secreto de la app no se procesa nada (403)."""
    from . import whatsapp

    secret = os.getenv("WHATSAPP_APP_SECRET", "")
    body = await request.body()
    header = request.headers.get("X-Hub-Signature-256", "")
    if not secret or not whatsapp.verify_signature(secret, body, header):
        return JSONResponse({"ok": False}, status_code=403)
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"ok": False}, status_code=400)
    if not isinstance(payload, dict):
        return {"ok": True}
    await whatsapp.handle_update(payload, request)
    return {"ok": True}


if os.getenv("SERVE_FRONTEND", "1") == "1":
    app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
