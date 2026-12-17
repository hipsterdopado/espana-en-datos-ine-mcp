import asyncio
import json
import os
import re
import shlex
import shutil
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from urllib.parse import urlparse

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, FiniteFloat

from .recipes import Unresolved, normalize

TOOLS = [
    "ine_select_operation", "ine_select_multiple_tables", "ine_select_multiple_table_groups",
    "ine_select_multiple_values", "ine_select_multiple_table_data",
]
COMMAND = shlex.split(os.getenv("INE_MCP_COMMAND", "ine-mcp"))
TIMEOUT = float(os.getenv("QUERY_TIMEOUT", "45"))


class Observation(BaseModel):
    id: str
    territory: str
    period: str
    value: FiniteFloat
    unit: str
    status: str | None = None


def installed():
    return bool(COMMAND and shutil.which(COMMAND[0]))


@asynccontextmanager
async def session():
    if not installed():
        raise Unresolved("ine_error", "El proceso MCP del INE no está disponible.")
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "LANG", "SSL_CERT_FILE", "SSL_CERT_DIR",
               "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY"}
    env = {key: value for key, value in os.environ.items() if key in allowed}
    params = StdioServerParameters(command=COMMAND[0], args=COMMAND[1:],
                                  env={**env, "MCP_TRANSPORT": "stdio"})
    with open(os.devnull, "w") as stderr:
        async with stdio_client(params, errlog=stderr) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                yield client


def name(item):
    return normalize(str(item.get("Nombre", "")))


def identifier(item):
    value = str(item.get("Id", ""))
    if not re.fullmatch(r"\d+", value):
        raise Unresolved("ine_error", "El INE devolvió un identificador inesperado.")
    return value


def checked(items):
    for item in items:
        if "error" in item:
            if str(item["error"]).startswith(("No data obtained", "No tables found")):
                raise Unresolved("no_data", "El INE no devolvió datos para esta selección.")
            raise Unresolved("ine_error", "El INE no pudo completar la consulta.")
    return items


def exact(items, aliases):
    for alias in aliases:
        matches = [item for item in items if name(item) == normalize(alias)]
        if len(matches) == 1:
            return matches[0]
    return None


def select_table(tables, intent):
    if intent.resolved is None:
        raise Unresolved("ine_error", "La consulta no se validó contra el registro de capacidades.")
    expected = intent.resolved.table
    table = next((item for item in tables if str(item.get("Id")) == expected), None)
    if table is None:
        raise Unresolved("no_data", "El catálogo del INE no devolvió la tabla curada para este indicador.")
    if table.get("Periodicidad") is not None and table["Periodicidad"] != intent.resolved.frequency:
        raise Unresolved("ine_error", "La frecuencia de la tabla no coincide con el registro verificado.")
    return table


def aliases_for(group, territory, recipe):
    if recipe == "urban" and re.search(r"indicador", group):
        # UA 69301: la tabla ofrece 13 indicadores; solo la población
        # residente total tiene contrato verificado en esta fase.
        return ["Población residente (Personas)"]
    if recipe == "dwellings" and re.search(r"tipo de vivienda", group):
        return ["Total viviendas"]
    if "municipio" in group:
        return [territory]
    if "provincia" in group:
        if re.search(r"comunidades|autonom", group):
            # Dimensión mixta (CCAA y provincias): preferir el valor autonómico;
            # en una CCAA uniprovincial la provincia coincide en cifras, pero el
            # contrato regional exige el valor de la comunidad.
            aliases = [f"Comunidad de {territory}", f"{territory}, Comunidad de",
                       f"{territory}, Región de", f"{territory}, Principado de",
                       f"{territory}, Comunidad Foral de",
                       {"La Rioja": "Rioja, La", "Castilla-La Mancha": "Castilla - La Mancha"}.get(territory, territory),
                       territory, f"{territory}, Provincia de"]
        else:
            aliases = [territory, f"{territory}, Provincia de"]
        if territory == "España":
            aliases.append("Total Nacional")
        return aliases
    if re.search(r"comunidades|autonom|territori|geograf|nacional y|total nacional|ccaa", group):
        if territory == "España":
            return ["Total Nacional", "Nacional", "España", "Total"]
        suffixed = [f"Comunidad de {territory}", f"{territory}, Comunidad de",
                    f"{territory}, Región de", f"{territory}, Principado de",
                    f"{territory}, Comunidad Foral de",
                    {"La Rioja": "Rioja, La", "Castilla-La Mancha": "Castilla - La Mancha"}.get(territory, territory)]
        if "provincia" in group:
            # La dimensión mezcla comunidades y provincias (CRE): preferir
            # el valor autonómico al provincial homónimo (Madrid, Asturias…).
            return suffixed + [territory]
        return [territory, *suffixed]
    if re.search(r"medidas y percentiles", group):
        return ["Media", "Ganancia media anual", "Ganancia media anual por trabajador"]
    if re.search(r"tipo de dato", group) and recipe == "pib":
        return ["Datos ajustados de estacionalidad y calendario"]
    if re.search(r"agregados", group) and recipe == "pib":
        return ["Producto interior bruto a precios de mercado"]
    if re.search(r"niveles y tasas", group) and recipe == "pib":
        return ["Variación trimestral", "Variación anual", "Dato base"]
    if re.search(r"magnitud", group) and recipe == "pib":
        return ["Dato base"]
    if re.search(r"grupo|coicop|ecoicop", group) and recipe == "ipca":
        return ["Índice general", "General", "Total"]
    if re.search(r"tipo de dato|variacion|medida|indicador|tipo de indice|indices y tasas", group):
        return ["Variación anual", "Variación interanual", "Tasa anual"] if recipe in (
            "ipc", "housing", "rent", "rent_reference", "ipca") else [
            "Tasa de paro", "Ganancia media anual", "Ganancia media anual por trabajador", "Total"]
    if re.search(r"grupo|coicop|ecoicop", group) and recipe == "ipc":
        return ["Índice general", "General", "Total"]
    if "vivienda" in group:
        return ["General", "Total", "Total viviendas", "Índice general"]
    return ["Ambos sexos", "Total", "Todas las edades", "Todas las actividades", "Todas las ocupaciones"]


def resolve_filter(values, aliases):
    cleaned = [{**value, "Nombre": re.sub(r"^\d+\s*[.-]\s*", "", value.get("Nombre", ""))}
               for value in values]
    value = exact(cleaned, aliases)
    if value is None and len(cleaned) == 1:
        value = cleaned[0] if name(cleaned[0]) in {normalize(alias) for alias in aliases} else None
    if value is None:
        raise Unresolved("no_data", "La tabla no ofrece una categoría compatible con la selección.")
    variable = str(value.get("FK_Variable", ""))
    if not variable.isdecimal():
        raise Unresolved("ine_error", "El INE no identificó el filtro aplicado.")
    return f"{variable}:{identifier(value)}", value["Nombre"]


def _expected_periods(date_range, frequency):
    """Periodos que debe cubrir un rango libre según la frecuencia."""
    start, end = date_range
    start_year, start_month = int(start[:4]), int(start[5:7])
    end_year, end_month = int(end[:4]), int(end[5:7])
    expected = set()
    if frequency == "Mensual":
        year, month = start_year, start_month
        while (year, month) <= (end_year, end_month):
            expected.add(f"{year}-{month:02d}-01")
            month += 1
            if month == 13:
                year, month = year + 1, 1
    elif frequency == "Trimestral":
        for year in range(start_year, end_year + 1):
            for month in (1, 4, 7, 10):
                if (start_year, start_month) <= (year, month) <= (end_year, end_month):
                    expected.add(f"{year}-{month:02d}-01")
    else:
        for year in range(start_year, end_year + 1):
            expected.add(f"{year}-01-01")
    return expected


def observations(segments, intent, filters):
    rows = []
    for territory, segment in zip(intent.territories, segments, strict=True):
        series = segment["results"]
        if isinstance(series, dict):
            series = [series]
        if len(series) != 1:
            raise Unresolved("no_data", "La selección no identifica una única serie comparable por territorio.")
        item = series[0]
        if intent.resolved is None:
            raise Unresolved("ine_error", "La consulta no tiene un plan resuelto.")
        expected_units = {"Tasas": {"tasas", "porcentaje", "tanto por ciento"},
                          "Personas": {"personas"}, "Euros": {"euros"},
                          "Índice": {"índice", "indice"}, "Hipotecas": {"hipotecas"},
                          "Vivienda": {"vivienda", "viviendas"}, "Hogares": {"hogares"},
                          "Viajeros": {"viajeros"}, "Pernoctaciones": {"pernoctaciones"},
                          "Nacimientos": {"nacimientos"}, "Años": {"anos"},
                          "Crecimiento por mil habitantes": {"crecimiento por mil habitantes"}}
        unit = name(item.get("Unidad") or {})
        scale = (item.get("Escala") or {}).get("Factor")
        scale_factors = {"1E0": 1, None: 1, "1E3": 1000}
        if unit not in expected_units[intent.resolved.registry_unit] or scale not in scale_factors:
            raise Unresolved("ine_error", "La unidad o la escala del INE no coincide con el indicador.")
        if scale_factors[scale] != intent.resolved.scale_factor:
            raise Unresolved("ine_error", "La escala de la serie no coincide con el registro verificado.")
        label = name(item)
        # El INE abrevia a veces la categoría en el nombre de la serie
        # («Total Nacional» aparece como «Nacional»; «Madrid, Comunidad de»
        # como «Madrid (Comunidad de)»; «Viajero» como «Viajeros»), así que
        # se comprueba por palabras con tolerancia de prefijo, no por
        # subcadena exacta.
        label_words = re.findall(r"[a-z0-9]+", label)

        def matches(word):
            return any(w.startswith(word) or word.startswith(w) for w in label_words)

        if any(not all(matches(word) for word in re.findall(r"[a-z0-9]+", normalize(value)))
               for value in filters[territory]):
            raise Unresolved("ine_error", "La serie devuelta por el INE no coincide con las categorías elegidas.")
        for point in item.get("Data", []):
            value = point.get("Valor")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            try:
                raw_date = point["Fecha"]
                parsed = (datetime.fromisoformat(raw_date) if isinstance(raw_date, str) else
                          datetime.fromtimestamp(raw_date / 1000, UTC))
                date = parsed.date().isoformat()
            except (KeyError, TypeError, ValueError, OverflowError, OSError):
                year = str(point.get("Anyo", ""))
                if not re.fullmatch(r"\d{4}", year) or intent.recipe.key != "wages":
                    continue
                date = year
            month = 1 if len(date) == 4 else int(date[5:7])
            period_code = str((point.get("Periodo") or {}).get("Nombre", ""))
            frequency = intent.resolved.frequency
            valid_period = (
                frequency == "Mensual" and len(date) > 4
                and (not period_code or period_code == f"M{month:02}")
                or frequency == "Trimestral" and len(date) > 4 and month in (1, 4, 7, 10)
                and (not period_code or period_code == f"T{(month - 1) // 3 + 1}"
                     or period_code.startswith("1 de "))
                or frequency == "Anual" and month == 1
            )
            if not valid_period:
                raise Unresolved("ine_error", "El periodo devuelto no coincide con la frecuencia verificada.")
            if intent.date_range:
                start, end = intent.date_range
                point_date = date if len(date) > 4 else f"{date}-01-01"
                if not start <= point_date <= end:
                    continue
            elif intent.years and int(date[:4]) not in intent.years:
                continue
            status = point.get("TipoDato", {}).get("Nombre") or point.get("Estatus")
            # La serie puede venir en miles (EPA): se convierte a personas con
            # el factor declarado en el registro y verificado arriba.
            row = Observation(id=f"o{len(rows)+1}", territory=territory, period=date,
                              value=value * scale_factors[scale], unit=intent.resolved.output_unit,
                              status=status if isinstance(status, str) else None)
            rows.append(row.model_dump())
    for territory in intent.territories:
        periods = [r["period"] for r in rows if r["territory"] == territory]
        if not periods or len(set(periods)) != len(periods):
            raise Unresolved("no_data", "Faltan observaciones comparables para la selección solicitada.")
        if intent.date_range:
            frequency = intent.resolved.frequency if intent.resolved else "Anual"
            expected_periods = _expected_periods(intent.date_range, frequency)
            if intent.open_range:
                # «Desde <mes>» llega hasta el mes actual, que el INE aún
                # puede no haber publicado: se exige hasta el último dato.
                observed_max = max(periods)
                expected_periods = {p for p in expected_periods if p <= observed_max}
            if not expected_periods.issubset(set(periods)):
                raise Unresolved("no_data", "El INE no devolvió observaciones para todo el rango solicitado.")
            continue
        observed_years = {int(p[:4]) for p in periods}
        expected_years = set(intent.years)
        if intent.open_range:
            expected_years = {year for year in expected_years if year <= max(observed_years)}
        if not expected_years.issubset(observed_years):
            raise Unresolved("no_data", "El INE no devolvió observaciones para todos los años solicitados.")
    return sorted(rows, key=lambda row: (row["period"], row["territory"]))


async def fetch(client, intent, trace):
    async def call(step, params, summary):
        started = time.monotonic()
        entry = {"tool": TOOLS[step], "input": summary, "output": "Error o consulta interrumpida"}
        trace.append(entry)
        try:
            result = await client.call_tool(TOOLS[step], {"params": params})
            raw = "".join(part.text for part in result.content if part.type == "text")
            if getattr(result, "is_error", getattr(result, "isError", False)) or len(raw) > 2_000_000:
                raise Unresolved("ine_error", "El INE devolvió un error o una respuesta demasiado grande.")
            payload = json.loads(raw)
            checked([payload])
            entry["output"] = "Respuesta recibida"
            return payload
        finally:
            entry["duration_ms"] = round((time.monotonic() - started) * 1000)

    recipe = intent.recipe
    if intent.resolved is None:
        raise Unresolved("ine_error", "La consulta no se validó contra el registro de capacidades.")
    # La operación la fija la capacidad resuelta, no la receta: el padrón
    # municipal (DPOP) vive en otra operación que el resto de población (ECP).
    code = intent.resolved.operation
    if recipe.key in ("pib", "ipca"):
        # Solo estas dos recetas se verificaron en vivo con el patrón de
        # search_terms (las grabaciones de pib/ipca lo exigen: la llamada 0
        # lleva [texto de operación, código] y la 1 va sin `det`). El resto
        # usa el patrón código + `det: 2` (las grabaciones de ipc, epa,
        # housing, population y wages lo exigen).
        operation_text, table_search = recipe.search_terms(code)
        found = await call(0, {"queries": [operation_text, code]}, operation_text)
        op = next((o for o in found["operations"] if o.get("Codigo") == code), None)
        if op is None:
            raise Unresolved("no_data", "La operación estadística no está disponible.")
        op_id = identifier(op)
        found = await call(1, {"operations": [{"operation_id": op_id, "queries": [table_search]}],
                               "top_n": 500}, f"Operación {op_id}")
    else:
        found = await call(0, {"queries": [code]}, code)
        op = next((o for o in found["operations"] if o.get("Codigo") == code), None)
        if op is None:
            raise Unresolved("no_data", "La operación estadística no está disponible.")
        op_id = identifier(op)
        search = list(intent.resolved.search) if intent.resolved.search else [recipe.search]
        # `det: 2` es necesario: sin él el catálogo solo busca en el nombre de
        # la tabla y las del IPVA («Índices ... por tipo de edificación») no
        # aparecen, porque «vivienda en alquiler» solo está en sus metadatos.
        # Es el mismo `det` que usa el descubrimiento de evidencia.
        found = await call(1, {"operations": [{"operation_id": op_id, "queries": search}],
                               "top_n": 500, "det": 2}, f"Operación {op_id}")
    table = select_table(checked(found["results_by_operation"])[0]["tables"], intent)
    table_id = identifier(table)
    found = await call(2, {"requests": [{"table_id": table_id}]}, f"Tabla {table_id}")
    groups = checked(found["results_by_table"])[0]["selected_variables"]
    if not 1 <= len(groups) <= 20:
        raise Unresolved("no_data", "La tabla tiene una estructura que esta consulta no admite.")
    groups_by_id = {identifier(group): name(group) for group in groups}
    geo_pattern = r"comunidades|autonom|territori|geograf|nacional y|total nacional|ccaa|provincias?|municipios?"
    has_geo = any(re.search(geo_pattern, g) for g in groups_by_id.values())
    if not has_geo and intent.territories != ("España",):
        raise Unresolved("no_data", "La tabla no tiene una dimensión territorial compatible.")
    municipal = intent.resolved.plan.territorial_level == "municipality"
    value_requests = []
    for gid, group_name in groups_by_id.items():
        if municipal and re.search(geo_pattern, group_name):
            # La dimensión municipal tiene miles de valores: se busca por nombre.
            value_requests.extend(
                {"table_id": table_id, "group_id": gid, "top_n": 300, "queries": [territory]}
                for territory in intent.territories)
        else:
            value_requests.append({"table_id": table_id, "group_id": gid, "top_n": 300})
    if len(value_requests) > 20:
        raise Unresolved("unsupported", "La tabla tiene demasiadas dimensiones territoriales para esta consulta.")
    found = await call(3, {"det": 0, "requests": value_requests}, f"{len(groups)} dimensiones")
    responses = checked(found["results"])
    if {str(g["group_id"]) for g in responses} != set(groups_by_id):
        raise Unresolved("ine_error", "El INE no devolvió todas las dimensiones.")
    values_by_group = {}
    for request, response in zip(value_requests, responses, strict=True):
        queries = tuple(request.get("queries") or ())
        if queries:
            values_by_group.setdefault(request["group_id"], {})[queries[0]] = response["selected_values"]
        else:
            values_by_group[request["group_id"]] = response["selected_values"]
    configured = {normalize(item.dimension): item.value for item in intent.resolved.filters}
    filters = {}
    requests = []
    for territory in intent.territories:
        selected = []
        for gid, group_name in groups_by_id.items():
            group_values = values_by_group[gid]
            if isinstance(group_values, dict):
                group_values = group_values[territory]
            if re.search(geo_pattern, group_name):
                aliases = aliases_for(group_name, territory, recipe.key)
            else:
                expected = configured.get(group_name)
                if expected is None:
                    raise Unresolved("ine_error", "El registro no define todas las dimensiones de la tabla.")
                aliases = [expected]
            selected.append(resolve_filter(group_values, aliases))
        filters[territory] = [label for _, label in selected]
        period = {"nult": intent.count}
        if intent.date_range:
            start, end = intent.date_range
            period = {"date": f"{start.replace('-', '')}:{end.replace('-', '')}"}
        elif intent.years:
            ranges = ",".join(f"{year}0101:{year}1231" for year in intent.years)
            period = {"date": ranges if len(ranges) <= 50 else
                      f"{intent.years[0]}0101:{intent.years[-1]}1231"}
        requests.append({"table_id": table_id, "tv": [pair for pair, _ in selected], **period})
    found = await call(4, {"requests": requests, "det": 2, "tip": "AM"},
                       f"Tabla {table_id} · {len(requests)} selecciones")
    segments = checked(found["results"])
    for request, segment in zip(requests, segments, strict=True):
        source = segment["source"]
        url = urlparse(source["table"]["url"])
        if (segment["applied_filters"] != request["tv"]
                or source["applied_filters"] != request["tv"]
                or source["period"] != segment["applied_period"]
                or str(source["table"]["id"]) != table_id
                or str(source["operation"]["id"]) != op_id
                or url.scheme != "https" or url.netloc != "www.ine.es"
                or url.path != "/jaxiT3/Tabla.htm" or url.query != f"t={table_id}"):
            raise Unresolved("ine_error", "La procedencia no coincide con los filtros solicitados.")
    rows = observations(segments, intent, filters)
    source = segments[0]["source"]
    trace[-1]["output"] = f"{len(rows)} observaciones utilizables"
    latest_period = max(row["period"] for row in rows)
    statuses = sorted({row["status"] for row in rows
                       if row["period"] == latest_period and row["status"]})
    return rows, {
        "operation": source["operation"]["name"], "operation_id": op_id,
        "table": source["table"]["name"], "table_id": table_id, "url": source["table"]["url"],
        "filters": filters, "filter_ids": {territory: request["tv"] for territory, request in
                                            zip(intent.territories, requests, strict=True)},
        "capability_ids": list(intent.resolved.capability_ids),
        "frequency": intent.resolved.frequency,
        "period": f'{rows[0]["period"]} a {rows[-1]["period"]}',
        # Estado de la última observación (Definitivo, Provisional, Avance)
        # y última modificación de la tabla según el INE: vienen con
        # tip="AM". La API no publica el año base de la serie, así que no
        # se muestra ninguno inventado.
        "status": ", ".join(statuses) if statuses else None,
        "table_updated": table.get("Ultima_Modificacion"),
        "retrieved_at": datetime.now(UTC).isoformat(), "cached": False,
    }


async def query(intent, trace):
    try:
        failure = None
        async with asyncio.timeout(TIMEOUT), session() as client:
            try:
                return await fetch(client, intent, trace)
            except Unresolved as exc:
                failure = exc
        raise failure
    except Unresolved:
        raise
    except Exception:
        raise Unresolved("ine_error", "No se pudo completar la consulta al INE. Inténtalo más tarde.") from None
