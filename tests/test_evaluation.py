import asyncio
import copy
import json
import re
from decimal import Decimal
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest
import yaml
from httpx import ASGITransport, AsyncClient

from app import ine, main
from app.recipes import Unresolved, route

ROOT = main.ROOT
CASES = yaml.safe_load((ROOT / "evals/questions.yaml").read_text())
RECORDINGS = json.loads((ROOT / "tests/recordings.json").read_text())
EXAMPLES = {item["id"]: item["result"] for item in main.examples()}


class Replay:
    def __init__(self, calls):
        self.calls = iter(calls)
        self.seen = []

    async def call_tool(self, name, args):
        recorded = next(self.calls)
        assert (name, args) == (recorded["tool"], recorded["args"])
        self.seen.append(name)
        return SimpleNamespace(is_error=recorded["error"],
                               content=[SimpleNamespace(type="text", text=recorded["text"])])


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_questions(case):
    if case["mode"] == "guardrail":
        with pytest.raises(Unresolved) as refusal:
            route(case["question"])
        assert refusal.value.status == case["status"]
        return
    intent = route(case["question"])
    assert intent.recipe.key == case["domain"]
    assert list(intent.territories) == case["territories"]
    assert list(intent.years) == case["years"]
    if "date_range" in case:
        assert list(intent.date_range) == case["date_range"]
    if "count" in case:
        assert intent.resolved.plan.period.count == case["count"]
    if case["mode"] != "contract":
        return

    trace = []
    calls = RECORDINGS[case["domain"]]
    replay = Replay(calls)
    rows, source = asyncio.run(ine.fetch(replay, intent, trace))
    result = main.build_result(intent, rows, source, trace)
    saved = EXAMPLES[intent.recipe.key]
    assert replay.seen == [step["tool"] for step in trace] == ine.TOOLS
    assert source["operation"] and source["table"] and source["period"]
    assert urlparse(source["url"]).hostname == "www.ine.es"
    assert source["url"] == saved["source"]["url"]
    step_four = json.loads(calls[3]["text"])
    allowed = {f'{v["FK_Variable"]}:{v["Id"]}' for answer in step_four["results"]
               for v in answer["selected_values"]}
    for territory, pairs in source["filter_ids"].items():
        assert territory in intent.territories
        assert set(pairs).issubset(allowed)
        assert pairs == saved["source"]["filter_ids"][territory]
    assert rows == saved["table"]
    assert result["answer"] == saved["answer"]
    assert saved["source"]["cached"] and saved["source"]["retrieved_at"]
    # Las series en miles (EPA: ocupados y activos) se presentan en personas
    # con el factor declarado en el registro; la comparación aplica ese factor.
    returned_values = {point["Valor"] * intent.resolved.scale_factor
                       for segment in json.loads(calls[4]["text"])["results"]
                       for series in segment["results"] for point in series["Data"]}
    assert {row["value"] for row in rows}.issubset(returned_values)
    by_id = {row["id"]: row for row in rows}
    assert set(result["answer_inputs"]).issubset(by_id)
    referenced_rows = [by_id[key] for key in result["answer_inputs"]]
    allowed_text = [text for row in referenced_rows for text in (row["period"], main.number(row["value"]))]
    allowed_text.extend(main.number(item["value"]) for item in result["calculations"]
                        if "value" in item and set(item["inputs"]).issubset(result["answer_inputs"]))
    token = r"−?\d+(?: \d{3})*(?:,\d+)?"
    assert set(re.findall(token, result["answer"])).issubset(re.findall(token, " ".join(allowed_text)))
    for calculation in result["calculations"]:
        values = [Decimal(str(by_id[key]["value"])) for key in calculation["inputs"]]
        kind = calculation["kind"]
        if kind == "ranking":
            assert values == sorted(values, reverse=True)
            continue
        if kind in {"latest", "minimum", "maximum"}:
            expected = values[0]
        elif kind == "difference":
            expected = values[-1] - values[0]
        elif kind == "territorial_gap":
            expected = values[0] - values[-1]
        elif kind == "relative_change":
            expected = round((values[-1] - values[0]) / values[0] * 100, 4)
        elif kind == "base_100":
            expected = round(values[-1] / values[0] * 100, 4)
        else:
            assert kind == "mean"
            expected = round(sum(values) / len(values), 4)
        assert Decimal(str(calculation["value"])) == expected


def altered_recording(transform):
    calls = copy.deepcopy(RECORDINGS["ipc"])
    payload = json.loads(calls[-1]["text"])
    transform(payload)
    calls[-1]["text"] = json.dumps(payload)
    return Replay(calls)


def requests(*questions):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            return [await client.post("/api/query", json={"question": q}) for q in questions]
    return asyncio.run(send())


def test_empty_mcp_has_no_claims(monkeypatch):
    replay = altered_recording(lambda payload: payload.update(
        results=[{"error": "No data obtained for table with specified filters."}]))
    async def unavailable(intent, trace):
        return await ine.fetch(replay, intent, trace)
    monkeypatch.setattr(ine, "query", unavailable)
    main.CACHE.clear()
    main.VISITS.clear()
    response, = requests("¿Cómo ha evolucionado la inflación en España?")
    data = response.json()
    assert data["status"] == "no_data"
    assert data["source"] is None
    assert data["table"] == data["calculations"] == []
    assert [step["tool"] for step in data["trace"]] == ine.TOOLS


def test_rejects_mismatched_unit():
    def wrong_unit(payload):
        payload["results"][0]["results"][0]["Unidad"]["Nombre"] = "Euros"
    with pytest.raises(Unresolved, match="unidad"):
        asyncio.run(ine.fetch(altered_recording(wrong_unit),
                              route("¿Cómo ha evolucionado la inflación en España?"), []))


def test_cache_preserves_original_provenance(monkeypatch):
    count = 0
    async def recorded(intent, trace):
        nonlocal count
        count += 1
        return await ine.fetch(Replay(RECORDINGS["epa"]), intent, trace)
    monkeypatch.setattr(ine, "query", recorded)
    main.CACHE.clear()
    main.VISITS.clear()
    question = "¿Cuál fue la tasa de paro en España en 2024?"
    first, second = [response.json() for response in requests(
        question, "Tasa de paro de España en 2024")]
    assert first["source"]["cached"] is False
    assert second["source"]["cached"] is True
    assert first["source"]["retrieved_at"] == second["source"]["retrieved_at"]
    assert first["trace"] == second["trace"]
    assert count == 1
    main.CACHE.clear()


def test_api_rate_limit_and_validation(monkeypatch):
    monkeypatch.setattr(main, "RATE", 1)
    main.VISITS.clear()
    invalid, unsupported, rate_limit = requests("x" * 401, "Inventa el IPC", "Inventa el IPC")
    assert invalid.status_code == 422
    assert unsupported.json()["status"] == "unsupported"
    assert rate_limit.status_code == 429
    assert rate_limit.headers["retry-after"] == "60"
    main.VISITS.clear()


def test_display_keeps_negative_fraction_sign():
    assert main.number(-0.4) == "−0,4"
