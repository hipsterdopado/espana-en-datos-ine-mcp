import asyncio
import json

import httpx
import pytest

from app import llm

ACCOUNT_ID = "0123456789abcdef0123456789abcdef"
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
QUESTION = "¿Cuánto subió la cesta de la compra en Madrid en 2024?"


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


def test_valid_plan_is_validated_and_used(monkeypatch, cloudflare_env):
    calls = install_fake_client(monkeypatch, lambda *a: plan_response(VALID_PLAN))
    intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION))
    assert warnings == []
    assert intent is not None
    assert intent.recipe.key == "ipc"
    assert intent.territories == ("Madrid",)
    assert intent.resolved.table == "79182"
    # Endpoint REST oficial con el modelo por defecto y sin filtrar el token en la URL.
    assert calls[0]["url"] == (
        f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}"
        "/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    )
    assert calls[0]["headers"]["Authorization"] == "Bearer token-de-prueba"
    assert calls[0]["json"]["temperature"] == 0
    assert calls[0]["json"]["max_tokens"] == 512


def test_unknown_indicator_falls_back(monkeypatch, cloudflare_env):
    install_fake_client(monkeypatch, lambda *a: plan_response({"indicator": "unknown"}))
    intent, warnings = asyncio.run(llm.resolve_ambiguous("¿Qué tiempo hará?"))
    assert intent is None
    assert warnings == []


def test_invalid_json_falls_back(monkeypatch, cloudflare_env):
    install_fake_client(monkeypatch, lambda *a: FakeResponse(
        payload={"success": True, "result": {"response": "No lo sé, unas 42 unidades."}}))
    intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION))
    assert intent is None
    assert warnings


def test_plan_substituting_territory_falls_back(monkeypatch, cloudflare_env):
    plan = {**VALID_PLAN, "territories": ["España"], "territorial_level": "national",
            "breakdowns": []}
    install_fake_client(monkeypatch, lambda *a: plan_response(plan))
    intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION))
    assert intent is None
    assert warnings


def test_plan_outside_capabilities_falls_back(monkeypatch, cloudflare_env):
    # Salario de mujeres solo está verificado en Galicia, no en Madrid.
    plan = {"indicator": "wages", "territories": ["Madrid"],
            "territorial_level": "regional",
            "breakdowns": [{"dimension": "Sexo", "value": "Mujeres"}],
            "period": {"years": [2024], "count": 1, "open_range": False, "frequency": None},
            "comparison": False, "ranking": False, "analyses": ["latest", "series"]}
    install_fake_client(monkeypatch, lambda *a: plan_response(plan))
    intent, warnings = asyncio.run(llm.resolve_ambiguous(
        "¿Cuánto ganan las mujeres en Madrid en 2024?"))
    assert intent is None
    assert warnings


def test_429_quota_falls_back(monkeypatch, cloudflare_env):
    install_fake_client(monkeypatch, lambda *a: FakeResponse(status_code=429))
    intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION))
    assert intent is None
    assert any("Cuota" in warning for warning in warnings)


def test_http_error_logs_status_and_model_and_falls_back(monkeypatch, cloudflare_env, caplog):
    install_fake_client(monkeypatch, lambda *a: FakeResponse(status_code=403))
    with caplog.at_level("WARNING", logger="app.llm"):
        intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION))
    assert intent is None
    assert warnings
    assert "Workers AI planner HTTP 403" in caplog.text
    assert "@cf/meta/llama-3.3-70b-instruct-fp8-fast" in caplog.text
    # El log diagnóstico no debe filtrar el token ni la cuenta.
    assert "token-de-prueba" not in caplog.text
    assert ACCOUNT_ID not in caplog.text


def test_timeout_falls_back(monkeypatch, cloudflare_env):
    def handler(*args):
        raise httpx.ReadTimeout("timeout")

    install_fake_client(monkeypatch, handler)
    intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION))
    assert intent is None
    assert warnings


def test_missing_credentials_fall_back_without_http(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "cloudflare")
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    calls = install_fake_client(monkeypatch, lambda *a: plan_response(VALID_PLAN))
    intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION))
    assert intent is None
    assert warnings
    assert calls == []


def test_provider_none_never_calls_llm(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "none")
    calls = install_fake_client(monkeypatch, lambda *a: plan_response(VALID_PLAN))
    intent, warnings = asyncio.run(llm.resolve_ambiguous(QUESTION))
    assert intent is None
    assert warnings == []
    assert calls == []
