"""Ámbito más cercano aunque el planificador no interprete la pregunta.

Reproduce el caso real del 2026-12-19: «Subida cesta de la compra
Alcorcón» devolvía el muro de indicadores porque el planificador no
interpretaba nada (plan null) y el PR #32 solo preguntaba por el ámbito
más cercano cuando había un plan intentado que fallaba por cobertura.
Alcorcón es un municipio de la provincia de Madrid: el IPC de alimentos
no se publica por municipio, pero sí a nivel provincial, autonómico y
nacional, así que el bot debe preguntar por el ámbito más cercano en vez
del muro, y la respuesta del usuario debe resolver la pregunta original.
"""

import asyncio
import json

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app import ine, llm, main, telegram
from app.models import Breakdown, PeriodSelection, QueryPlan
from app.recipes import MUNICIPALITY_PROVINCE, PROVINCES, nearest_question, route

ACCOUNT_ID = "0123456789abcdef0123456789abcdef"
FOOD = {"dimension": "Grupos ECOICOP ver.2", "value": "Alimentos y bebidas no alcohólicas"}
QUESTION = "Subida cesta de la compra Alcorcón"
EXPECTED = ("IPC de alimentos no se publica por municipio. "
            "¿Te vale la provincia de Madrid, la Comunidad de Madrid o España?")


def food_plan(territories=("España",), level="national", years=(2024,)):
    return {"indicator": "ipc", "territories": list(territories), "territorial_level": level,
            "breakdowns": [FOOD],
            "period": {"years": list(years), "count": 1, "open_range": False, "frequency": None},
            "comparison": False, "ranking": False, "analyses": ["latest", "series"]}


def food_query_plan(territories=("Alcorcón",), level="municipality", years=(2024,)):
    return QueryPlan(indicator="ipc", territories=territories, territorial_level=level,
                     breakdowns=(Breakdown(**FOOD),),
                     period=PeriodSelection(years=years, count=1))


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
    calls = []

    class FakeAsyncClient:
        def __init__(self, timeout=None):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, headers=None, json=None):
            calls.append({"url": url, "headers": headers, "json": json})
            return handler(url, headers, json)

    monkeypatch.setattr(llm.httpx, "AsyncClient", FakeAsyncClient)
    return calls


def plan_response(plan):
    return FakeResponse(payload={"success": True, "result": {"response": json.dumps(plan)}})


@pytest.fixture
def cloudflare_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", ACCOUNT_ID)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token-de-prueba")
    monkeypatch.delenv("CLOUDFLARE_AI_MODEL", raising=False)
    monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "none")
    main.CACHE.clear()
    main.VISITS.clear()
    telegram.CONTEXTS.clear()
    yield
    main.CACHE.clear()
    main.VISITS.clear()
    telegram.CONTEXTS.clear()


@pytest.fixture
def telegram_env(monkeypatch):
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "secreto-test")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token-de-prueba")


@pytest.fixture
def sent(monkeypatch):
    messages = []

    async def fake_send(chat_id, text):
        messages.append((chat_id, text))

    monkeypatch.setattr(telegram, "send_message", fake_send)
    return messages


@pytest.fixture
def attachments(monkeypatch):
    sent_files = {"photos": [], "documents": []}

    async def fake_photo(chat_id, image, caption):
        sent_files["photos"].append((chat_id, image, caption))

    async def fake_document(chat_id, content, filename):
        sent_files["documents"].append((chat_id, content, filename))

    monkeypatch.setattr(telegram, "send_photo", fake_photo)
    monkeypatch.setattr(telegram, "send_document", fake_document)
    return sent_files


def food_rows(territory, values):
    return [{"id": f"o{i}", "territory": territory, "period": f"{year}-01-01",
             "value": value, "unit": "%", "status": "Definitivo"}
            for i, (year, value) in enumerate(values, start=1)]


def source_for(table):
    return {"url": f"https://www.ine.es/jaxiT3/Tabla.htm?t={table}", "operation": "test",
            "table": table, "period": "2024", "filter_ids": {},
            "retrieved_at": "2026-12-19T00:00:00+00:00", "cached": False}


def api_query(payload):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            return await client.post("/api/query", json=payload)
    return asyncio.run(send())


def post_update(update, secret="secreto-test"):
    async def send():
        headers = {"X-Telegram-Bot-Api-Secret-Token": secret} if secret is not None else {}
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            return await client.post("/telegram/webhook", json=update, headers=headers)
    return asyncio.run(send())


# --- El plan con municipio no verificado se registra como intento --------

def test_planner_unknown_municipality_plan_is_recorded_as_attempted(monkeypatch, cloudflare_env):
    # El planificador propone Alcorcón (municipio real no verificado) con
    # el año actual, que la pregunta no menciona: el intento saneado
    # conserva el territorio y el indicador, pero no el año inventado.
    install_fake_client(monkeypatch, lambda *a: plan_response(
        food_plan(("Alcorcón",), "municipality", (2026,))))
    attempted = []
    intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION, attempted=attempted))
    assert intent is None
    assert warnings == ["El planificador no pudo interpretar la pregunta. "
                        "Se mantiene el modo determinista."]
    assert len(attempted) == 1
    assert attempted[0].indicator == "ipc"
    assert attempted[0].territories == ("Alcorcón",)
    assert attempted[0].territorial_level == "municipality"
    assert attempted[0].breakdowns[0].value == "Alimentos y bebidas no alcohólicas"
    assert attempted[0].period.years == ()


def test_planner_substituted_territory_plan_is_not_recorded(monkeypatch, cloudflare_env):
    # Sustituir un territorio mencionado por España sigue sin dejar
    # intento: no hay ámbito cercano que preguntar a partir de ese plan.
    install_fake_client(monkeypatch, lambda *a: plan_response(food_plan()))
    attempted = []
    intent, _ = asyncio.run(llm.resolve_ambiguous(
        "¿Cuánto ha subido la cesta de la compra en Madrid en 2024?", attempted=attempted))
    assert intent is None
    assert attempted == []


def test_planner_prompt_tells_model_to_propose_unverified_municipalities(monkeypatch, cloudflare_env):
    calls = install_fake_client(monkeypatch, lambda *a: plan_response(food_plan()))
    asyncio.run(llm.resolve_ambiguous("¿Cuánto ha subido la cesta de la compra en 2024?"))
    system = calls[0]["json"]["messages"][0]["content"]
    assert "municipio real no verificado" in system
    assert "el sistema preguntará por el ámbito más cercano" in system


# --- La pregunta por el ámbito más cercano --------------------------------

def test_nearest_question_alcorcon_offers_madrid_scopes():
    text, pending = nearest_question(food_query_plan())
    assert text == EXPECTED
    assert pending.territories == ("Alcorcón",)
    assert pending.territorial_level == "municipality"


def test_followup_madrid_after_alcorcon_pending_plan_is_province():
    # «Madrid» solo responde a la primera opción ofrecida (la más cercana):
    # la provincia, no la comunidad.
    pending = food_query_plan()
    followup = route("Madrid", previous_plan=pending)
    assert followup.recipe.key == "ipc"
    assert followup.territories == ("Madrid",)
    assert followup.resolved.plan.territorial_level == "province"
    assert followup.resolved.capability_ids == ("ipc.food.province",)


def test_followup_comunidad_madrid_after_alcorcon_pending_plan_is_regional():
    pending = food_query_plan()
    followup = route("la Comunidad de Madrid", previous_plan=pending)
    assert followup.territories == ("Madrid",)
    assert followup.resolved.plan.territorial_level == "regional"
    assert followup.resolved.capability_ids == ("ipc.food.regional",)


def test_followup_provincia_madrid_after_alcorcon_pending_plan_is_province():
    pending = food_query_plan()
    followup = route("la provincia de Madrid", previous_plan=pending)
    assert followup.territories == ("Madrid",)
    assert followup.resolved.plan.territorial_level == "province"
    assert followup.resolved.capability_ids == ("ipc.food.province",)


def test_gazetteer_provinces_are_known():
    # El nomenclátor no puede apuntar a una provincia con errata: todas
    # las provincias destino tienen que existir en PROVINCES.
    known = set(PROVINCES.values())
    assert set(MUNICIPALITY_PROVINCE.values()) <= known


# --- Extremo a extremo ------------------------------------------------------

def test_api_alcorcon_asks_nearest_scope_and_followup_answers(monkeypatch, cloudflare_env):
    install_fake_client(monkeypatch, lambda *a: plan_response(
        food_plan(("Alcorcón",), "municipality", (2026,))))

    async def fake_query(intent, trace):
        assert intent.territories == ("Madrid",)
        assert intent.resolved.capability_ids == ("ipc.food.province",)
        return food_rows("Madrid", [(2024, 1.7)]), source_for("76154")

    monkeypatch.setattr(ine, "query", fake_query)
    response = api_query({"question": QUESTION})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "unsupported"
    assert data["answer"] == EXPECTED
    assert "Indica un indicador" not in data["answer"]
    assert data["plan"]["territories"] == ["Alcorcón"]

    # La respuesta («Madrid») resuelve la pregunta original con el ámbito elegido.
    response = api_query({"question": "Madrid", "context": data["plan"]})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "Madrid: 1,7 % (2024-01-01)" in data["answer"]
    assert data["source"]["table"] == "76154"


def test_telegram_alcorcon_asks_nearest_scope_and_followup_answers(
        monkeypatch, cloudflare_env, telegram_env, sent, attachments):
    install_fake_client(monkeypatch, lambda *a: plan_response(
        food_plan(("Alcorcón",), "municipality", (2026,))))

    async def fake_query(intent, trace):
        return food_rows("Madrid", [(2024, 1.7)]), source_for("76154")

    monkeypatch.setattr(ine, "query", fake_query)
    response = post_update({"update_id": 1, "message": {"chat": {"id": 123}, "text": QUESTION}})
    assert response.status_code == 200
    assert len(sent) == 1
    assert sent[0][1].startswith(EXPECTED)
    assert "Indica un indicador" not in sent[0][1]
    assert telegram.CONTEXTS[123]["territories"] == ["Alcorcón"]

    response = post_update({"update_id": 2, "message": {"chat": {"id": 123}, "text": "Madrid"}})
    assert response.status_code == 200
    assert len(sent) == 2
    assert "Madrid: 1,7 % (2024-01-01)" in sent[1][1]
    assert "Fuente oficial: https://www.ine.es/jaxiT3/Tabla.htm?t=76154" in sent[1][1]


def test_wall_still_shown_when_no_indicator_is_recognizable(monkeypatch, clean_state):
    response = api_query({"question": "¿Qué tiempo hará mañana?"})
    data = response.json()
    assert data["status"] == "ambiguous"
    assert "Indica un indicador" in data["answer"]
