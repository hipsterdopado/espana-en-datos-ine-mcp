"""El LLM discrimina: España por defecto, pregunta por el ámbito más
cercano y memoria conversacional, sin regla por frase.

El LLM interpreta la pregunta (qué indicador, qué territorio, qué
periodo, si falta algo) y el código determinista solo comprueba que esa
combinación existe de verdad en el INE. Cuando falta algo, el bot
pregunta una cosa concreta en vez de soltar un muro de texto.
"""

import asyncio
import json

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app import ine, llm, main, telegram
from app.models import Breakdown, PeriodSelection, QueryPlan
from app.recipes import Unresolved, nearest_question, route
from evals.discover import CASES, TABLE_SEARCH

ACCOUNT_ID = "0123456789abcdef0123456789abcdef"
FOOD = {"dimension": "Grupos ECOICOP ver.2", "value": "Alimentos y bebidas no alcohólicas"}


def food_plan(territories=("España",), level="national", years=(2024,)):
    return {"indicator": "ipc", "territories": list(territories), "territorial_level": level,
            "breakdowns": [FOOD],
            "period": {"years": list(years), "count": 1, "open_range": False, "frequency": None},
            "comparison": False, "ranking": False, "analyses": ["latest", "series"]}


def food_query_plan(territories=("Ronda",), level="municipality", years=(2024,)):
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


def plan_response(plan):
    return FakeResponse(payload={"success": True, "result": {"response": json.dumps(plan)}})


# --- Regresión: la tabla de búsqueda cubre todos los dominios -------------

def test_every_case_domain_has_table_search_entry():
    # La definición de TABLE_SEARCH se perdió en un commit de la Fase 5 y
    # cualquier ejecución de discover.py fallaba con NameError. Este test
    # habría pillado esa regresión.
    missing = sorted({case[0] for case in CASES} - set(TABLE_SEARCH))
    assert missing == []


# --- Principio 1: España por defecto -------------------------------------

def test_planner_defaults_to_spain_when_no_territory(monkeypatch, cloudflare_env):
    install_fake_client(monkeypatch, lambda *a: plan_response(food_plan()))
    intent, warnings = asyncio.run(
        llm.resolve_ambiguous("¿Cuánto ha subido la cesta de la compra en 2024?"))
    assert intent is not None
    assert intent.territories == ("España",)
    assert intent.resolved.capability_ids == ("ipc.food.national",)
    assert warnings == []


def test_planner_spain_substitution_still_rejected(monkeypatch, cloudflare_env):
    install_fake_client(monkeypatch, lambda *a: plan_response(food_plan()))
    intent, warnings = asyncio.run(
        llm.resolve_ambiguous("¿Cuánto ha subido la cesta de la compra en Madrid en 2024?"))
    assert intent is None
    assert warnings == ["El planificador no pudo interpretar la pregunta. "
                        "Se mantiene el modo determinista."]


def test_planner_prompt_tells_model_about_default_and_followups(monkeypatch, cloudflare_env):
    calls = install_fake_client(monkeypatch, lambda *a: plan_response(food_plan()))
    asyncio.run(llm.resolve_ambiguous("¿Cuánto ha subido la cesta de la compra en 2024?"))
    system = calls[0]["json"]["messages"][0]["content"]
    assert "Territorio por defecto" in system
    assert 'usa ["España"]' in system
    assert "Seguimientos" in system
    user = calls[0]["json"]["messages"][1]["content"]
    assert user.startswith("Fecha actual: ")


# --- Principio 3: memoria y seguimientos ---------------------------------

def test_planner_followup_territory_inherits_years(monkeypatch, cloudflare_env):
    previous = route("IPC de alimentos en España en 2024").resolved.plan
    calls = install_fake_client(monkeypatch, lambda *a: plan_response(
        food_plan(("Madrid",), "regional")))
    intent, warnings = asyncio.run(llm.resolve_ambiguous("Madrid", previous))
    assert intent is not None
    assert intent.territories == ("Madrid",)
    assert intent.resolved.plan.period.years == (2024,)
    assert intent.resolved.capability_ids == ("ipc.food.regional",)
    assert warnings == []
    user = calls[0]["json"]["messages"][1]["content"]
    assert "Plan anterior validado (contexto de seguimiento)" in user


def test_planner_new_question_does_not_inherit_previous_territory(monkeypatch, cloudflare_env):
    previous = route("IPC de alimentos en Madrid en 2024").resolved.plan
    install_fake_client(monkeypatch, lambda *a: plan_response(
        food_plan(("Madrid",), "regional")))
    intent, _ = asyncio.run(llm.resolve_ambiguous(
        "¿Cuánto ha subido la cesta de la compra en 2024?", previous))
    assert intent is None


def test_planner_causal_guard_blocks_even_with_previous_plan(monkeypatch, cloudflare_env):
    previous = route("IPC de alimentos en España en 2024").resolved.plan
    install_fake_client(monkeypatch, lambda *a: plan_response(food_plan()))
    intent, _ = asyncio.run(llm.resolve_ambiguous("¿Por qué subió el IPC?", previous))
    assert intent is None


def test_followup_madrid_after_national_plan():
    previous = route("IPC de alimentos en España en 2024").resolved.plan
    followup = route("Madrid", previous_plan=previous)
    assert followup.recipe.key == "ipc"
    assert followup.territories == ("Madrid",)
    assert followup.resolved.plan.territorial_level == "regional"
    assert followup.resolved.plan.period.years == (2024,)
    assert followup.resolved.plan.breakdowns[0].value == "Alimentos y bebidas no alcohólicas"


def test_followup_andalucia_after_national_plan():
    previous = route("IPC de alimentos en España en 2024").resolved.plan
    followup = route("¿Y en Andalucía?", previous_plan=previous)
    assert followup.territories == ("Andalucía",)
    assert followup.resolved.plan.territorial_level == "regional"


def test_followup_year_after_national_plan():
    previous = route("IPC de alimentos en España en 2024").resolved.plan
    followup = route("¿Y en 2023?", previous_plan=previous)
    assert followup.territories == ("España",)
    assert followup.resolved.plan.period.years == (2023,)


def test_followup_malaga_after_ronda_pending_plan():
    pending = food_query_plan()
    followup = route("Málaga", previous_plan=pending)
    assert followup.recipe.key == "ipc"
    assert followup.territories == ("Málaga",)
    assert followup.resolved.plan.territorial_level == "province"
    assert followup.resolved.capability_ids == ("ipc.food.province",)


def test_unrelated_question_does_not_reuse_previous_plan():
    previous = route("IPC de alimentos en España en 2024").resolved.plan
    with pytest.raises(Unresolved):
        route("¿Qué tiempo hará mañana?", previous_plan=previous)


# --- Principio 2: ámbito más cercano --------------------------------------

def test_nearest_question_offers_province_region_spain():
    text, pending = nearest_question(food_query_plan())
    assert text == ("IPC de alimentos no se publica por municipio. "
                    "¿Te vale la provincia de Málaga, Andalucía o España?")
    assert pending.territories == ("Ronda",)
    assert pending.territorial_level == "municipality"


def test_nearest_question_none_when_spain_already():
    assert nearest_question(food_query_plan(("España",), "national")) is None


def test_nearest_question_general_ipc_offers_same_scopes():
    plan = QueryPlan(indicator="ipc", territories=("Ronda",), territorial_level="municipality",
                     period=PeriodSelection(years=(2024,), count=1))
    text, _ = nearest_question(plan)
    assert text == ("Variación anual del IPC no se publica por municipio. "
                    "¿Te vale la provincia de Málaga, Andalucía o España?")


# --- Extremo a extremo en Telegram ----------------------------------------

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
            "retrieved_at": "2026-12-18T00:00:00+00:00", "cached": False}


def test_telegram_asks_nearest_territory_and_followup_answers(monkeypatch, telegram_env, sent, attachments):
    async def attempted_resolve(question, previous=None, attempted=None):
        attempted.append(food_query_plan())
        return None, ["El planificador no pudo interpretar la pregunta. "
                      "Se mantiene el modo determinista."]

    async def fake_query(intent, trace):
        return food_rows("Málaga", [(2024, 2.8)]), source_for("76154")

    monkeypatch.setattr(main, "resolve_ambiguous", attempted_resolve)
    monkeypatch.setattr(ine, "query", fake_query)
    response = post_update({"update_id": 1, "message": {"chat": {"id": 123},
                                                       "text": "Cuánto ha subido la cesta de la compra en Ronda en 2024"}})
    assert response.status_code == 200
    assert len(sent) == 1
    assert sent[0][1].startswith("IPC de alimentos no se publica por municipio. "
                                 "¿Te vale la provincia de Málaga, Andalucía o España?")
    assert "El planificador no pudo interpretar" in sent[0][1]
    assert telegram.CONTEXTS[123]["indicator"] == "ipc"
    assert telegram.CONTEXTS[123]["territories"] == ["Ronda"]

    # El seguimiento («Málaga») responde sin repetir la pregunta entera.
    response = post_update({"update_id": 2, "message": {"chat": {"id": 123}, "text": "Málaga"}})
    assert response.status_code == 200
    assert len(sent) == 2
    assert "Málaga: 2,8 % (2024-01-01)" in sent[1][1]
    assert "Fuente oficial: https://www.ine.es/jaxiT3/Tabla.htm?t=76154" in sent[1][1]


def test_telegram_default_spain_answer_says_so(monkeypatch, telegram_env, sent, attachments):
    async def fake_resolve(question, previous=None, attempted=None):
        return route("IPC de alimentos en España en 2024"), []

    async def fake_query(intent, trace):
        return food_rows("España", [(2024, 3.1)]), source_for("79181")

    monkeypatch.setattr(main, "resolve_ambiguous", fake_resolve)
    monkeypatch.setattr(ine, "query", fake_query)
    response = post_update({"update_id": 3, "message": {"chat": {"id": 123},
                                                       "text": "¿Cuánto ha subido la cesta de la compra en 2024?"}})
    assert response.status_code == 200
    assert len(sent) == 1
    assert "España: 3,1 % (2024-01-01)" in sent[0][1]
    assert "Sin territorio en la pregunta: se muestra el dato de España (media nacional)." in sent[0][1]


def test_telegram_start_clears_context(monkeypatch, telegram_env, sent, attachments):
    async def fake_resolve(question, previous=None, attempted=None):
        # Solo la pregunta completa se resuelve; «Madrid» solo no tiene indicador.
        if "cesta" in question:
            return route("IPC de alimentos en España en 2024"), []
        return None, []

    async def fake_query(intent, trace):
        return food_rows("España", [(2024, 3.1)]), source_for("79181")

    monkeypatch.setattr(main, "resolve_ambiguous", fake_resolve)
    monkeypatch.setattr(ine, "query", fake_query)
    post_update({"update_id": 4, "message": {"chat": {"id": 123},
                                             "text": "¿Cuánto ha subido la cesta de la compra en 2024?"}})
    assert 123 in telegram.CONTEXTS
    response = post_update({"update_id": 5, "message": {"chat": {"id": 123}, "text": "/start"}})
    assert response.status_code == 200
    assert 123 not in telegram.CONTEXTS
    assert sent[-1][1].startswith("Hola, soy España en datos.")
    # Sin contexto, «Madrid» ya no es un seguimiento: pide el indicador.
    response = post_update({"update_id": 6, "message": {"chat": {"id": 123}, "text": "Madrid"}})
    assert response.status_code == 200
    assert "Indica un indicador" in sent[-1][1]
    assert "Madrid: " not in sent[-1][1]
