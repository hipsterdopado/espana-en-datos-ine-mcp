import asyncio
import json
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from app import explorer, ine, main
from app.recipes import Unresolved

OPERATIONS = {"operations": [
    {"Id": 10, "Codigo": "UA", "Nombre": "Indicadores Urbanos"},
    {"Id": 25, "Codigo": "IPC", "Nombre": "Índice de Precios de Consumo"},
]}
TABLES = {"results_by_operation": [{"tables": [
    {"Id": 69301, "Nombre": "Demografía", "Codigo": "NAC-MUN", "Periodicidad": "Anual"},
]}]}
GROUPS = {"results_by_table": [{"selected_variables": [
    {"Id": 144230, "Nombre": "Nivel territorial"},
    {"Id": 144231, "Nombre": "Indicadores"},
]}]}
VALUES = {"results": [{"group_id": 144230, "selected_values": [
    {"Id": 2813, "FK_Variable": 19, "Nombre": "Madrid"},
    {"Id": 2814, "FK_Variable": 19, "Nombre": "Barcelona"},
]}]}
DATA = {"results": [{"applied_filters": ["19:2813"], "results": [{
    "Nombre": "Madrid. Población residente (Personas). Total.",
    "Unidad": {"Nombre": "Personas"},
    "Data": [{"Fecha": "2025-01-01T00:00:00.000+01:00", "Valor": 3477497.0,
              "TipoDato": {"Nombre": "Definitivo"}}],
}], "source": {"table": {"url": "https://www.ine.es/jaxiT3/Tabla.htm?t=69301"}}}]}


class FakeSession:
    """Sesión MCP falsa que registra el orden de los pasos."""

    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.seen = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def call_tool(self, name, args):
        self.seen.append(name)
        payload = self.payloads.pop(0)
        return SimpleNamespace(is_error=False, content=[
            SimpleNamespace(type="text", text=json.dumps(payload, ensure_ascii=False))])


@pytest.fixture(autouse=True)
def clear_visits():
    main.VISITS.clear()
    yield
    main.VISITS.clear()


def get(path):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            return await client.get(path)

    return asyncio.run(send())


def post(path, payload):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            return await client.post(path, json=payload)

    return asyncio.run(send())


def test_list_operations_returns_unverified(monkeypatch):
    fake = FakeSession([OPERATIONS])
    monkeypatch.setattr(ine, "session", lambda: fake)
    response = get("/api/explorer/operations?q=urbano")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["verified"] is False
    assert "sin verificar" in data["warning"]
    assert data["operations"][0]["code"] == "UA"
    assert fake.seen == ["ine_select_operation"]


def test_list_tables_runs_steps_in_order(monkeypatch):
    fake = FakeSession([OPERATIONS, TABLES])
    monkeypatch.setattr(ine, "session", lambda: fake)
    response = get("/api/explorer/operations/10/tables")
    assert response.status_code == 200
    data = response.json()
    assert data["tables"][0] == {"id": "69301", "name": "Demografía",
                                 "code": "NAC-MUN", "frequency": "Anual"}
    assert fake.seen == ["ine_select_operation", "ine_select_multiple_tables"]


def test_list_groups_and_values(monkeypatch):
    fake = FakeSession([TABLES, GROUPS])
    monkeypatch.setattr(ine, "session", lambda: fake)
    response = get("/api/explorer/tables/69301/groups?operation_id=10")
    assert response.status_code == 200
    assert response.json()["groups"][0] == {"id": "144230", "name": "Nivel territorial"}
    assert fake.seen == ["ine_select_multiple_tables", "ine_select_multiple_table_groups"]

    fake = FakeSession([TABLES, GROUPS, VALUES])
    monkeypatch.setattr(ine, "session", lambda: fake)
    response = get("/api/explorer/tables/69301/values?operation_id=10&group_id=144230")
    assert response.status_code == 200
    assert response.json()["values"][0]["name"] == "Madrid"
    assert fake.seen == ["ine_select_multiple_tables", "ine_select_multiple_table_groups",
                         "ine_select_multiple_values"]


def test_preview_data_returns_raw_series(monkeypatch):
    fake = FakeSession([TABLES, GROUPS, VALUES, DATA])
    monkeypatch.setattr(ine, "session", lambda: fake)
    response = post("/api/explorer/tables/69301/data",
                    {"operation_id": "10", "tv": [["19:2813"]], "nult": 1})
    assert response.status_code == 200
    data = response.json()
    assert data["verified"] is False
    series = data["series"][0]
    assert series["unit"] == "Personas"
    assert series["points"][0]["value"] == 3477497.0
    assert series["source_url"] == "https://www.ine.es/jaxiT3/Tabla.htm?t=69301"
    assert fake.seen == ["ine_select_multiple_tables", "ine_select_multiple_table_groups",
                         "ine_select_multiple_values", "ine_select_multiple_table_data"]


def test_explorer_rejects_bad_identifiers(monkeypatch):
    fake = FakeSession([OPERATIONS])
    monkeypatch.setattr(ine, "session", lambda: fake)
    response = get("/api/explorer/operations/UA/tables")
    assert response.status_code == 200
    assert response.json()["status"] == "unsupported"
    assert fake.seen == []


def test_explorer_rejects_bad_tv(monkeypatch):
    fake = FakeSession([TABLES, GROUPS, DATA])
    monkeypatch.setattr(ine, "session", lambda: fake)
    response = post("/api/explorer/tables/69301/data",
                    {"operation_id": "10", "tv": [["no-es-un-filtro"]], "nult": 1})
    assert response.status_code == 200
    assert response.json()["status"] == "unsupported"
    assert fake.seen == []


def test_explorer_values_rejects_unknown_group(monkeypatch):
    fake = FakeSession([TABLES, GROUPS])
    monkeypatch.setattr(ine, "session", lambda: fake)
    response = get("/api/explorer/tables/69301/values?operation_id=10&group_id=999")
    assert response.status_code == 200
    assert response.json()["status"] == "no_data"


def test_explorer_is_rate_limited(monkeypatch):
    fake = FakeSession([OPERATIONS])
    monkeypatch.setattr(ine, "session", lambda: fake)
    monkeypatch.setattr(main, "RATE", 1)
    assert get("/api/explorer/operations").status_code == 200
    response = get("/api/explorer/operations")
    assert response.status_code == 429
    assert response.json()["status"] == "rate_limited"


def test_explorer_helpers_validate_input():
    with pytest.raises(Unresolved):
        explorer._digits("UA", "operación")
    with pytest.raises(Unresolved):
        explorer._queries(["a"] * 6)
    assert explorer._queries("urbano") == ["urbano"]
