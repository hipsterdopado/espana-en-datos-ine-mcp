"""Modo explorador del catálogo del INE (Fase 5, mecánica I).

A diferencia de las capacidades curadas, el explorador lista operaciones,
tablas, variables, valores y observaciones del MCP oficial en vivo, sin
pasar por el registro verificado. Todo lo que devuelve va marcado como
``verified: false``: sirve para descubrir qué existe, no para afirmar
cifras. Ningún dato explorado se usa en respuestas, cálculos ni en el
verificador sin pasar antes por el camino habitual (caso de
descubrimiento, evidencia grabada, entrada en el registro y tests).

El MCP exige el orden estricto de pasos 1→5 dentro de una misma sesión:
cada función abre una sesión y ejecuta la cadena completa hasta el paso
que necesita. Los límites son conservadores (máximo 500 tablas, 300
valores por variable, 6 periodos y 5 peticiones de datos por llamada).
"""

import json
import re

from . import ine
from .ine import TOOLS, checked
from .recipes import Unresolved

MAX_TABLES = 500
MAX_VALUES = 300
MAX_PERIODS = 6
MAX_DATA_REQUESTS = 5
MAX_QUERY_TERMS = 5
MAX_QUERY_LENGTH = 120

_DIGITS = re.compile(r"^\d+$")
_TV = re.compile(r"^\d+:\d+$")


def _digits(value, what):
    if not isinstance(value, str) or not _DIGITS.fullmatch(value):
        raise Unresolved("unsupported", f"El identificador de {what} debe ser numérico.")
    return value


def _queries(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not value or len(value) > MAX_QUERY_TERMS:
        raise Unresolved("unsupported", "La búsqueda admite entre uno y cinco términos.")
    terms = []
    for term in value:
        if not isinstance(term, str) or not term.strip() or len(term) > MAX_QUERY_LENGTH:
            raise Unresolved("unsupported", "Cada término de búsqueda debe ser texto de hasta 120 caracteres.")
        terms.append(term.strip())
    return terms


async def _call(client, index, params):
    result = await client.call_tool(TOOLS[index], {"params": params})
    raw = "".join(part.text for part in result.content if part.type == "text")
    if getattr(result, "is_error", getattr(result, "isError", False)) or len(raw) > 2_000_000:
        raise Unresolved("ine_error", "El INE devolvió un error o una respuesta demasiado grande.")
    return checked([json.loads(raw)])[0]


def _operation_summary(item):
    return {"id": str(item.get("Id")), "code": item.get("Codigo"),
            "name": item.get("Nombre")}


def _table_summary(item):
    return {"id": str(item.get("Id")), "name": item.get("Nombre"),
            "code": item.get("Codigo"), "frequency": item.get("Periodicidad")}


async def list_operations(queries=None):
    """Paso 1: operaciones estadísticas, con o sin términos de búsqueda."""
    terms = _queries(queries)
    async with ine.session() as client:
        payload = await _call(client, 0, {"queries": terms} if terms else {})
    return [_operation_summary(item) for item in payload.get("operations", [])]


async def list_tables(operation_id, queries=None, top_n=100):
    """Pasos 1→2: tablas de una operación."""
    operation_id = _digits(operation_id, "operación")
    terms = _queries(queries)
    top_n = min(max(int(top_n), 1), MAX_TABLES)
    async with ine.session() as client:
        # El paso 1 mantiene la sesión en orden; el paso 2 es el que lista.
        await _call(client, 0, {})
        payload = await _call(client, 1, {"operations": [
            {"operation_id": operation_id, **({"queries": terms} if terms else {})}],
            "top_n": top_n, "det": 2})
    results = payload.get("results_by_operation") or []
    if not results:
        return []
    return [_table_summary(item) for item in results[0].get("tables", [])]


async def list_groups(operation_id, table_id):
    """Pasos 1→3: variables (dimensiones) de una tabla."""
    operation_id = _digits(operation_id, "operación")
    table_id = _digits(table_id, "tabla")
    async with ine.session() as client:
        await _call(client, 1, {"operations": [{"operation_id": operation_id}], "top_n": 1})
        payload = await _call(client, 2, {"requests": [{"table_id": table_id}]})
    results = payload.get("results_by_table") or []
    if not results or "selected_variables" not in results[0]:
        raise Unresolved("no_data", "El INE no devolvió las variables de esa tabla.")
    return [{"id": str(item.get("Id")), "name": item.get("Nombre")}
            for item in results[0]["selected_variables"]]


async def list_values(operation_id, table_id, group_id, queries=None, top_n=100):
    """Pasos 1→4: valores de una variable de una tabla."""
    operation_id = _digits(operation_id, "operación")
    table_id = _digits(table_id, "tabla")
    group_id = _digits(group_id, "variable")
    terms = _queries(queries)
    top_n = min(max(int(top_n), 1), MAX_VALUES)
    async with ine.session() as client:
        await _call(client, 1, {"operations": [{"operation_id": operation_id}], "top_n": 1})
        payload = await _call(client, 2, {"requests": [{"table_id": table_id}]})
        groups = (payload.get("results_by_table") or [{}])[0].get("selected_variables")
        if not groups or group_id not in {str(g.get("Id")) for g in groups}:
            raise Unresolved("no_data", "Esa variable no pertenece a la tabla indicada.")
        request = {"table_id": table_id, "group_id": group_id, "top_n": top_n}
        if terms:
            request["queries"] = terms
        payload = await _call(client, 3, {"det": 0, "requests": [request]})
    results = payload.get("results") or []
    if not results:
        return []
    return [{"id": str(item.get("Id")), "name": item.get("Nombre"),
             "variable": str(item.get("FK_Variable"))}
            for item in results[0].get("selected_values", [])]


async def preview_data(operation_id, table_id, tv, nult=1):
    """Pasos 1→5: observaciones sin validar, solo para explorar.

    ``tv`` es la lista de filtros ``FK_Variable:Id`` tal como los devuelve
    el paso 4. No se comprueba unidad, frecuencia ni procedencia: el
    resultado va marcado como no verificado y no alimenta ningún cálculo.
    """
    operation_id = _digits(operation_id, "operación")
    table_id = _digits(table_id, "tabla")
    if not isinstance(tv, list) or not tv or len(tv) > MAX_DATA_REQUESTS:
        raise Unresolved("unsupported", "La vista previa admite entre una y cinco selecciones.")
    requests = []
    for selection in tv:
        if not isinstance(selection, list) or not selection or not all(
                isinstance(pair, str) and _TV.fullmatch(pair) for pair in selection):
            raise Unresolved("unsupported", "Cada selección es una lista de filtros «variable:valor».")
        requests.append({"table_id": table_id, "tv": selection, "nult": min(max(int(nult), 1), MAX_PERIODS)})
    async with ine.session() as client:
        await _call(client, 1, {"operations": [{"operation_id": operation_id}], "top_n": 1})
        payload = await _call(client, 2, {"requests": [{"table_id": table_id}]})
        groups = (payload.get("results_by_table") or [{}])[0].get("selected_variables")
        if not groups:
            raise Unresolved("no_data", "El INE no devolvió las variables de esa tabla.")
        # El paso 5 exige el paso 4 en la misma sesión: se resuelven los
        # valores de todas las variables (sin filtrar) antes de pedir datos.
        await _call(client, 3, {"det": 0, "requests": [
            {"table_id": table_id, "group_id": str(group.get("Id")), "top_n": MAX_VALUES}
            for group in groups]})
        payload = await _call(client, 4, {"requests": requests, "det": 2, "tip": "A"})
    series = []
    for segment in payload.get("results") or []:
        if "error" in segment:
            raise Unresolved("no_data", "El INE no devolvió datos para esa selección.")
        url = ((segment.get("source") or {}).get("table") or {}).get("url")
        for item in segment.get("results", []):
            entry = {
                "name": item.get("Nombre"),
                "unit": (item.get("Unidad") or {}).get("Nombre"),
                "points": [{"period": point.get("Fecha"), "value": point.get("Valor"),
                            "status": (point.get("TipoDato") or {}).get("Nombre")}
                           for point in item.get("Data", [])],
            }
            if url:
                entry["source_url"] = url
            series.append(entry)
    return series
