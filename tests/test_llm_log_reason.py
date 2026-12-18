"""El log del fallback del planificador registra tipo y motivo, sin secretos.

El fallback de Workers AI registraba solo el tipo de excepción
(``Workers AI planner fallback: ValueError``), así que en producción no se
podía distinguir un territorio inventado de un JSON inválido o de un
servicio ocupado. Ahora registra también el motivo fijo de validación
para ``ValueError`` y el estado y el motivo para ``Unresolved``. Nunca se
registra la pregunta, la respuesta del LLM, el token ni la cuenta.
"""

import asyncio
import json

import pytest

from app import llm
from app.recipes import Unresolved

ACCOUNT_ID = "0123456789abcdef0123456789abcdef"
QUESTION = "¿Cuánto subió la cesta de la compra en Madrid en 2024?"
VALID_PLAN = {
    "indicator": "ipc",
    "territories": ["Madrid"],
    "territorial_level": "regional",
    "breakdowns": [{"dimension": "Grupos ECOICOP ver.2",
                    "value": "Alimentos y bebidas no alcohólicas"}],
    "period": {"years": [2024], "count": 1, "open_range": False, "frequency": None},
    "comparison": False,
    "ranking": False,
    "analyses": ["latest", "series"],
}


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        return None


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
    return FakeResponse(payload={"success": True,
                                 "result": {"response": json.dumps(plan)}})


def test_value_error_logs_type_and_reason(monkeypatch, cloudflare_env, caplog):
    """Un territorio inventado por el planificador registra tipo y motivo."""
    # Gondor no es un territorio verificado (Ronda sí lo es desde la Fase 2).
    plan = {**VALID_PLAN, "territories": ["Gondor"]}
    raw = json.dumps(plan)
    install_fake_client(monkeypatch, lambda *a: plan_response(plan))
    with caplog.at_level("WARNING", logger="app.llm"):
        intent, warnings = asyncio.run(
            llm.resolve_ambiguous("¿Cuánto subió el IPC en 2024?"))
    assert intent is None
    assert warnings
    assert "Workers AI planner fallback: ValueError" in caplog.text
    assert "Territorio no reconocido: Gondor" in caplog.text
    # Sin secretos ni contenido de la respuesta: solo el motivo fijo.
    assert "token-de-prueba" not in caplog.text
    assert ACCOUNT_ID not in caplog.text
    assert raw not in caplog.text
    assert "¿Cuánto subió el IPC en 2024?" not in caplog.text


def test_invalid_json_logs_reason(monkeypatch, cloudflare_env, caplog):
    """Una respuesta sin JSON registra el motivo de validación."""
    install_fake_client(monkeypatch, lambda *a: FakeResponse(
        payload={"success": True, "result": {"response": "No lo sé, unas 42 unidades."}}))
    with caplog.at_level("WARNING", logger="app.llm"):
        intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION))
    assert intent is None
    assert warnings
    assert "Workers AI planner fallback: ValueError" in caplog.text
    assert "El planificador no devolvió JSON." in caplog.text
    assert "No lo sé, unas 42 unidades." not in caplog.text
    assert "token-de-prueba" not in caplog.text


def test_unresolved_unsupported_warns_cannot_interpret(monkeypatch, cloudflare_env):
    """Una combinación no verificada avisa de que no pudo interpretar la pregunta.

    No es un fallo de disponibilidad: el planificador respondió, pero la
    combinación propuesta no está verificada (p. ej. una pregunta sin
    territorio, como «Cuánto ha subido la cesta de la compra en 2024»).
    """
    def _unsupported(_plan):
        raise Unresolved("unsupported", "La combinación de indicador, territorio, "
                                        "nivel y desglose no está verificada.")

    install_fake_client(monkeypatch, lambda *a: plan_response(VALID_PLAN))
    monkeypatch.setattr(llm, "intent_from_plan", _unsupported)
    intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION))
    assert intent is None
    assert warnings == ["El planificador no pudo interpretar la pregunta. "
                        "Se mantiene el modo determinista."]


def test_value_error_warns_cannot_interpret(monkeypatch, cloudflare_env):
    """Un territorio inventado avisa de que no pudo interpretar la pregunta."""
    plan = {**VALID_PLAN, "territories": ["Gondor"]}
    install_fake_client(monkeypatch, lambda *a: plan_response(plan))
    intent, warnings = asyncio.run(
        llm.resolve_ambiguous("¿Cuánto subió el IPC en 2024?"))
    assert intent is None
    assert warnings == ["El planificador no pudo interpretar la pregunta. "
                        "Se mantiene el modo determinista."]


def test_unresolved_busy_logs_status_and_reason(monkeypatch, cloudflare_env, caplog):
    """Un Unresolved con estado busy registra tipo, estado y motivo."""
    def _busy(_plan):
        raise Unresolved("busy", "El servicio está atendiendo otras consultas. "
                                 "Inténtalo en unos segundos.")

    install_fake_client(monkeypatch, lambda *a: plan_response(VALID_PLAN))
    monkeypatch.setattr(llm, "intent_from_plan", _busy)
    with caplog.at_level("WARNING", logger="app.llm"):
        intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION))
    assert intent is None
    assert warnings
    assert "Workers AI planner fallback: Unresolved" in caplog.text
    assert "status=busy" in caplog.text
    assert "El servicio está atendiendo otras consultas." in caplog.text
    assert "token-de-prueba" not in caplog.text
    assert ACCOUNT_ID not in caplog.text
