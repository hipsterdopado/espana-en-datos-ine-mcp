import asyncio
import json

import pytest
from httpx import ASGITransport, AsyncClient

from app import alerts, main


@pytest.fixture(autouse=True)
def alerts_file(tmp_path, monkeypatch):
    monkeypatch.setenv("ALERTS_PATH", str(tmp_path / "alerts.json"))
    yield tmp_path / "alerts.json"


def request(method, path, payload=None):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            if method == "GET":
                return await client.get(path)
            if method == "POST":
                return await client.post(path, json=payload)
            return await client.delete(path)

    return asyncio.run(send())


def fake_result(period="2026-11-01", value=4.0):
    return {"status": "ok",
            "table": [{"id": "o1", "territory": "España", "period": period,
                       "value": value, "unit": "%", "status": "Definitivo"}]}


def test_create_lists_and_deletes(alerts_file):
    response = request("POST", "/api/alerts", {"question": "IPC de España"})
    assert response.status_code == 200
    created = response.json()["alert"]
    assert created["question"] == "IPC de España"
    assert created["condition"] == {"type": "new_period", "direction": None, "value": None}
    assert created["last_seen_period"] is None
    assert json.loads(alerts_file.read_text())[0]["id"] == created["id"]

    listed = request("GET", "/api/alerts").json()["alerts"]
    assert [item["id"] for item in listed] == [created["id"]]

    assert request("DELETE", f"/api/alerts/{created['id']}").json() == {"status": "ok"}
    assert request("GET", "/api/alerts").json()["alerts"] == []
    assert request("DELETE", "/api/alerts/no-existe").status_code == 404


def test_create_rejects_unresolvable_question():
    response = request("POST", "/api/alerts", {"question": "Población de Gondor"})
    assert response.status_code == 422
    assert response.json()["status"] == "ambiguous"


def test_create_rejects_bad_condition():
    response = request("POST", "/api/alerts",
                       {"question": "IPC de España",
                        "condition": {"type": "threshold", "direction": "above"}})
    assert response.status_code == 422


def test_check_sets_baseline_without_notifying(monkeypatch, alerts_file):
    created = request("POST", "/api/alerts", {"question": "IPC de España"}).json()["alert"]

    async def fake_execute(question, request):
        return fake_result()

    monkeypatch.setattr(main, "execute_query", fake_execute)
    outcome = asyncio.run(alerts.check_alerts(main.execute_query, None))
    assert outcome == {"checked": 1, "due": [], "skipped": 0}
    stored = json.loads(alerts_file.read_text())[0]
    assert stored["id"] == created["id"]
    assert stored["last_seen_period"] == "2026-11-01"
    assert stored["last_seen_value"] == 4.0


def test_check_notifies_on_new_period(monkeypatch, alerts_file):
    request("POST", "/api/alerts", {"question": "IPC de España"})
    periods = iter(["2026-11-01", "2026-12-01"])

    async def fake_execute(question, request):
        return fake_result(period=next(periods))

    monkeypatch.setattr(main, "execute_query", fake_execute)
    assert asyncio.run(alerts.check_alerts(main.execute_query, None))["due"] == []
    outcome = asyncio.run(alerts.check_alerts(main.execute_query, None))
    assert len(outcome["due"]) == 1
    notice = outcome["due"][0]
    assert notice["period"] == "2026-12-01"
    assert notice["channel"] == "telegram"
    assert "IPC de España" in notice["message"]


def test_check_notifies_on_threshold_crossing(monkeypatch, alerts_file):
    request("POST", "/api/alerts",
            {"question": "Tasa de paro de Andalucía en 2024",
             "condition": {"type": "threshold", "direction": "below", "value": 15.0},
             "channel": "web"})
    values = iter([16.0, 14.5])

    async def fake_execute(question, request):
        return fake_result(period="2024-01-01", value=next(values))

    monkeypatch.setattr(main, "execute_query", fake_execute)
    assert asyncio.run(alerts.check_alerts(main.execute_query, None))["due"] == []
    outcome = asyncio.run(alerts.check_alerts(main.execute_query, None))
    assert len(outcome["due"]) == 1
    assert "por debajo de 15.0" in outcome["due"][0]["message"]


def test_check_skips_failed_queries(monkeypatch, alerts_file):
    request("POST", "/api/alerts", {"question": "IPC de España"})

    async def failing(question, request):
        raise RuntimeError("MCP caído")

    monkeypatch.setattr(main, "execute_query", failing)
    outcome = asyncio.run(alerts.check_alerts(main.execute_query, None))
    assert outcome["checked"] == 1
    assert outcome["due"] == []


def test_check_endpoint_reports_pending_delivery(monkeypatch, alerts_file):
    request("POST", "/api/alerts", {"question": "IPC de España"})

    async def fake_execute(question, request):
        return fake_result()

    monkeypatch.setattr(main, "execute_query", fake_execute)
    response = request("POST", "/api/alerts/check")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["delivery"] == "pending"
    assert data["checked"] == 1


def test_check_endpoint_is_rate_limited(monkeypatch, alerts_file):
    # Este módulo no limpia VISITS en su fixture: se limpia aquí para
    # que el contador empiece a cero y no contamine otros tests.
    main.VISITS.clear()
    monkeypatch.setattr(main, "RATE", 1)
    assert request("POST", "/api/alerts/check").status_code == 200
    response = request("POST", "/api/alerts/check")
    assert response.status_code == 429
    assert response.json()["status"] == "rate_limited"
    main.VISITS.clear()
