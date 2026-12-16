import gzip
import json

import pytest

from app.ine import TOOLS
from app.main import ROOT
from app.capabilities import REGISTRY

with gzip.open(ROOT / REGISTRY.evidence, "rt", encoding="utf-8") as file:
    EVIDENCE = json.load(file)


def has_evidence(cap) -> bool:
    """True si algún caso de evidencia corresponde a la capacidad.

    «Corresponder» es el mismo criterio que usa el test parametrizado
    de abajo: misma tabla y los filtros de la capacidad contenidos en
    los filtros del caso. Un caso de la misma tabla con otros filtros
    (p. ej. un desglose distinto) no cubre la capacidad.
    """
    return any(
        item["table_id"] == cap.table
        and cap.filters.items() <= item.get("filters", {}).items()
        for item in EVIDENCE
    )


CAPABILITIES = [cap.model_dump() for cap in REGISTRY.capabilities if has_evidence(cap)]


def test_every_capability_has_evidence():
    """Toda capacidad del registro tiene su caso de evidencia.

    Sin este test, el parametrizado de abajo filtra en silencio las
    capacidades sin evidencia y la suite pasa en verde aunque falte
    el .gz nuevo (eso pasó en la CI de la Fase 5: 466 tests en vez
    de 477). Si falta evidencia, hay que regenerarla con
    evals/discover.py contra el MCP oficial; nunca inventarla.
    """
    missing = [cap.id for cap in REGISTRY.capabilities if not has_evidence(cap)]
    assert not missing, (
        "Capacidades del registro sin caso de evidencia en "
        f"{REGISTRY.evidence}: {', '.join(missing)}. "
        "Regenera la evidencia con evals/discover.py; no inventes casos."
    )


@pytest.mark.parametrize("cap", CAPABILITIES, ids=lambda cap: cap["id"])
def test_capability_is_backed_by_official_mcp(cap):
    evidence = next(e for e in EVIDENCE if e["table_id"] == cap["table"] and
                    cap["filters"].items() <= e.get("filters", {}).items())
    assert evidence["domain"] == cap["domain"]
    assert evidence["table"]["Periodicidad"] == cap["frequency"]
    assert [call["tool"] for call in evidence["calls"]] == TOOLS
    operations, tables, groups, values, data = [json.loads(call["text"]) for call in evidence["calls"]]
    result = data["results"][0]
    operation_id = str(next(op["Id"] for op in operations["operations"] if op["Codigo"] == cap["operation"]))
    assert result["source"]["operation"]["id"] == operation_id
    matched_tables = tables["results_by_operation"][0]["tables"]
    assert any(str(item["Id"]) == cap["table"] for item in matched_tables)
    assert result["source"]["table"]["url"] == f"https://www.ine.es/jaxiT3/Tabla.htm?t={cap['table']}"
    group_names = {str(group["Id"]): group["Nombre"] for group in
                   groups["results_by_table"][0]["selected_variables"]}
    expected_filters = {
        f"{v['FK_Variable']}:{v['Id']}"
        for group in values["results"] for v in group["selected_values"]
        if v["Nombre"] == evidence["filters"][group_names[str(group["group_id"])]]
    }
    assert expected_filters == set(result["applied_filters"])
    assert result["applied_filters"] == evidence["calls"][-1]["args"]["params"]["requests"][0]["tv"]
    series, = result["results"]
    assert series["Unidad"]["Nombre"] == cap["unit"]
    assert series["Data"]
    for row in series["Data"]:
        code = row["Periodo"]["Nombre"]
        month = int(row["Fecha"][5:7])
        if cap["frequency"] == "Mensual":
            assert code == f"M{month:02}"
        elif cap["frequency"] == "Trimestral":
            assert month in (1, 4, 7, 10)
            assert code == f"T{(month - 1) // 3 + 1}" or code.startswith("1 de ")
        else:
            assert cap["frequency"] == "Anual" and month == 1
        assert row["TipoDato"]["Nombre"]
