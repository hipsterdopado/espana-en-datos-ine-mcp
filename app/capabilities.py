from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .models import Breakdown, Domain, Frequency, QueryPlan, ResolvedQuery


class Capability(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    domain: Domain
    operation: Literal["IPC", "EPA", "ECP", "IPV", "EAES", "DPOP", "IPVA", "IRAV", "HPT", "ETDP",
                      "CNTR2010", "CRE", "IPCA",
                      "EOH", "FR", "MNPN", "MNPD", "TM", "IDB", "PROP", "PROH",
                      "CENSOP", "CENSOPV", "UA"]
    table: str = Field(pattern=r"^\d+$")
    level: Literal["national", "regional", "province", "municipality", "city"]
    frequency: Frequency
    unit: Literal["Tasas", "Personas", "Euros", "Índice", "Hipotecas", "Vivienda",
                  "Viajeros", "Pernoctaciones", "Nacimientos", "Años",
                  "Crecimiento por mil habitantes", "Hogares"]
    # Factor de escala de la serie del INE (1, o 1000 cuando la tabla publica miles).
    scale_factor: int = Field(default=1, ge=1)
    synonyms: tuple[str, ...]
    filters: dict[str, str]
    territories: tuple[str, ...] | None = None
    # Términos de búsqueda de tablas propios de la capacidad; si no se
    # indican, se usa el `search` de la receta. Necesario cuando la tabla
    # vive en otra operación que la receta (padrón municipal, DPOP).
    search: tuple[str, ...] | None = None
    decision: Literal["baseline", "candidate", "deferred"]
    compatibility: str


class WindowSpec(BaseModel):
    """Ventana máxima y cambios de base de un dominio (Fase 4).

    «max_years» es el lapso máximo admitido entre el primer y el último año
    de una consulta (series largas y rangos libres). «base_changes» lista
    los años en los que la metodología o la base del indicador cambió; si
    una ventana los cruza, la respuesta lo advierte.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_years: int = Field(ge=1)
    base_changes: tuple[int, ...] = ()


class CapabilityRegistry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    method: str
    server_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    evidence: str
    capabilities: tuple[Capability, ...]
    windows: dict[Domain, WindowSpec] = {}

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
        # La tabla municipal del padrón (DPOP 29005) no tiene dimensión de edad.
        "population": {"Sexo": "Total"} if plan.territorial_level == "municipality" else {
            "Edad simple": "Todas las edades", "Sexo": "Total"},
        "housing": {"General, vivienda nueva y de segunda mano": "General", "Índices y tasas": "Variación anual"},
        "wages": {"Sexo": "Ambos sexos", "Medidas y percentiles": "Media"},
        # La tabla municipal del IPVA (59060) no tiene tipo de edificación.
        "rent": {"Tipo de dato": "Variación anual"} if plan.territorial_level == "municipality" else {
            "Tipo de edificación": "Total", "Tipo de dato": "Variación anual"},
        "rent_reference": {"Tipo de dato": "Variación anual"},
        "mortgages": {"Naturaleza de la finca": "Viviendas",
                      "Número e importe": "Número de hipotecas"},
        "sales": {"Régimen y estado": "General"},
        # El PIB no tiene filtros por defecto: cada capacidad la fijan sus
        # desgloses (crecimiento trimestral/interanual o PIB per cápita).
        "pib": {},
        "ipca": {"Grupos ECOICOP ver.2": "Índice general", "Tipo de dato": "Variación anual"},
        "tourism": {"Viajeros y pernoctaciones": "Viajero", "Residencia": "Total"},
        "arrivals": {"Tipo de dato": "Dato base"},
        "employed": {"Sexo": "Ambos sexos", "Edad": "Total"},
        "active": {"Sexo": "Ambos sexos", "Edad": "Total"},
        "births": {"Sexo": "Total"},
        "deaths": {"Nacionalidad": "Total"},
        "life_expectancy": {"Sexo": "Total", "Edad": "0 años", "Funciones": "Esperanza de vida"},
        "vegetative": {},
        "projection": {"Sexo": "Total", "Edad": "Todas las edades"},
        "households": {"Tamaño del hogar": "Total"},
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
    from .recipes import CITIES, MUNICIPALITIES, REGIONS, Unresolved

    # El nivel territorial debe corresponder a la clase de territorio: un
    # municipio no vale como comunidad ni viceversa. Sin esta guarda, una
    # capacidad regional sin lista de territorios aceptaría cualquier nombre.
    # España va siempre a nivel nacional aunque el plan sea regional.
    kinds = {"national": {"España"}, "regional": set(REGIONS.values()) - {"España"},
             "province": None, "municipality": set(MUNICIPALITIES.values()),
             "city": set(CITIES.values())}
    for territory in plan.territories:
        level = "national" if territory == "España" else plan.territorial_level
        allowed = kinds[level]
        if allowed is not None and territory not in allowed:
            raise Unresolved(
                "unsupported",
                "El territorio no corresponde al nivel territorial indicado.",
                plan=plan,
            )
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
                plan=plan,
            )
        capabilities.append(matches[0])
    tables = {item.table for item in capabilities}
    frequencies = {item.frequency for item in capabilities}
    units = {item.unit for item in capabilities}
    operations = {item.operation for item in capabilities}
    scales = {item.scale_factor for item in capabilities}
    if not all(len(values) == 1 for values in (tables, frequencies, units, operations, scales)):
        raise Unresolved("unsupported", "Las selecciones no comparten una tabla y frecuencia compatibles.")
    frequency = frequencies.pop()
    if plan.period.frequency is not None and plan.period.frequency != frequency:
        raise Unresolved(
            "unsupported",
            f"La capacidad verificada tiene frecuencia {frequency.lower()}, no {plan.period.frequency.lower()}.",
        )
    unit = units.pop()
    # La unidad registrada «Índice» cubre solo la variación anual del IPVA:
    # el INE declara esa unidad también para la tasa, y los valores son %.
    # El nivel del índice aún no tiene capacidad (requeriría otra unidad).
    output_units = {"Tasas": "%", "Personas": "personas", "Euros": "€", "Índice": "%",
                    "Hipotecas": "hipotecas", "Vivienda": "viviendas", "Viajeros": "viajeros",
                    "Pernoctaciones": "pernoctaciones", "Nacimientos": "nacimientos", "Años": "años",
                    "Crecimiento por mil habitantes": "por mil habitantes", "Hogares": "hogares"}
    searches = {item.search for item in capabilities if item.search is not None}
    if len(searches) > 1:
        raise Unresolved("unsupported", "Las selecciones no comparten los términos de búsqueda de la tabla.")
    return ResolvedQuery(
        plan=plan,
        capability_ids=tuple(dict.fromkeys(item.id for item in capabilities)),
        operation=operations.pop(),
        table=tables.pop(),
        frequency=frequency,
        registry_unit=unit,
        output_unit=output_units[unit],
        scale_factor=scales.pop(),
        filters=tuple(Breakdown(dimension=key, value=value) for key, value in required.items()),
        compatibility=tuple(dict.fromkeys(item.compatibility for item in capabilities)),
        search=searches.pop() if searches else None,
    )
