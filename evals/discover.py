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
    # Fase 3a: PIB (CNTR2010 trimestral, CRE per cápita) e IPCA nacional.
    ("pib", "67822", "España",
     {"tipo": "Datos ajustados de estacionalidad y calendario",
      "agregados": "Producto interior bruto a precios de mercado",
      "niveles": "Variación trimestral"}),
    ("pib", "67822", "España",
     {"tipo": "Datos ajustados de estacionalidad y calendario",
      "agregados": "Producto interior bruto a precios de mercado",
      "niveles": "Variación anual"}),
    ("pib", "80110", "España", {"magnitud": "Dato base"}, "CRE", "Contabilidad Regional"),
    ("pib", "80110", "Madrid", {"magnitud": "Dato base"}, "CRE", "Contabilidad Regional"),
    ("ipca", "67256", "España", {"grupos": "Índice general", "tipo": "Variación anual"}),
)
TABLE_SEARCH = {"ipc": ["general grupos"], "epa": ["tasas paro"], "population": ["población residente"],
          "housing": ["vivienda nueva"], "wages": ["medias y percentiles"],
          "pib": ["Contabilidad Nacional Trimestral"], "ipca": ["general grupos"]}


async def discover(case):
    key, table_id, territory, dimensions = case[:4]
    # Quinto y sexto elementos opcionales: código de operación distinto del
    # de la receta (el PIB usa CNTR2010 y CRE) y búsqueda de sus tablas.
    operation_code = case[4] if len(case) > 4 else None
    table_search = case[5] if len(case) > 5 else None
    recipe = next(r for r in RECIPES if r.key == key)
    operation_text, search = recipe.search_terms(operation_code) if operation_code else (recipe.operation, None)
    search = [table_search] if table_search else TABLE_SEARCH[key]
    started = time.monotonic()
    evidence = {"table_id": table_id, "domain": key, "territory": territory,
                "requested_labels": dimensions, "verified_at": datetime.now(UTC).isoformat()}
    async with asyncio.timeout(100), session() as client:
        recorder = Recorder(client)

        async def call(index, params):
            result = await recorder.call_tool(TOOLS[index], {"params": params})
            raw = "".join(part.text for part in result.content if part.type == "text")
            return checked([json.loads(raw)])[0]

        code = operation_code or recipe.code
        operation = await call(0, {"queries": [operation_text, code]})
        selected = next(o for o in operation["operations"] if o.get("Codigo") == code)
        options = await call(1, {"operations": [{"operation_id": identifier(selected),
                                                 "queries": search}], "top_n": 500, "det": 2})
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
            if ("provincia" in label or "municipio" in label) and not re.search(
                    "comunidades|autonom", label):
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
            payload = await call(4, {"requests": [{"table_id": table_id, "tv": pairs, "nult": 6}],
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
    semaphore = asyncio.Semaphore(3)
    async def limited(case):
        async with semaphore:
            return await discover(case)
    gathered = await asyncio.gather(*(limited(case) for case in CASES), return_exceptions=True)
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
    target = ROOT / "evals/capabilities-evidence.json.gz"
    target.write_bytes(gzip.compress(json.dumps(gathered, ensure_ascii=False).encode(), mtime=0))


if __name__ == "__main__":
    asyncio.run(main())
