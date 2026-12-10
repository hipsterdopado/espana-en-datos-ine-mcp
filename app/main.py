import asyncio
import copy
import json
import os
import re
import time
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import ine
from .models import AnalysisResult
from .recipes import RECIPES, Unresolved, route

ROOT = Path(__file__).resolve().parents[1]
TTL = float(os.getenv("CACHE_TTL", "900"))
RATE = int(os.getenv("RATE_PER_MINUTE", "12"))
SLOTS = asyncio.Semaphore(int(os.getenv("CONCURRENT_QUERIES", "3")))
CACHE = OrderedDict()
VISITS = OrderedDict()
MCP_READY = False


@asynccontextmanager
async def lifespan(app):
    global MCP_READY
    if ine.installed():
        try:
            async with asyncio.timeout(5), ine.session() as client:
                MCP_READY = set(ine.TOOLS).issubset({tool.name for tool in (await client.list_tools()).tools})
        except Exception:
            MCP_READY = False
    yield


app = FastAPI(title="España en datos", lifespan=lifespan)
app.add_middleware(CORSMiddleware,
                   allow_origins=[x.strip() for x in os.getenv("CORS_ORIGINS", "").split(",") if x.strip()],
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=3, max_length=400)


@app.get("/health")
def health():
    return {"status": "ok", "mcp": "ready" if MCP_READY else "unavailable"}


@app.get("/api/domains")
def domains():
    return [{"id": r.key, "label": r.label, "indicator": r.indicator, "question": r.example}
            for r in RECIPES]


@app.get("/api/examples")
def examples():
    return json.loads((ROOT / "frontend/examples.json").read_text())


async def classify(question):
    key, model = os.getenv("GEMINI_API_KEY"), os.getenv("LLM_MODEL")
    if os.getenv("LLM_PROVIDER", "none") != "gemini" or not key or not model:
        return None, []
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", model):
        return None, ["Modelo Gemini sin configurar correctamente."]
    try:
        async with httpx.AsyncClient(timeout=4) as client:
            response = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": key},
                json={"contents": [{"parts": [{"text": question}]}], "systemInstruction": {"parts": [
                    {"text": "Clasifica el texto como ipc, epa, population, housing, wages o unknown. "
                             "Si el indicador no es inequívoco usa unknown. Devuelve solo la etiqueta."}
                ]}, "generationConfig": {"temperature": 0, "maxOutputTokens": 32}},
            )
            if response.status_code == 429:
                return None, ["Cuota del LLM agotada. El modo guiado sigue disponible."]
            response.raise_for_status()
            label = response.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            return label if label in {recipe.key for recipe in RECIPES} else None, []
    except (httpx.HTTPError, KeyError, ValueError, IndexError, TypeError):
        return None, ["Gemini no está disponible. Prueba con un indicador del modo guiado."]


def number(value):
    raw = format(Decimal(str(value)).normalize(), "f")
    integer, _, decimals = raw.partition(".")
    sign = "−" if integer.startswith("-") else ""
    whole = f"{abs(int(integer)):,}".replace(",", " ")
    return sign + whole + (f",{decimals}" if decimals else "")


def calculations(rows, intent):
    result = []
    for territory in intent.territories:
        group = [r for r in rows if r["territory"] == territory]
        if len(group) < 2:
            continue
        first, last = group[0], group[-1]
        a, b = Decimal(str(first["value"])), Decimal(str(last["value"]))
        difference = b - a
        unit = "p. p." if last["unit"] == "%" else last["unit"]
        ids = [first["id"], last["id"]]
        result.append({"kind": "difference", "label": f"Cambio del primer al último dato · {territory}",
                       "value": float(difference), "unit": unit, "inputs": ids})
        if a > 0 and last["unit"] != "%":
            result.append({"kind": "relative_change", "label": f"Cambio relativo · {territory}",
                           "value": float(round(difference / a * 100, 4)), "unit": "%", "inputs": ids})
        mean = sum(Decimal(str(row["value"])) for row in group) / len(group)
        result.append({"kind": "mean", "label": f"Media aritmética de las observaciones · {territory}",
                       "value": float(round(mean, 4)), "unit": last["unit"],
                       "inputs": [row["id"] for row in group]})
    period_sets = [{row["period"] for row in rows if row["territory"] == territory}
                   for territory in intent.territories]
    common = set.intersection(*period_sets)
    if len(period_sets) > 1 and common:
        latest = [r for r in rows if r["period"] == max(common)]
        ordered = sorted(latest, key=lambda row: -row["value"])
        high, low = ordered[0], ordered[-1]
        result.append({"kind": "ranking", "label": "Orden territorial en el último periodo común",
                       "period": high["period"], "inputs": [row["id"] for row in ordered]})
        gap = Decimal(str(high["value"])) - Decimal(str(low["value"]))
        result.append({"kind": "territorial_gap", "label": f'Diferencia · {high["territory"]} / {low["territory"]}',
                       "value": float(gap), "unit": "p. p." if high["unit"] == "%" else high["unit"],
                       "inputs": [high["id"], low["id"]]})
    return result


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
    warnings = []
    if intent.open_range and any(max(p)[:4] != str(intent.years[-1]) for p in periods):
        warnings.append("Alguna serie aún no tiene observaciones para el año actual. Se muestra hasta el último dato publicado.")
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
    ).model_dump()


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
    trace, warnings = [], []
    try:
        try:
            intent = route(body.question)
        except Unresolved as exc:
            if exc.status != "ambiguous":
                raise
            hint, warnings = await classify(body.question)
            intent = route(body.question, hint)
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
        async with SLOTS:
            rows, source = await ine.query(intent, trace)
        result = build_result(intent, rows, source, trace)
        CACHE[cache_key] = (time.monotonic() + TTL, result)
        if len(CACHE) > 128:
            CACHE.popitem(last=False)
        return result
    except Unresolved as exc:
        return {"status": exc.status, "answer": str(exc), "interpretation": "", "series": [],
                "table": [], "chart": None, "source": None, "calculations": [],
                "trace": trace, "warnings": warnings}


if os.getenv("SERVE_FRONTEND", "1") == "1":
    app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
