"""Regenerate versioned examples and contract recordings against the official MCP."""
import asyncio
import json
from pathlib import Path

from app.ine import fetch, session
from app.main import build_result
from app.recipes import RECIPES, route

ROOT = Path(__file__).resolve().parents[1]


class Recorder:
    def __init__(self, client):
        self.client = client
        self.calls = []

    async def call_tool(self, name, args):
        value = await self.client.call_tool(name, args)
        raw = "".join(part.text for part in value.content if part.type == "text")
        self.calls.append({"tool": name, "args": args, "text": raw,
                           "error": bool(getattr(value, "is_error", getattr(value, "isError", False)))})
        return value


async def capture(recipe):
    trace = []
    async with asyncio.timeout(90), session() as client:
        recorder = Recorder(client)
        intent = route(recipe.example)
        rows, source = await fetch(recorder, intent, trace)
    print(recipe.key, source["table"], len(rows), flush=True)
    result = build_result(intent, rows, source, trace)
    result["source"]["cached"] = True
    example = {"id": recipe.key, "label": recipe.label, "question": recipe.example, "result": result}
    return example, recorder.calls


async def record():
    captured = await asyncio.gather(*(capture(recipe) for recipe in RECIPES))
    examples = [example for example, _ in captured]
    fixtures = {example["id"]: calls for example, calls in captured}
    for path, data in [("frontend/examples.json", examples), ("tests/recordings.json", fixtures)]:
        target = ROOT / path
        pending = target.with_suffix(".tmp")
        pending.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        pending.replace(target)


if __name__ == "__main__":
    asyncio.run(record())
