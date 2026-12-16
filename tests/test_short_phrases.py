"""Frases cortas: cuando el enrutador determinista rechaza una pregunta,
el planificador LLM puede traducirla a un plan validado.

Sin LLM, o si el plan no valida, se mantiene exactamente la respuesta
``unsupported`` original. Las guardas no se relajan: predicciones, años
futuros y territorios inventados se siguen rechazando.
"""

import asyncio
import json

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app import ine, llm, main
from app.models import PeriodSelection, QueryPlan
from app.recipes import intent_from_plan

ACCOUNT_ID = "0123456789abcdef0123456789abcdef"


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "none")
    main.CACHE.clear()
    main.VISITS.clear()
    yield
    main.CACHE.clear()
    main.VISITS.clear()


def post_question(question, **extra):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            return await client.post("/api/query", json={"question": question, **extra})

    return asyncio.run(send())


def ipc_rows():
    return [{"id": f"o{i}", "territory": "España", "period": f"2026-{month:02d}-01",
             "value": value, "unit": "%", "status": "Definitivo"}
            for i, (month, value) in enumerate(
                [(1, 2.3), (2, 2.3), (3, 3.4), (4, 3.2), (5, 3.2), (6, 3.2),
                 (7, 3.6), (8, 4.3), (9, 4.9), (10, 4.9), (11, 4.0)], start=1)]


def source_for(table):
    return {"url": f"https://www.ine.es/jaxiT3/Tabla.htm?t={table}", "operation": "test",
            "table": table, "period": "2026", "filter_ids": {}, "retrieved_at": "2026-12-15T00:00:00+00:00",
            "cached": False}


def install_fake_query(monkeypatch, rows, table):
    async def fake_query(intent, trace):
        return rows, source_for(table)

    monkeypatch.setattr(ine, "query", fake_query)


def install_fake_planner(monkeypatch, plan):
    calls = []

    async def fake_resolve(question, previous=None):
        calls.append(question)
        return intent_from_plan(plan), []

    monkeypatch.setattr(main, "resolve_ambiguous", fake_resolve)
    return calls


def ipc_plan(years=(2026,)):
    return QueryPlan(indicator="ipc", territories=("España",), territorial_level="national",
                     period=PeriodSelection(years=years, count=1),
                     analyses=("latest", "series"))


def test_short_ipc_month_resolves_deterministically(monkeypatch):
    # Fase 4: «IPC noviembre 2026» ya lo resuelve el enrutador determinista
    # con un rango mensual; el planificador no llega a intervenir.
    calls = install_fake_planner(monkeypatch, ipc_plan((2026,)))
    install_fake_query(monkeypatch, ipc_rows(), "79181")
    response = post_question("IPC noviembre 2026")
    assert response.status_code == 200
    assert calls == []
    body = response.json()
    assert body["status"] == "ok"
    assert body["answer"].startswith("España: 4 % (2026-11-01)")
    assert "Variación anual del IPC" in body["interpretation"]
    assert body["source"]["url"] == "https://www.ine.es/jaxiT3/Tabla.htm?t=79181"


def test_short_ipc_month_without_year_resolves_to_latest(monkeypatch):
    # Sin año, el mes es relleno y la pregunta equivale al último IPC.
    calls = install_fake_planner(monkeypatch, ipc_plan(()))
    install_fake_query(monkeypatch, ipc_rows(), "79181")
    response = post_question("IPC noviembre")
    assert response.status_code == 200
    assert calls == []
    body = response.json()
    assert body["status"] == "ok"
    assert body["answer"].startswith("España: 4 % (2026-11-01)")


def test_short_epa_question_needs_no_planner(monkeypatch):
    calls = install_fake_planner(monkeypatch, ipc_plan())
    install_fake_query(monkeypatch, [{"id": "o1", "territory": "Andalucía", "period": "2024-01-01",
                                      "value": 15.5, "unit": "%", "status": "Definitivo"}], "72988")
    response = post_question("paro Andalucía")
    assert response.status_code == 200
    assert calls == []
    body = response.json()
    assert body["status"] == "ok"
    assert body["answer"].startswith("Andalucía: 15,5 % (2024-01-01)")


def test_short_population_question_needs_no_planner(monkeypatch):
    calls = install_fake_planner(monkeypatch, ipc_plan())
    install_fake_query(monkeypatch, [{"id": "o1", "territory": "Madrid", "period": "2025-10-01",
                                      "value": 7000000, "unit": "personas",
                                      "status": "Definitivo"}], "59583")
    response = post_question("población Madrid")
    assert response.status_code == 200
    assert calls == []
    body = response.json()
    assert body["status"] == "ok"
    assert "Madrid:" in body["answer"]
    assert "personas (2025-10-01)" in body["answer"]


def test_planner_unknown_keeps_original_unsupported(monkeypatch):
    async def unknown_resolve(question, previous=None):
        return None, []

    monkeypatch.setattr(main, "resolve_ambiguous", unknown_resolve)
    queried = []

    async def failing_query(intent, trace):
        queried.append(intent)
        raise AssertionError("no debe consultar el INE")

    monkeypatch.setattr(ine, "query", failing_query)
    response = post_question("Predice el IPC de España")
    assert response.status_code == 200
    assert queried == []
    body = response.json()
    assert body["status"] == "unsupported"
    assert body["answer"] == "Solo se consultan observaciones publicadas por el INE."


def test_no_llm_provider_keeps_original_unsupported(monkeypatch):
    # resolve_ambiguous real, con LLM_PROVIDER=none: no hay planificador.
    queried = []

    async def failing_query(intent, trace):
        queried.append(intent)
        raise AssertionError("no debe consultar el INE")

    monkeypatch.setattr(ine, "query", failing_query)
    response = post_question("Predice el IPC de España")
    assert response.status_code == 200
    assert queried == []
    body = response.json()
    assert body["status"] == "unsupported"
    assert body["answer"] == "Solo se consultan observaciones publicadas por el INE."


def test_short_prediction_still_rejected(monkeypatch):
    async def unknown_resolve(question, previous=None):
        return None, []

    monkeypatch.setattr(main, "resolve_ambiguous", unknown_resolve)
    response = post_question("IPC mañana")
    body = response.json()
    assert body["status"] == "unsupported"
    assert body["answer"] == "Solo se consultan observaciones publicadas por el INE."


def test_plan_override_is_not_sent_to_planner(monkeypatch):
    calls = install_fake_planner(monkeypatch, ipc_plan((2026,)))
    install_fake_query(monkeypatch, ipc_rows(), "79181")
    response = post_question("¿Cuánto subió el IPC en España en 2026?", plan_override={
        "indicator": "ipc", "territories": ["España"], "territorial_level": "national",
        "breakdowns": [{"dimension": "Grupos ECOICOP ver.2", "value": "Inventado"}],
        "period": {"years": [2026], "count": 1, "open_range": False, "frequency": None},
        "comparison": False, "ranking": False, "analyses": ["latest", "series"]})
    assert response.status_code == 200
    assert calls == []
    body = response.json()
    assert body["status"] == "unsupported"


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("error", request=None, response=None)


def install_fake_client(monkeypatch, handler):
    class FakeAsyncClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, headers=None, json=None):
            return handler(url, headers, json)

    monkeypatch.setattr(llm.httpx, "AsyncClient", FakeAsyncClient)


@pytest.fixture
def cloudflare_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", ACCOUNT_ID)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token-de-prueba")
    monkeypatch.delenv("CLOUDFLARE_AI_MODEL", raising=False)
    monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)


def plan_response(plan):
    return FakeResponse(payload={"success": True, "result": {"response": json.dumps(plan)}})


def test_planner_invented_territory_is_rejected(monkeypatch, cloudflare_env):
    invented = {"indicator": "ipc", "territories": ["Ronda"], "territorial_level": "regional",
                "breakdowns": [], "period": {"years": [2026], "count": 1, "open_range": False,
                                             "frequency": None},
                "comparison": False, "ranking": False, "analyses": ["latest", "series"]}
    install_fake_client(monkeypatch, lambda *a: plan_response(invented))
    intent, warnings = asyncio.run(llm.resolve_ambiguous("IPC en Ronda en 2026"))
    assert intent is None


def test_planner_future_year_is_rejected(monkeypatch, cloudflare_env):
    future = {"indicator": "ipc", "territories": ["España"], "territorial_level": "national",
              "breakdowns": [], "period": {"years": [2027], "count": 1, "open_range": False,
                                           "frequency": None},
              "comparison": False, "ranking": False, "analyses": ["latest", "series"]}
    install_fake_client(monkeypatch, lambda *a: plan_response(future))
    intent, warnings = asyncio.run(llm.resolve_ambiguous("IPC 2027"))
    assert intent is None
