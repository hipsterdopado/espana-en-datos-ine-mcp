"""Live smoke test. Run with an installed MCP server and network access to INE."""
import asyncio

from app import ine
from app.recipes import RECIPES, route

EXTRA = [
    "IPC de Madrid en 2026",
    "Tasa de paro de Andalucía en 2024",
    "Población de España en 2024",
    "Salario medio anual de Galicia en 2023",
    "Precio de vivienda de Cataluña en 2025",
    "IPC de España en 1900",
]


async def main():
    semaphore = asyncio.Semaphore(3)
    async def run(question):
        trace = []
        expected = "no_data" if question.endswith("1900") else "ok"
        async with semaphore:
            try:
                rows, source = await ine.query(route(question), trace)
                actual = "ok"
                details = f"{source['table_id']} · {len(rows)} observaciones"
            except ValueError as exc:
                actual, details = getattr(exc, "status", "error"), str(exc)
        passed = actual == expected and [step["tool"] for step in trace] == ine.TOOLS
        print(f"{'OK' if passed else 'FALLO'} | {question} | {actual} | {details}", flush=True)
        return passed
    outcomes = await asyncio.gather(*(run(q) for q in [r.example for r in RECIPES] + EXTRA))
    print(f"{sum(outcomes)}/{len(outcomes)} comprobaciones en vivo")
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
