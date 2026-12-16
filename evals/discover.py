"""Record official MCP evidence for the V2 capability review."""
import asyncio
import gzip
import json
import re
import time
from datetime import UTC, datetime

from app.ine import TOOLS, aliases_for, checked, exact, identifier, name, resolve_filter, session
from app.main import ROOT
from app.recipes import RECIPES
from evals.record import Recorder

CASES = (
    ("ipc", "79181", "España", {}),
    ("ipc", "79182", "Madrid", {"grupos": "Alimentos y bebidas no alcohólicas"}),
    ("epa", "72986", "España", {}),
    ("epa", "72988", "Andalucía", {"sexo": "Mujeres", "edad": "De 20 a 24 años"}),
    ("epa", "72988", "España", {"edad": "Menores de 25 años"}),
    ("epa", "72988", "Andalucía", {"edad": "Menores de 25 años"}),
    ("population", "59583", "España", {}),
    ("population", "59238", "Madrid", {"sexo": "Mujeres", "edad": "25 años"}),
    ("housing", "80270", "España", {"vivienda": "Vivienda nueva"}),
    ("wages", "28191", "Galicia", {"sexo": "Mujeres"}),
    ("population", "59589", "Madrid", {}),
    ("population", "79543", "Madrid", {}),
    ("ipc", "76154", "Madrid", {}),
    # Fase 1 (quick wins): vivienda de segunda mano, variación mensual del
    # IPC, salarios de hombres y mediana, y generalización de candidatos.
    ("housing", "80270", "España", {"vivienda": "Vivienda segunda mano"}),
    ("housing", "80270", "Madrid", {"vivienda": "Vivienda segunda mano"}),
    ("ipc", "79181", "España", {"tipo": "Variación mensual"}),
    ("ipc", "79182", "Madrid", {"tipo": "Variación mensual"}),
    ("wages", "28191", "España", {"sexo": "Hombres"}),
    ("wages", "28191", "Galicia", {"sexo": "Hombres"}),
    ("wages", "28191", "España", {"medidas": "Mediana"}),
    ("wages", "28191", "Galicia", {"medidas": "Mediana"}),
    ("ipc", "79182", "Cataluña", {"grupos": "Alimentos y bebidas no alcohólicas"}),
    ("ipc", "79182", "Andalucía", {"grupos": "Alimentos y bebidas no alcohólicas"}),
    ("ipc", "79182", "Galicia", {"grupos": "Alimentos y bebidas no alcohólicas"}),
    ("population", "59589", "Barcelona", {}),
    ("population", "59589", "Sevilla", {}),
    ("ipc", "76154", "Barcelona", {}),
    ("ipc", "76154", "Sevilla", {}),
    # Fase 4: series largas y rangos libres (IPC mensual) y proyecciones.
    ("ipc", "79181", "España", {}, {"date": "20160101:20261231"}),
    ("ipc", "79181", "España", {}, {"date": "20240301:20240630"}),
    ("projection", "36643", "España", {}, {"date": "20500101:20501231"}),
    ("projection", "36680", "Madrid", {}, {"date": "20400101:20401231"}),
    ("projection", "36680", "Andalucía", {}, {"date": "20400101:20401231"}),
    ("households", "54562", "España", {}, {"date": "20400101:20401231"}),
    ("households", "54562", "Madrid", {}, {"date": "20400101:20401231"}),
)
TABLE_SEARCH = {"ipc": ["general grupos"], "epa": ["tasas paro"], "population": ["población residente"],
          "housing": ["vivienda nueva"], "wages": ["medias y percentiles"],
          "projection": ["población residente"], "households": ["hogares"]}


async def discover(case):
    key, table_id, territory, dimensions = case[:4]
    period = case[4] if len(case) > 4 else {"nult": 6}
    recipe = next(r for r in RECIPES if r.key == key)
    started = time.monotonic()
    evidence = {"table_id": table_id, "domain": key, "territory": territory,
                "requested_labels": dimensions, "period": period,
                "verified_at": datetime.now(UTC).isoformat()}
    async with asyncio.timeout(100), session() as client:
        recorder = Recorder(client)

        async def call(index, params):
            result = await recorder.call_tool(TOOLS[index], {"params": params})
            raw = "".join(part.text for part in result.content if part.type == "text")
            return checked([json.loads(raw)])[0]

        operation = await call(0, {"queries": [recipe.operation, recipe.code]})
        selected = next(o for o in operation["operations"] if o.get("Codigo") == recipe.code)
        options = await call(1, {"operations": [{"operation_id": identifier(selected),
                                                 "queries": TABLE_SEARCH[key]}], "top_n": 500, "det": 2})
        tables = checked(options["results_by_operation"])[0]["tables"]
        table = next(x for x in tables if identifier(x) == table_id)
        evidence["table"] = table
        group_data = await call(2, {"requests": [{"table_id": table_id}]})
        groups = checked(group_data["results_by_table"])[0]["selected_variables"]
        values_data = await call(3, {"det": 0, "requests": [
            {"table_id": table_id, "group_id": identifier(group), "top_n": 300} for group in groups
        ]})
        values = {str(group["group_id"]): group for group in checked(values_data["results"])}
        pairs = []
        filters = {}
        for group in groups:
            label = name(group)
            aliases = aliases_for(label, territory, key)
            # Dimensiones geográficas mixtas (PROH: CCAA y provincias en una
            # sola variable): manda el alias autonómico, no el provincial.
            if ("provincia" in label or "municipio" in label) and not re.search(
                    r"comunidades|autonom", label):
                aliases = [territory, f"{territory}, Comunidad de"]
            for pattern, requested in dimensions.items():
                if re.search(pattern, label) and not re.search("comunidades|autonom", label):
                    aliases = [requested]
            try:
                options = values[identifier(group)]["selected_values"]
                value = exact(options, aliases)
                if value:
                    variable = str(value["FK_Variable"])
                    if not variable.isdecimal():
                        raise ValueError("Identificador de variable inválido")
                    pair, matched = f"{variable}:{identifier(value)}", value["Nombre"]
                else:
                    pair, matched = resolve_filter(options, aliases)
            except ValueError:
                evidence["limit"] = f"No se resolvió el filtro {group['Nombre']} con las etiquetas devueltas."
                break
            filters[group["Nombre"]] = matched
            pairs.append(pair)
        else:
            evidence["filters"] = filters
            payload = await call(4, {"requests": [{"table_id": table_id, "tv": pairs, **period}],
                                     "det": 2, "tip": "AM"})
            segment = payload["results"][0]
            if "error" in segment:
                evidence["limit"] = segment["error"]
            else:
                assert segment["applied_filters"] == pairs
                assert segment["source"]["operation"]["id"] == identifier(selected)
                assert segment["source"]["table"]["url"] == f"https://www.ine.es/jaxiT3/Tabla.htm?t={table_id}"
                evidence["result"] = segment
        evidence["calls"] = recorder.calls
    evidence["duration_ms"] = round((time.monotonic() - started) * 1000)
    print(table_id, evidence.get("limit", "observaciones recibidas"), flush=True)
    return evidence


async def main():
    import sys

    target = ROOT / "evals/capabilities-evidence.json.gz"
    # Modo «probar un caso suelto» (Fase 0): python -m evals.discover 36643
    # re-graba solo los casos de esa tabla y los fusiona con la evidencia.
    selected = CASES
    if len(sys.argv) > 1:
        selected = [case for case in CASES if case[1] == sys.argv[1]]
        if not selected:
            raise SystemExit(f"Sin casos para la tabla {sys.argv[1]}.")
    semaphore = asyncio.Semaphore(3)
    async def limited(case):
        async with semaphore:
            return await discover(case)
    gathered = await asyncio.gather(*(limited(case) for case in selected), return_exceptions=True)
    failures = [item for item in gathered if isinstance(item, Exception)]
    if failures:
        for failure in failures:
            while isinstance(failure, BaseExceptionGroup):
                failure = failure.exceptions[0]
            print(type(failure).__name__, str(failure))
        raise SystemExit(1)
    incomplete = [entry["table_id"] for entry in gathered if "result" not in entry]
    if incomplete:
        raise SystemExit(f"Extracción incompleta en {incomplete}. Se conserva la grabación anterior.")
    if len(sys.argv) > 1 and target.exists():
        previous = json.loads(gzip.decompress(target.read_bytes()))
        keys = {(entry["table_id"], entry["territory"],
                 json.dumps(entry["requested_labels"], sort_keys=True),
                 json.dumps(entry.get("period", {"nult": 6}), sort_keys=True))
                for entry in gathered}
        merged = [entry for entry in previous
                  if (entry["table_id"], entry["territory"],
                      json.dumps(entry["requested_labels"], sort_keys=True),
                      json.dumps(entry.get("period", {"nult": 6}), sort_keys=True)) not in keys]
        merged.extend(gathered)
        gathered = merged
    target.write_bytes(gzip.compress(json.dumps(gathered, ensure_ascii=False).encode(), mtime=0))


if __name__ == "__main__":
    asyncio.run(main())
