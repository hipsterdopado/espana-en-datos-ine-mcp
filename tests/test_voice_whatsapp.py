import asyncio
import hashlib
import hmac
import json
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from app import ine, main, voice, whatsapp
from app.recipes import Unresolved, route

RECORDINGS = json.loads((main.ROOT / "tests/recordings.json").read_text())


class Replay:
    def __init__(self, calls):
        self.calls = iter(calls)

    async def call_tool(self, name, args):
        recorded = next(self.calls)
        assert (name, args) == (recorded["tool"], recorded["args"])
        return SimpleNamespace(is_error=recorded["error"],
                               content=[SimpleNamespace(type="text", text=recorded["text"])])


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.delenv("ELEVENLABS_VOICE_ID", raising=False)
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "secreto-meta")
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "token-verificacion")
    monkeypatch.setenv("WHATSAPP_TOKEN", "token-whatsapp")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123456789")
    main.CACHE.clear()
    main.VISITS.clear()
    yield
    main.CACHE.clear()
    main.VISITS.clear()


def call(method, path, **kwargs):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            return await getattr(client, method)(path, **kwargs)

    return asyncio.run(send())


# --- Voz ---

def test_voice_status_without_keys():
    data = call("get", "/api/voice/status").json()
    assert data == {"status": "ok", "enabled": False, "stt_configured": False, "tts_configured": False}


def test_voice_status_with_keys(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "clave")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "voz")
    data = call("get", "/api/voice/status").json()
    assert data["enabled"] is True


def test_spoken_summary_uses_only_validated_fields():
    summary = voice.spoken_summary({
        "answer": "España: 4 % (2026-11-01).",
        "interpretation": "Variación anual del IPC · España · 2026",
        "table": [{"value": 99.9}],  # No debe aparecer en el resumen.
    })
    assert "99" not in summary
    assert "España: 4 %" in summary
    assert len(summary) <= voice.MAX_SPOKEN_CHARS


def test_spoken_summary_truncates():
    long_result = {"answer": "Palabra " * 200, "interpretation": ""}
    assert len(voice.spoken_summary(long_result)) <= voice.MAX_SPOKEN_CHARS


def test_voice_ask_without_key_returns_503():
    response = call("post", "/api/voice/ask", files={"audio": ("pregunta.webm", b"fake-audio")})
    assert response.status_code == 503
    assert response.json()["status"] == "voice_unavailable"


def test_voice_ask_accepts_large_audio_without_413(monkeypatch):
    # El middleware limita el resto de la API a 16 KB, pero el audio admite 5 MB.
    response = call("post", "/api/voice/ask", files={"audio": ("pregunta.webm", b"x" * 20_000)})
    assert response.status_code == 503  # Sin clave, no 413.


def test_voice_ask_transcribes_and_answers(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "clave")

    async def fake_transcribe(audio, filename="pregunta.webm"):
        assert audio == b"fake-audio"
        return "¿Cuál fue la tasa de paro en España en 2024?"

    async def fake_query(intent, trace):
        return await ine.fetch(Replay(RECORDINGS["epa"]), intent, trace)

    monkeypatch.setattr(voice, "transcribe", fake_transcribe)
    monkeypatch.setattr(ine, "query", fake_query)
    response = call("post", "/api/voice/ask", files={"audio": ("pregunta.webm", b"fake-audio")})
    assert response.status_code == 200
    data = response.json()
    assert data["transcript"] == "¿Cuál fue la tasa de paro en España en 2024?"
    assert data["result"]["status"] == "ok"
    assert "España:" in data["result"]["answer"]


def test_voice_speak_without_key_returns_503():
    response = call("post", "/api/voice/speak", json={"answer": "España: 4 %."})
    assert response.status_code == 503
    assert response.json()["status"] == "voice_unavailable"


def test_voice_speak_returns_audio(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "clave")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "voz")

    async def fake_post(url, **kwargs):
        assert "text-to-speech/voz" in url
        assert kwargs["json"]["text"].startswith("España: 4 %")
        return SimpleNamespace(status_code=200, content=b"fake-mp3")

    monkeypatch.setattr(voice, "_elevenlabs_post", fake_post)
    response = call("post", "/api/voice/speak",
                    json={"answer": "España: 4 % (2026-11-01).", "interpretation": ""})
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == b"fake-mp3"


def test_voice_ask_is_rate_limited(monkeypatch):
    # Sin clave la primera llamada llega al 503; la segunda debe frenarse
    # en el límite antes de tocar la API de pago.
    monkeypatch.setattr(main, "RATE", 1)
    assert call("post", "/api/voice/ask", files={"audio": ("pregunta.webm", b"fake-audio")}).status_code == 503
    response = call("post", "/api/voice/ask", files={"audio": ("pregunta.webm", b"fake-audio")})
    assert response.status_code == 429
    assert response.json()["status"] == "rate_limited"


def test_voice_speak_is_rate_limited(monkeypatch):
    monkeypatch.setattr(main, "RATE", 1)
    assert call("post", "/api/voice/speak", json={"answer": "España: 4 %."}).status_code == 503
    response = call("post", "/api/voice/speak", json={"answer": "España: 4 %."})
    assert response.status_code == 429
    assert response.json()["status"] == "rate_limited"


def test_elevenlabs_post_maps_auth_errors(monkeypatch):
    class FakeResponse:
        status_code = 401
        content = b""

        def json(self):
            return {}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, **kwargs):
            return FakeResponse()

    monkeypatch.setattr(voice.httpx, "AsyncClient", FakeClient)
    with pytest.raises(voice.VoiceError, match="no es válida"):
        asyncio.run(voice._elevenlabs_post("https://example.invalid/x"))


# --- WhatsApp ---

def _signature(body: bytes, secret="secreto-meta"):
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def post_update(payload, secret="secreto-meta"):
    body = json.dumps(payload).encode()
    headers = {"X-Hub-Signature-256": _signature(body, secret)} if secret is not None else {}
    return call("post", "/whatsapp/webhook", content=body, headers=headers)


PAYLOAD = {"entry": [{"changes": [{"value": {"messages": [
    {"from": "34600111222", "type": "text", "text": {"body": "hola"}}]}}]}]}


def test_whatsapp_verify_ok():
    response = call("get", "/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=token-verificacion&hub.challenge=reto123")
    assert response.status_code == 200
    assert response.text == "reto123"


def test_whatsapp_verify_rejects_bad_token():
    response = call("get", "/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=otro&hub.challenge=reto123")
    assert response.status_code == 403


def test_whatsapp_invalid_signature_is_rejected(monkeypatch):
    sent = []
    monkeypatch.setattr(whatsapp, "send_message", lambda to, text: sent.append((to, text)) or asyncio.sleep(0))
    response = post_update(PAYLOAD, secret="secreto-falso")
    assert response.status_code == 403
    assert sent == []


def test_whatsapp_missing_secret_is_rejected(monkeypatch):
    monkeypatch.delenv("WHATSAPP_APP_SECRET")
    response = post_update(PAYLOAD, secret=None)
    assert response.status_code == 403


def test_whatsapp_help_message(monkeypatch):
    sent = []

    async def fake_send(to, text):
        sent.append((to, text))

    monkeypatch.setattr(whatsapp, "send_message", fake_send)
    response = post_update(PAYLOAD)
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert len(sent) == 1
    assert sent[0][0] == "34600111222"
    assert sent[0][1].startswith("Hola, soy España en datos.")


def test_whatsapp_question_returns_answer(monkeypatch):
    sent = []

    async def fake_send(to, text):
        sent.append((to, text))

    async def fake_query(intent, trace):
        return await ine.fetch(Replay(RECORDINGS["epa"]), intent, trace)

    monkeypatch.setattr(whatsapp, "send_message", fake_send)
    monkeypatch.setattr(ine, "query", fake_query)
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"from": "34600111222", "type": "text",
         "text": {"body": "¿Cuál fue la tasa de paro en España en 2024?"}}]}}]}]}
    response = post_update(payload)
    assert response.status_code == 200
    assert len(sent) == 1
    assert "España:" in sent[0][1]
    assert "Fuente oficial: https://www.ine.es/jaxiT3/Tabla.htm?t=" in sent[0][1]


def test_whatsapp_ignores_statuses_and_non_text(monkeypatch):
    sent = []

    async def fake_send(to, text):
        sent.append((to, text))

    monkeypatch.setattr(whatsapp, "send_message", fake_send)
    payload = {"entry": [{"changes": [{"value": {
        "statuses": [{"id": "1", "status": "read"}],
        "messages": [{"from": "34600111222", "type": "image", "image": {}}],
    }}]}]}
    response = post_update(payload)
    assert response.status_code == 200
    assert sent == []


def test_whatsapp_ine_error_returns_message(monkeypatch):
    sent = []

    async def fake_send(to, text):
        sent.append((to, text))

    async def failing(intent, trace):
        raise Unresolved("ine_error", "El INE no devolvió datos.")

    monkeypatch.setattr(whatsapp, "send_message", fake_send)
    monkeypatch.setattr(ine, "query", failing)
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"from": "34600111222", "type": "text", "text": {"body": "Tasa de paro de España en 2024"}}]}}]}]}
    response = post_update(payload)
    assert response.status_code == 200
    assert len(sent) == 1
    assert "El INE no devolvió datos." in sent[0][1]


def test_whatsapp_rate_limit(monkeypatch):
    sent = []

    async def fake_send(to, text):
        sent.append((to, text))

    monkeypatch.setattr(whatsapp, "send_message", fake_send)
    monkeypatch.setattr(main, "RATE", 1)
    assert post_update(PAYLOAD).status_code == 200
    assert post_update(PAYLOAD).status_code == 200
    assert sent[-1][1] == "Hay demasiadas consultas. Inténtalo en un minuto."


def test_verify_signature_rejects_wrong_format():
    assert whatsapp.verify_signature("secreto", b"{}", "sha256=") is False
    assert whatsapp.verify_signature("secreto", b"{}", "") is False
    assert whatsapp.verify_signature("", b"{}", _signature(b"{}")) is False
