"""Record official MCP evidence for the V2 capability review."""
import argparse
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
    # El LLM discrimina (España por defecto): IPC de alimentos nacional y
    # provincial, necesarios para «cesta de la compra» sin territorio y
    # para ofrecer la provincia como ámbito más cercano al municipio.
    ("ipc", "79181", "España", {"grupos": "Alimentos y bebidas no alcohólicas"}),
    ("ipc", "76154", "Málaga", {"grupos": "Alimentos y bebidas no alcohólicas"}),
    ("population", "59589", "Barcelona", {}),
    ("population", "59589", "Sevilla", {}),
    ("ipc", "76154", "Barcelona", {}),
    ("ipc", "76154", "Sevilla", {}),
    # Fase 2: padrón municipal (DPOP; la tabla 79543 de ECP solo cubre 83
    # municipios y queda sustituida) y vivienda en alquiler, hipotecas y
    # compraventas. El quinto elemento es la operación cuando difiere de la
    # receta y el sexto los términos de búsqueda de tablas.
    ("population", "29005", "Ronda", {}, "DPOP", ["padrón", "municipio"]),
    ("population", "29005", "Madrid", {}, "DPOP", ["padrón", "municipio"]),
    ("population", "29005", "Marbella", {}, "DPOP", ["padrón", "municipio"]),
    ("population", "29005", "Sevilla", {}, "DPOP", ["padrón", "municipio"]),
    ("population", "29005", "Málaga", {}, "DPOP", ["padrón", "municipio"]),
    ("population", "29005", "Barcelona", {}, "DPOP", ["padrón", "municipio"]),
    ("population", "29005", "Zaragoza", {}, "DPOP", ["padrón", "municipio"]),
    ("population", "29005", "Vitoria-Gasteiz", {}, "DPOP", ["padrón", "municipio"]),
    ("population", "29005", "Arriate", {}, "DPOP", ["padrón", "municipio"]),
    ("population", "29005", "Murcia", {}, "DPOP", ["padrón", "municipio"]),
    ("rent", "59056", "España", {"edificaci": "Total", "dato": "Variación anual"}),
    ("rent", "59056", "Madrid", {"edificaci": "Total", "dato": "Variación anual"}),
    ("rent", "59056", "Cataluña", {"edificaci": "Total", "dato": "Variación anual"}),
    ("rent", "59058", "Madrid", {"edificaci": "Total", "dato": "Variación anual"}),
    ("rent", "59060", "Ronda", {"dato": "Variación anual"}),
    ("rent", "59060", "Madrid", {"dato": "Variación anual"}),
    ("rent_reference", "72975", "España", {"dato": "Variación anual"}),
    ("mortgages", "76316", "España", {"naturaleza": "Viviendas", "importe": "Número de hipotecas"}),
    ("mortgages", "76316", "Madrid", {"naturaleza": "Viviendas", "importe": "Número de hipotecas"}),
    ("sales", "49280", "España", {"gimen": "General"}),
    ("sales", "49280", "Madrid", {"gimen": "General"}),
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
    ("tourism", "2074", "España", {"viajeros": "Viajero", "residencia": "Total"}),
    ("tourism", "2074", "Andalucía", {"viajeros": "Viajero", "residencia": "Total"}),
    ("tourism", "2074", "España", {"viajeros": "Pernoctaciones", "residencia": "Total"}),
    ("tourism", "2074", "Madrid", {"viajeros": "Pernoctaciones", "residencia": "Total"}),
    ("arrivals", "10823", "España", {"tipo de dato": "Dato base"}),
    ("arrivals", "10823", "Madrid", {"tipo de dato": "Dato base"}),
    ("employed", "65302", "España", {"sexo": "Ambos sexos", "edad": "Total"}),
    ("employed", "65302", "Andalucía", {"sexo": "Ambos sexos", "edad": "Total"}),
    ("employed", "65302", "España", {"sexo": "Mujeres", "edad": "Total"}),
    ("employed", "65302", "Andalucía", {"sexo": "Mujeres", "edad": "Total"}),
    ("employed", "65302", "España", {"sexo": "Hombres", "edad": "Total"}),
    ("employed", "65302", "Andalucía", {"sexo": "Hombres", "edad": "Total"}),
    ("active", "65293", "España", {"sexo": "Ambos sexos", "edad": "Total"}),
    ("active", "65293", "Andalucía", {"sexo": "Ambos sexos", "edad": "Total"}),
    ("active", "65293", "España", {"sexo": "Mujeres", "edad": "Total"}),
    ("active", "65293", "Andalucía", {"sexo": "Mujeres", "edad": "Total"}),
    ("active", "65293", "España", {"sexo": "Hombres", "edad": "Total"}),
    ("active", "65293", "Andalucía", {"sexo": "Hombres", "edad": "Total"}),
    ("epa", "72988", "España", {"sexo": "Mujeres", "edad": "Total"}),
    ("epa", "72988", "Andalucía", {"sexo": "Mujeres", "edad": "Total"}),
    ("epa", "72988", "España", {"sexo": "Hombres", "edad": "Total"}),
    ("epa", "72988", "Andalucía", {"sexo": "Hombres", "edad": "Total"}),
    ("births", "6507", "España", {"sexo": "Total"}),
    ("births", "6507", "Madrid", {"sexo": "Total"}),
    ("deaths", "58701", "España", {"nacionalidad": "Total"}),
    ("life_expectancy", "27153", "España", {"sexo": "Total", "edad": "0 años",
                                            "funciones": "Esperanza de vida"}),
    ("life_expectancy", "27154", "Madrid", {"sexo": "Total", "edad": "0 años",
                                            "funciones": "Esperanza de vida"}),
    ("vegetative", "1416", "España", {}),
    ("vegetative", "1450", "Madrid", {}),
    ("ipc", "79181", "España", {}, {"date": "20160101:20261231"}),
    ("ipc", "79181", "España", {}, {"date": "20240301:20240630"}),
    ("projection", "36643", "España", {}, {"date": "20500101:20501231"}),
    ("projection", "36680", "Madrid", {}, {"date": "20400101:20401231"}),
    ("projection", "36680", "Andalucía", {}, {"date": "20400101:20401231"}),
    ("households", "54562", "España", {}, {"date": "20400101:20401231"}),
    ("households", "54562", "Madrid", {}, {"date": "20400101:20401231"}),

    # Fase 5: censos, viviendas del censo e indicadores urbanos.
    ("census", "67988", "España", {}),
    ("census", "67988", "Andalucía", {}),
    ("dwellings", "3457", "España", {"tipo de vivienda": "Total viviendas"}),
    ("dwellings", "3457", "Andalucía", {"tipo de vivienda": "Vivienda principal"}),
    ("dwellings", "3457", "Andalucía", {"tipo de vivienda": "Vivienda secundaria"}),
    ("dwellings", "3457", "Andalucía", {"tipo de vivienda": "Vivienda vacía"}),
    ("dwellings", "3457", "Andalucía", {"tipo de vivienda": "Vivienda familiar"}),
    ("dwellings", "3457", "Andalucía", {"tipo de vivienda": "Vivienda colectiva"}),
    ("dwellings", "3457", "Andalucía", {"tipo de vivienda": "Vivienda no principal"}),
    ("urban", "69301", "Madrid", {}),
    ("urban", "69301", "Barcelona", {}),
    ("urban", "69301", "Sevilla", {}),
    ("urban", "69301", "València", {}),
)


TABLE_SEARCH = {"ipc": ["general grupos"], "epa": ["tasas paro"], "population": ["población residente"],
          "housing": ["vivienda nueva"], "wages": ["medias y percentiles"],
          "rent": ["vivienda en alquiler"], "rent_reference": ["arrendamientos de vivienda"],
          "mortgages": ["hipotecas"], "sales": ["compraventa"],
          "pib": ["Contabilidad Nacional Trimestral"], "ipca": ["general grupos"],
          "tourism": ["viajeros"], "arrivals": ["llegadas"], "employed": ["ocupados"],
          "active": ["activos"], "births": ["nacimientos"], "deaths": ["defunciones"],
          "life_expectancy": ["esperanza de vida"], "vegetative": ["saldo vegetativo"],
          "projection": ["población residente"], "households": ["hogares"],
          "census": ["población comunidad autónoma provincia sexo"], "dwellings": ["viviendas"],
          "urban": ["indicadores urbanos"]}


async def discover(case):
    key, table_id, territory, dimensions = case[:4]
    fifth = case[4] if len(case) > 4 else None
    if isinstance(fifth, dict):
        period = fifth
        operation_code = None
        table_search = None
    else:
        period = {"nult": 6}
        operation_code = fifth
        table_search = case[5] if len(case) > 5 else None
    recipe = next(r for r in RECIPES if r.key == key)
    code = operation_code or recipe.code
    if code == recipe.code or any(code == extra[0] for extra in recipe.extra_operations):
        operation_text, _ = recipe.search_terms(code)
    else:
        # La operación la fija el caso (padrón DPOP, IPVA...): el texto de
        # búsqueda de la operación es el propio código.
        operation_text = code
    search = [table_search] if table_search else TABLE_SEARCH[key]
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

        queries = [operation_text, code] if operation_text != code else [code]
        operation = await call(0, {"queries": queries})
        selected = next(o for o in operation["operations"] if o.get("Codigo") == code)
        options = await call(1, {"operations": [{"operation_id": identifier(selected),
                                                 "queries": search}], "top_n": 500, "det": 2})
        tables = checked(options["results_by_operation"])[0]["tables"]
        table = next(x for x in tables if identifier(x) == table_id)
        evidence["table"] = table
        group_data = await call(2, {"requests": [{"table_id": table_id}]})
        groups = checked(group_data["results_by_table"])[0]["selected_variables"]
        values_data = await call(3, {"det": 0, "requests": [
            # La dimensión municipal tiene miles de valores: se busca por nombre.
            {"table_id": table_id, "group_id": identifier(group), "top_n": 300,
             **({"queries": [territory]} if re.search(r"municipios?", name(group)) else {})}
            for group in groups
        ]})
        values = {str(group["group_id"]): group for group in checked(values_data["results"])}
        pairs = []
        filters = {}
        for group in groups:
            label = name(group)
            aliases = aliases_for(label, territory, key)
            if "provincia" in label or "municipio" in label:
                if re.search("comunidades|autonom", label):
                    aliases = [f"{territory}, Comunidad de", territory]
                else:
                    aliases = [territory, f"{territory}, Comunidad de"]
                if territory == "España":
                    aliases.append("Total Nacional")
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


async def main(argv=None):
    args = parse_args(argv)
    if args.list_cases:
        list_cases()
        return 0
    if args.case is not None:
        try:
            case = resolve_case(args.case)
        except ValueError as exc:
            print(exc)
            return 2
        try:
            evidence = await discover(case)
        except Exception as exc:  # noqa: BLE001 - el modo de un caso informa y sale con error
            print(type(exc).__name__, str(exc))
            return 1
        if "result" not in evidence:
            print(f"Extracción incompleta en {evidence['table_id']}: "
                  f"{evidence.get('limit', 'sin resultado')}. No se toca la grabación anterior.")
            return 1
        print(json.dumps(evidence, ensure_ascii=False))
        return 0
    # Modo «probar un caso suelto» (Fase 0): `python -m evals.discover 29005`
    # re-graba solo las tablas indicadas y mezcla el resultado con la
    # grabación anterior; sin argumentos re-graba todos los casos.
    wanted = set(args.tables)
    cases = [case for case in CASES if not wanted or case[1] in wanted]
    if wanted and not cases:
        raise SystemExit(f"Sin casos para las tablas {sorted(wanted)}.")
    semaphore = asyncio.Semaphore(3)
    async def limited(case):
        async with semaphore:
            return await discover(case)
    gathered = await asyncio.gather(*(limited(case) for case in cases), return_exceptions=True)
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
    if wanted:
        with gzip.open(ROOT / "evals/capabilities-evidence.json.gz", "rt", encoding="utf-8") as file:
            previous = json.load(file)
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
    target = ROOT / "evals/capabilities-evidence.json.gz"
    target.write_bytes(gzip.compress(json.dumps(gathered, ensure_ascii=False).encode(), mtime=0))
    return 0


def case_id(case):
    # Los casos tienen 4, 5 o 6 elementos (desde la Fase 2 el quinto es la
    # operación y el sexto los términos de búsqueda); el id usa los tres
    # primeros: <dominio>-<tabla>-<territorio>.
    return f"{case[0]}-{case[1]}-{case[2]}"


def resolve_case(spec):
    """Resolve a --case value to a single entry of CASES.

    Accepts the 1-based position in CASES, the case id
    ``<dominio>-<tabla>-<territorio>`` or a table id when it is unique.
    """
    if spec.isdecimal() and 1 <= int(spec) <= len(CASES):
        return CASES[int(spec) - 1]
    matches = [case for case in CASES if case_id(case) == spec]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        options = ", ".join(f"{i + 1}:{case_id(c)}" for i, c in enumerate(CASES) if c in matches)
        raise ValueError(f"Caso {spec!r} ambiguo; usa su posición: {options}.")
    by_table = [case for case in CASES if case[1] == spec]
    if len(by_table) == 1:
        return by_table[0]
    if len(by_table) > 1:
        options = ", ".join(f"{i + 1}:{case_id(c)}" for i, c in enumerate(CASES) if c in by_table)
        raise ValueError(f"Tabla {spec} en varios casos; usa su posición: {options}.")
    raise ValueError(f"Caso {spec!r} desconocido. Usa --list-cases para ver los {len(CASES)} casos.")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Graba evidencias oficiales del MCP para la revisión de capacidades.")
    parser.add_argument("--case", metavar="ID",
                        help="Probar un solo caso sin re-grabar la evidencia completa: "
                             "posición, id <dominio>-<tabla>-<territorio> o tabla cuando es única.")
    parser.add_argument("--list-cases", action="store_true",
                        help="Listar los casos con su posición y su id, sin ejecutar ninguno.")
    parser.add_argument("tables", nargs="*", metavar="TABLA",
                        help="Re-grabar solo estas tablas y mezclar el resultado con la "
                             "grabación anterior; sin tablas re-graba todos los casos.")
    return parser.parse_args(argv)


def list_cases():
    for index, case in enumerate(CASES, start=1):
        print(f"{index:>2}  {case_id(case)}")


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
