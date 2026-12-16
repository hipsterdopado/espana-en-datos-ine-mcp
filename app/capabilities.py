from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .models import Breakdown, Domain, Frequency, QueryPlan, ResolvedQuery


class Capability(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    domain: Domain
    operation: Literal["IPC", "EPA", "ECP", "IPV", "EAES", "CENSOP", "CENSOPV", "UA"]
    table: str = Field(pattern=r"^\d+$")
    level: Literal["national", "regional", "province", "municipality", "city"]
    frequency: Frequency
    unit: Literal["Tasas", "Personas", "Euros", "Vivienda"]
    synonyms: tuple[str, ...]
    filters: dict[str, str]
    territories: tuple[str, ...] | None = None
    decision: Literal["baseline", "candidate", "deferred"]
    compatibility: str


class CapabilityRegistry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    method: str
    server_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    evidence: str
    capabilities: tuple[Capability, ...]

    @model_validator(mode="after")
    def unique_ids(self):
        if len({item.id for item in self.capabilities}) != len(self.capabilities):
            raise ValueError("El registro contiene identificadores duplicados.")
        return self


REGISTRY_PATH = Path(__file__).with_name("capabilities.json")
REGISTRY = CapabilityRegistry.model_validate_json(REGISTRY_PATH.read_text(encoding="utf-8"))


def _required_filters(plan: QueryPlan) -> dict[str, str]:
    requested = {item.dimension: item.value for item in plan.breakdowns}
    defaults = {
        "ipc": {"Grupos ECOICOP ver.2": "Índice general", "Tipo de dato": "Variación anual"},
        "epa": {"Sexo": "Ambos sexos", "Edad": "Total"},
        "population": {"Edad simple": "Todas las edades", "Sexo": "Total"},
        "housing": {"General, vivienda nueva y de segunda mano": "General", "Índices y tasas": "Variación anual"},
        "wages": {"Sexo": "Ambos sexos", "Medidas y percentiles": "Media"},
        # Censo de población (CENSOP 67988): solo el total por sexo; el
        # desglose por sexo no tiene contrato en esta fase.
        "census": {"Sexo": "Total"},
        # Censo de viviendas (CENSOPV 3457): el total por defecto; el tipo
        # de vivienda llega como desglose verificado del plan.
        "dwellings": {"Tipo de vivienda": "Total viviendas"},
        # Indicadores urbanos (UA 69301): solo la población residente
        # total; el resto de indicadores de la tabla no tiene contrato.
        "urban": {"Indicadores": "Población residente (Personas)", "Sexo": "Total"},
    }
    return {**defaults[plan.indicator], **requested}


def resolve_plan(plan: QueryPlan) -> ResolvedQuery:
    from .recipes import Unresolved

    required = _required_filters(plan)
    capabilities = []
    for territory in plan.territories:
        level = "national" if territory == "España" else plan.territorial_level
        matches = [item for item in REGISTRY.capabilities
                   if item.domain == plan.indicator and item.level == level
                   and item.decision != "deferred" and item.filters == required
                   and (item.territories is None or territory in item.territories)]
        if len(matches) != 1:
            raise Unresolved(
                "unsupported",
                "La combinación de indicador, territorio, nivel y desglose no está verificada.",
            )
        capabilities.append(matches[0])
    tables = {item.table for item in capabilities}
    frequencies = {item.frequency for item in capabilities}
    units = {item.unit for item in capabilities}
    operations = {item.operation for item in capabilities}
    if not all(len(values) == 1 for values in (tables, frequencies, units, operations)):
        raise Unresolved("unsupported", "Las selecciones no comparten una tabla y frecuencia compatibles.")
    frequency = frequencies.pop()
    if plan.period.frequency is not None and plan.period.frequency != frequency:
        raise Unresolved(
            "unsupported",
            f"La capacidad verificada tiene frecuencia {frequency.lower()}, no {plan.period.frequency.lower()}.",
        )
    unit = units.pop()
    output_units = {"Tasas": "%", "Personas": "personas", "Euros": "€", "Vivienda": "viviendas"}
    return ResolvedQuery(
        plan=plan,
        capability_ids=tuple(dict.fromkeys(item.id for item in capabilities)),
        operation=operations.pop(),
        table=tables.pop(),
        frequency=frequency,
        registry_unit=unit,
        output_unit=output_units[unit],
        filters=tuple(Breakdown(dimension=key, value=value) for key, value in required.items()),
        compatibility=tuple(dict.fromkeys(item.compatibility for item in capabilities)),
    )
