"""El «sin datos» se explica en llano y ofrece el último disponible.

Reproduce el caso real del 2026-12-18: «Cuánto subió la cesta de la compra
en Málaga en 2026» devolvía tal cual el texto técnico del MCP («Faltan
observaciones comparables para la selección solicitada.»). La tabla
provincial 76154 es anual y su último dato es 2025: el periodo pedido aún
no está publicado, y eso es lo que hay que decir, ofreciendo el último
dato. El texto técnico no llega nunca al usuario.
"""

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from app import ine, main, telegram
from app.main import _format_latest_period, _requested_period_text
from app.recipes import Unresolved, route

FOOD = {"dimension": "Grupos ECOICOP ver.2", "value": "Alimentos y bebidas no alcohólicas"}
TECHNICAL = "Faltan observaciones comparables para la selección solicitada."
EXPECTED = "Para Málaga, el dato de 2026 aún no está publicado. El último disponible es 2025: 2 %."


def food_rows(territory, values):
    return [{"id": f"o{i}", "territory": territory, "period": f"{year}-01-01",
             "value": value, "unit": "%", "status": "Definitivo"}
            for i, (year, value) in enumerate(values, start=1)]


def source_for(table):
    return {"url": f"https://www.ine.es/jaxiT3/Tabla.htm?t={table}", "operation": "test",
            "table": table, "period": "2024", "filter_ids": {},
            "retrieved_at": "2026-12-18T00:00:00+00:00", "cached": False}


def api_query(question):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            return await client.post("/api/query", json={"question": question})
    return asyncio.run(send())


def post_update(update, secret="secreto-test"):
    async def send():
        headers = {"X-Telegram-Bot-Api-Secret-Token": secret} if secret is not None else {}
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            return await client.post("/telegram/webhook", json=update, headers=headers)
    return asyncio.run(send())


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
def clean_state(monkeypatch):
    main.CACHE.clear()
    main.VISITS.clear()
    yield
    main.CACHE.clear()
    main.VISITS.clear()


def malaga_query(monkeypatch, always_fail=False):
    """El MCP no tiene 2026 para Málaga; el último es 2025 (2 %)."""

    async def fake_query(intent, trace):
        if always_fail or intent.years == (2026,):
            raise Unresolved("no_data", TECHNICAL)
        return food_rows("Málaga", [(2025, 2.0)]), source_for("76154")

    monkeypatch.setattr(ine, "query", fake_query)


def test_router_path_malaga_2026_offers_latest_2025(monkeypatch, clean_state):
    malaga_query(monkeypatch)
    response = api_query("IPC de alimentos en la provincia de Málaga en 2026")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "no_data"
    assert data["answer"] == EXPECTED
    assert TECHNICAL not in data["answer"]
    # La web puede mostrar el último dato: serie, tabla y fuente del reintento.
    assert data["source"] is not None
    assert data["table"] == food_rows("Málaga", [(2025, 2.0)])
    # El plan es el de la pregunta original: un seguimiento hereda indicador y territorio.
    assert data["plan"]["territories"] == ["Málaga"]
    assert data["plan"]["period"]["years"] == [2026]


def test_planner_path_malaga_2026_offers_latest_2025(monkeypatch, telegram_env, sent, clean_state):
    async def fake_resolve(question, previous=None, attempted=None):
        return route("IPC de alimentos en la provincia de Málaga en 2026"), []

    malaga_query(monkeypatch)
    monkeypatch.setattr(main, "resolve_ambiguous", fake_resolve)
    response = post_update({"update_id": 1, "message": {"chat": {"id": 123},
                                                       "text": "Cuánto ha subido la cesta de la compra en Málaga en 2026"}})
    assert response.status_code == 200
    assert len(sent) == 1
    assert EXPECTED in sent[0][1]
    assert TECHNICAL not in sent[0][1]
    assert telegram.CONTEXTS[123]["territories"] == ["Málaga"]
    assert telegram.CONTEXTS[123]["period"]["years"] == [2026]


def test_no_data_without_any_data_is_plain(monkeypatch, clean_state):
    malaga_query(monkeypatch, always_fail=True)
    response = api_query("IPC de alimentos en la provincia de Málaga en 2026")
    data = response.json()
    assert data["status"] == "no_data"
    assert data["answer"] == ("El INE no tiene datos de Variación anual del IPC · "
                              "Alimentos y bebidas no alcohólicas para Málaga en 2026. "
                              "Prueba con otro periodo o territorio.")
    assert TECHNICAL not in data["answer"]
    assert data["source"] is None
    assert data["table"] == []


def test_no_data_safety_net_never_leaks_technical_text(monkeypatch, clean_state):
    async def failing_resolve(question, previous=None, attempted=None):
        raise Unresolved("no_data", TECHNICAL)

    monkeypatch.setattr(main, "resolve_ambiguous", failing_resolve)
    response = api_query("Cuánto ha subido la cesta de la compra en Málaga en 2026")
    data = response.json()
    assert data["status"] == "no_data"
    assert data["answer"] == "El INE no tiene datos para esa selección. Prueba con otro periodo o territorio."
    assert TECHNICAL not in data["answer"]


def test_requested_and_latest_periods_in_plain_words():
    intent = route("IPC de alimentos en la provincia de Málaga en 2026")
    assert _requested_period_text(intent) == "2026"
    multi = route("IPC de alimentos en la provincia de Málaga en 2024 y 2026")
    assert _requested_period_text(multi) == "2024 y 2026"
    assert _format_latest_period("2025-01-01", "Anual") == "2025"
    assert _format_latest_period("2026-11-01", "Mensual") == "noviembre de 2026"
    assert _format_latest_period("2026-04-01", "Trimestral") == "abril de 2026"


def test_latest_period_without_requested_years_is_not_retried(monkeypatch, clean_state):
    """Si ya se pedía lo último y no hay datos, no hay reintento: mensaje llano."""
    malaga_query(monkeypatch, always_fail=True)
    response = api_query("IPC de alimentos en la provincia de Málaga")
    data = response.json()
    assert data["status"] == "no_data"
    assert data["answer"] == ("El INE no tiene datos de Variación anual del IPC · "
                              "Alimentos y bebidas no alcohólicas para Málaga. "
                              "Prueba con otro periodo o territorio.")
    assert TECHNICAL not in data["answer"]
