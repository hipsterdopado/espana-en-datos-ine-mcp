import asyncio
import json
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from app import ine, main, telegram
from app.recipes import Unresolved, route

RECORDINGS = json.loads((main.ROOT / "tests/recordings.json").read_text())

UPDATE = {"update_id": 1, "message": {"chat": {"id": 123}, "text": "hola"}}


class Replay:
    def __init__(self, calls):
        self.calls = iter(calls)

    async def call_tool(self, name, args):
        recorded = next(self.calls)
        assert (name, args) == (recorded["tool"], recorded["args"])
        return SimpleNamespace(is_error=recorded["error"],
                               content=[SimpleNamespace(type="text", text=recorded["text"])])


@pytest.fixture(autouse=True)
def telegram_env(monkeypatch):
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "secreto-test")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token-de-prueba")
    main.CACHE.clear()
    main.VISITS.clear()
    telegram.CONTEXTS.clear()
    yield
    main.CACHE.clear()
    main.VISITS.clear()
    telegram.CONTEXTS.clear()


@pytest.fixture(autouse=True)
def attachments(monkeypatch):
    """Fase 4: el bot adjunta gráfico y CSV; en tests se registran sin red."""
    sent_files = {"photos": [], "documents": []}

    async def fake_photo(chat_id, image, caption):
        sent_files["photos"].append((chat_id, image, caption))

    async def fake_document(chat_id, content, filename):
        sent_files["documents"].append((chat_id, content, filename))

    monkeypatch.setattr(telegram, "send_photo", fake_photo)
    monkeypatch.setattr(telegram, "send_document", fake_document)
    return sent_files


@pytest.fixture
def sent(monkeypatch):
    messages = []

    async def fake_send(chat_id, text):
        messages.append((chat_id, text))

    monkeypatch.setattr(telegram, "send_message", fake_send)
    return messages


def post_update(update, secret="secreto-test"):
    async def send():
        headers = {"X-Telegram-Bot-Api-Secret-Token": secret} if secret is not None else {}
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            return await client.post("/telegram/webhook", json=update, headers=headers)

    return asyncio.run(send())


def test_invalid_secret_is_rejected_without_processing(sent):
    response = post_update(UPDATE, secret="secreto-falso")
    assert response.status_code == 403
    assert sent == []


def test_missing_secret_is_rejected(monkeypatch, sent):
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET")
    response = post_update(UPDATE, secret="secreto-test")
    assert response.status_code == 403
    assert sent == []


def test_non_text_update_is_ignored(sent):
    response = post_update({"update_id": 2, "message": {"chat": {"id": 123}, "photo": [{}]}})
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert sent == []


def test_ok_result_sends_chart_and_csv(monkeypatch, sent, attachments):
    rows = [{"id": f"o{i}", "territory": "España", "period": f"2024-{m:02d}-01",
             "value": value, "unit": "%", "status": "Definitivo"}
            for i, (m, value) in enumerate([(1, 3.2), (2, 3.4), (3, 3.1)], start=1)]
    source = {"url": "https://www.ine.es/jaxiT3/Tabla.htm?t=79181", "operation": "test",
              "table": "79181", "period": "2024", "filter_ids": {"España": []},
              "retrieved_at": "2026-12-14T00:00:00+00:00", "cached": False}

    async def fake_query(intent, trace):
        return rows, source

    monkeypatch.setattr(ine, "query", fake_query)
    response = post_update({"update_id": 7, "message": {"chat": {"id": 123},
                                                       "text": "IPC de España en 2024"}})
    assert response.status_code == 200
    assert len(sent) == 1
    assert len(attachments["photos"]) == 1
    chat_id, image, caption = attachments["photos"][0]
    assert chat_id == 123
    assert image.startswith(b"\x89PNG")
    assert "España:" in caption
    assert len(attachments["documents"]) == 1
    chat_id, content, filename = attachments["documents"][0]
    assert chat_id == 123
    assert filename == "espana-en-datos.csv"
    assert content.startswith("\ufeff\"Territorio\",\"Periodo\",\"Valor\",\"Unidad\",\"Estado\"")
    assert '"España","2024-01-01","3.2","%","Definitivo"' in content


def test_error_result_sends_only_text(monkeypatch, sent, attachments):
    async def failing(intent, trace):
        raise Unresolved("ine_error", "El INE no devolvió datos.")

    monkeypatch.setattr(ine, "query", failing)
    response = post_update({"update_id": 8, "message": {"chat": {"id": 123},
                                                       "text": "Tasa de paro de España en 2024"}})
    assert response.status_code == 200
    assert len(sent) == 1
    assert attachments["photos"] == []
    assert attachments["documents"] == []


def test_start_returns_help(sent):
    response = post_update({"update_id": 3, "message": {"chat": {"id": 123}, "text": "/start"}})
    assert response.status_code == 200
    assert len(sent) == 1
    assert sent[0][0] == 123
    assert sent[0][1].startswith("Hola, soy España en datos.")
    assert "población de España en 2025" in sent[0][1]
    assert "Estoy en pruebas" in sent[0][1]
    assert "repite la pregunta" in sent[0][1]


def test_normal_question_returns_answer_with_source(monkeypatch, sent):
    async def fake_query(intent, trace):
        return await ine.fetch(Replay(RECORDINGS["epa"]), intent, trace)

    monkeypatch.setattr(ine, "query", fake_query)
    response = post_update({"update_id": 4, "message": {"chat": {"id": 123},
                                                       "text": "¿Cuál fue la tasa de paro en España en 2024?"}})
    assert response.status_code == 200
    assert len(sent) == 1
    assert "España:" in sent[0][1]
    assert "Fuente oficial: https://www.ine.es/jaxiT3/Tabla.htm?t=" in sent[0][1]


def test_ambiguous_question_resolved_by_planner(monkeypatch, sent):
    async def fake_resolve(question, previous=None, attempted=None):
        return route("IPC de alimentos y bebidas no alcohólicas en Madrid"), []

    async def fake_query(intent, trace):
        rows = [{"id": f"o{i}", "territory": "Madrid", "period": f"2024-{m:02d}-01",
                 "value": value, "unit": "%", "status": "Definitivo"}
                for i, (m, value) in enumerate(
                    [(1, 7.9), (2, 5.9), (3, 4.6), (4, 5.1), (5, 4.7), (6, 4.2),
                     (7, 3.2), (8, 2.6), (9, 1.9), (10, 2.4), (11, 2.0), (12, 1.7)], start=1)]
        source = {"url": "https://www.ine.es/jaxiT3/Tabla.htm?t=79182", "operation": "test",
                  "table": "79182", "period": "2024", "filter_ids": {"Madrid": []},
                  "retrieved_at": "2026-12-14T00:00:00+00:00", "cached": False}
        return rows, source

    monkeypatch.setattr(main, "resolve_ambiguous", fake_resolve)
    monkeypatch.setattr(ine, "query", fake_query)
    response = post_update({"update_id": 5, "message": {"chat": {"id": 123},
                                                       "text": "¿Cuánto subió la cesta de la compra en Madrid en 2024?"}})
    assert response.status_code == 200
    assert len(sent) == 1
    assert "Madrid: 1,7 % (2024-12-01)" in sent[0][1]
    assert "Madrid: 7,9 % (2024-01-01) → 1,7 % (2024-12-01)" in sent[0][1]
    assert "Fuente oficial: https://www.ine.es/jaxiT3/Tabla.htm?t=79182" in sent[0][1]


def test_ine_error_returns_understandable_message(monkeypatch, sent):
    async def failing(intent, trace):
        raise Unresolved("ine_error", "El INE no devolvió datos.")

    monkeypatch.setattr(ine, "query", failing)
    response = post_update({"update_id": 6, "message": {"chat": {"id": 123},
                                                       "text": "Tasa de paro de España en 2024"}})
    assert response.status_code == 200
    assert len(sent) == 1
    assert "El INE no devolvió datos." in sent[0][1]


def test_format_result_keeps_ambiguous_answer():
    assert telegram.format_result(
        {"status": "ambiguous", "answer": "Indica un indicador: inflación, tasa de paro, población.",
         "warnings": []}) == "Indica un indicador: inflación, tasa de paro, población."


def test_split_message_respects_telegram_limit():
    long_text = "x" * 9000
    chunks = telegram.split_message(long_text)
    assert len(chunks) == 3
    assert all(len(chunk) <= telegram.MAX_MESSAGE_LENGTH for chunk in chunks)
    assert "".join(chunks) == long_text
