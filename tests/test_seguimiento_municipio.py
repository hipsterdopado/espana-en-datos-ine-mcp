"""El seguimiento «Y <municipio>?» cambia de territorio.

Reproduce el caso real del 2026-12-19 (capturas 22:51): tras responder
«Guadalajara: 3,5 %», la pregunta «Y Alcalá de Henares?» devolvía OTRA
VEZ la respuesta de Guadalajara. La rama de seguimientos de `route()`
solo conocía 10 municipios (`MUNICIPALITIES`); Alcalá no estaba, `found`
quedaba vacío y se conservaba el territorio del plan anterior. Además,
«Torrejón» (nombre corto) solo ofrecía España porque el mapa de ámbitos
solo tiene «Torrejón de Ardoz».
"""

import asyncio
import json

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app import ine, llm, main, telegram
from app.models import Breakdown, PeriodSelection, QueryPlan
from app.recipes import (
    MUNICIPALITY_PROVINCE,
    MUNICIPALITY_SHORT_NAMES,
    PROVINCES,
    Unresolved,
    canonical_municipality,
    extract_municipality_chain,
    nearest_question,
    nearest_scopes,
    route,
)

FOOD = {"dimension": "Grupos ECOICOP ver.2", "value": "Alimentos y bebidas no alcohólicas"}
EXPECTED_ALCALA = ("IPC de alimentos no se publica por municipio. "
                   "¿Te vale la provincia de Madrid, la Comunidad de Madrid o España?")


def food_plan(territories=("Guadalajara",), level="province"):
    return QueryPlan(indicator="ipc", territories=territories, territorial_level=level,
                     breakdowns=(Breakdown(**FOOD),),
                     period=PeriodSelection(years=(), count=1))


def food_plan_dict(territories=("Guadalajara",), level="province", years=(2025,)):
    return {"indicator": "ipc", "territories": list(territories), "territorial_level": level,
            "breakdowns": [FOOD],
            "period": {"years": list(years), "count": 1, "open_range": False, "frequency": None},
            "comparison": False, "ranking": False, "analyses": ["latest", "series"]}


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
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "0123456789abcdef0123456789abcdef")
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
            "table": table, "period": "2025", "filter_ids": {},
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


# --- El seguimiento cambia de territorio ------------------------------------

def test_followup_y_alcala_de_henares_after_guadalajara_asks_nearest_scope():
    # Antes: devolvía el Intent de Guadalajara otra vez. Ahora: Unresolved
    # de cobertura con el plan municipal de Alcalá adjunto, sin la cifra
    # de Guadalajara por ningún lado.
    with pytest.raises(Unresolved) as excinfo:
        route("Y Alcalá de Henares?", previous_plan=food_plan())
    assert excinfo.value.status == "unsupported"
    assert excinfo.value.plan is not None
    assert excinfo.value.plan.territories == ("Alcalá de Henares",)
    assert excinfo.value.plan.territorial_level == "municipality"
    text, pending = nearest_question(excinfo.value.plan)
    assert text == EXPECTED_ALCALA
    assert pending.territories == ("Alcalá de Henares",)


def test_followup_y_alcala_short_name_asks_nearest_scope():
    with pytest.raises(Unresolved) as excinfo:
        route("Y Alcalá?", previous_plan=food_plan())
    assert excinfo.value.plan.territories == ("Alcalá de Henares",)
    text, _ = nearest_question(excinfo.value.plan)
    assert text == EXPECTED_ALCALA


def test_followup_y_guadalajara_still_resolves_to_province():
    intent = route("Y Guadalajara?", previous_plan=food_plan())
    assert intent.territories == ("Guadalajara",)
    assert intent.resolved.plan.territorial_level == "province"
    assert intent.resolved.capability_ids == ("ipc.food.province",)


def test_followup_y_torrejon_asks_full_chain():
    with pytest.raises(Unresolved) as excinfo:
        route("Y Torrejón?", previous_plan=food_plan())
    assert excinfo.value.plan.territories == ("Torrejón de Ardoz",)
    text, _ = nearest_question(excinfo.value.plan)
    assert text == EXPECTED_ALCALA


# --- Alias cortos y nomenclátor ----------------------------------------------

def test_short_names_canonicalize_to_official_names():
    assert canonical_municipality("Torrejón") == "Torrejón de Ardoz"
    assert canonical_municipality("Torrejón de Ardoz") == "Torrejón de Ardoz"
    assert canonical_municipality("Alcalá") == "Alcalá de Henares"
    assert canonical_municipality("Jerez") == "Jerez de la Frontera"
    assert canonical_municipality("Vitoria") == "Vitoria-Gasteiz"
    assert canonical_municipality("Donostia") == "Donostia/San Sebastián"
    assert canonical_municipality("Rivas") == "Rivas-Vaciamadrid"
    assert canonical_municipality("Roquetas") == "Roquetas de Mar"
    assert canonical_municipality("Santiago") == "Santiago de Compostela"
    assert canonical_municipality("La Laguna") == "San Cristóbal de La Laguna"
    assert canonical_municipality("Santa Coloma") == "Santa Coloma de Gramenet"
    assert canonical_municipality("Hospitalet") == "L'Hospitalet de Llobregat"
    assert canonical_municipality("San Cristóbal") == "San Cristóbal de La Laguna"
    assert canonical_municipality("Gondor") is None


def test_nearest_scopes_with_short_name_offers_full_chain():
    scopes = nearest_scopes(food_plan(("Torrejón",), "municipality"))
    assert [(s.territories[0], s.territorial_level) for s in scopes] == [
        ("Madrid", "province"), ("Madrid", "regional"), ("España", "national")]


def test_extract_municipality_chain_finds_official_and_short_names():
    assert extract_municipality_chain("y alcala de henares?") == ("Alcalá de Henares",)
    assert extract_municipality_chain("y torrejon?") == ("Torrejón de Ardoz",)
    assert extract_municipality_chain("y getafe?") == ("Getafe",)
    assert extract_municipality_chain("y guadalajara?") == ("Guadalajara",)
    assert extract_municipality_chain("y gondor?") is None


def test_gazetteer_aliases_point_to_real_map_keys_and_provinces():
    known = set(PROVINCES.values())
    assert set(MUNICIPALITY_SHORT_NAMES.values()) <= set(MUNICIPALITY_PROVINCE)
    assert set(MUNICIPALITY_PROVINCE.values()) <= known


# --- Extremo a extremo --------------------------------------------------------

def test_api_followup_alcala_asks_nearest_scope_and_madrid_answers(monkeypatch, cloudflare_env):
    # La primera pregunta la resuelve el planificador (como en producción:
    # «Subida cesta compra Guadalajara» no la resuelve el enrutador solo);
    # el seguimiento a Alcalá NO debe volver a llamar al LLM: la pregunta
    # por el ámbito más cercano sale del plan de cobertura del enrutador.
    calls = install_fake_client(monkeypatch, lambda *a: plan_response(
        food_plan_dict(("Guadalajara",), "province", ())))

    async def fake_query(intent, trace):
        territory = intent.territories[0]
        values = {"Guadalajara": [(2025, 3.5)], "Madrid": [(2025, 2.7)]}[territory]
        return food_rows(territory, values), source_for("76154")

    monkeypatch.setattr(ine, "query", fake_query)
    response = api_query({"question": "Subida cesta compra Guadalajara"})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "Guadalajara: 3,5 % (2025-01-01)" in data["answer"]

    # «Y Alcalá de Henares?» ya no repite Guadalajara: pregunta por el
    # ámbito más cercano de Alcalá, sin volver a llamar al LLM (el
    # planificador solo se llamó una vez, para la primera pregunta).
    assert len(calls) == 1
    response = api_query({"question": "Y Alcalá de Henares?", "context": data["plan"]})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "unsupported"
    assert data["answer"] == EXPECTED_ALCALA
    assert "Guadalajara" not in data["answer"]
    assert data["plan"]["territories"] == ["Alcalá de Henares"]
    assert len(calls) == 1

    # La respuesta («Madrid») resuelve la pregunta original con el ámbito elegido.
    response = api_query({"question": "Madrid", "context": data["plan"]})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "Madrid: 2,7 % (2025-01-01)" in data["answer"]
    assert data["source"]["table"] == "76154"


def test_telegram_followup_alcala_asks_nearest_scope_and_madrid_answers(
        monkeypatch, cloudflare_env, telegram_env, sent, attachments):
    install_fake_client(monkeypatch, lambda *a: plan_response(
        food_plan_dict(("Guadalajara",), "province", ())))

    async def fake_query(intent, trace):
        territory = intent.territories[0]
        values = {"Guadalajara": [(2025, 3.5)], "Madrid": [(2025, 2.7)]}[territory]
        return food_rows(territory, values), source_for("76154")

    monkeypatch.setattr(ine, "query", fake_query)
    response = post_update({"update_id": 1, "message": {"chat": {"id": 123},
                                                       "text": "Subida cesta compra Guadalajara"}})
    assert response.status_code == 200
    assert len(sent) == 1
    assert "Guadalajara: 3,5 % (2025-01-01)" in sent[0][1]

    response = post_update({"update_id": 2, "message": {"chat": {"id": 123},
                                                       "text": "Y Alcalá de Henares?"}})
    assert response.status_code == 200
    assert len(sent) == 2
    assert sent[1][1].startswith(EXPECTED_ALCALA)
    assert "Guadalajara" not in sent[1][1]
    assert telegram.CONTEXTS[123]["territories"] == ["Alcalá de Henares"]

    response = post_update({"update_id": 3, "message": {"chat": {"id": 123}, "text": "Madrid"}})
    assert response.status_code == 200
    assert len(sent) == 3
    assert "Madrid: 2,7 % (2025-01-01)" in sent[2][1]
    assert "Fuente oficial: https://www.ine.es/jaxiT3/Tabla.htm?t=76154" in sent[2][1]
