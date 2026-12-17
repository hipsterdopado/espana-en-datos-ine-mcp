from enum import StrEnum
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Domain = Literal["ipc", "epa", "population", "housing", "wages", "rent",
                 "rent_reference", "mortgages", "sales", "pib", "ipca", "tourism", "arrivals",
                 "employed", "active", "births", "deaths", "life_expectancy", "vegetative", "projection", "households",
                 "census", "dwellings", "urban"]
TerritorialLevel = Literal["national", "regional", "province", "municipality", "city"]
Frequency = Literal["Mensual", "Trimestral", "Anual"]
AnalysisKind = Literal[
    "latest", "series", "absolute_change", "percentage_change", "percentage_points",
    "mean", "maximum", "minimum", "ranking", "base_100",
]


class FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class Breakdown(FrozenModel):
    dimension: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=120)


class PeriodSelection(FrozenModel):
    years: tuple[int, ...] = ()
    count: int = Field(default=1, ge=1, le=100)
    open_range: bool = False
    frequency: Frequency | None = None
    # Rango libre de fechas (ISO YYYY-MM-DD) para series largas y rangos
    # mensuales: «entre marzo y junio de 2024», «desde marzo de 2020».
    # Cuando está presente, «years» queda vacío y el rango manda.
    date_range: tuple[str, str] | None = None

    @model_validator(mode="after")
    def ordered_unique_years(self):
        if self.years != tuple(sorted(set(self.years))):
            raise ValueError("Los años deben ser únicos y estar ordenados.")
        if self.open_range and not self.years and not self.date_range:
            raise ValueError("Un intervalo abierto necesita un año inicial.")
        if self.date_range is not None:
            start, end = self.date_range
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", start) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", end):
                raise ValueError("El rango de fechas debe usar el formato AAAA-MM-DD.")
            if start > end:
                raise ValueError("La fecha inicial del rango no puede ser posterior a la final.")
            if self.years:
                raise ValueError("El rango de fechas sustituye a la lista de años.")
        return self


class QueryPlan(FrozenModel):
    indicator: Domain
    territories: tuple[str, ...] = ("España",)
    territorial_level: TerritorialLevel = "national"
    breakdowns: tuple[Breakdown, ...] = ()
    period: PeriodSelection = PeriodSelection()
    comparison: bool = False
    ranking: bool = False
    analyses: tuple[AnalysisKind, ...] = ("latest", "series")

    @model_validator(mode="after")
    def coherent_scope(self):
        if not self.territories or len(self.territories) > 17:
            raise ValueError("El plan necesita entre uno y diecisiete territorios.")
        if len(set(self.territories)) != len(self.territories):
            raise ValueError("Los territorios no se pueden repetir.")
        if self.territorial_level == "national" and self.territories != ("España",):
            raise ValueError("El nivel nacional solo admite España.")
        if self.territorial_level == "province" and "España" in self.territories:
            raise ValueError("España no es una provincia.")
        if self.territorial_level == "city" and "España" in self.territories:
            raise ValueError("España no es una ciudad: el nivel urbano solo admite ciudades verificadas.")
        if self.ranking and len(self.territories) < 2:
            raise ValueError("Un ranking necesita al menos dos territorios.")
        if len(set(self.analyses)) != len(self.analyses):
            raise ValueError("Los análisis no se pueden repetir.")
        return self


class ResolvedQuery(FrozenModel):
    plan: QueryPlan
    capability_ids: tuple[str, ...]
    operation: str
    table: str = Field(pattern=r"^\d+$")
    frequency: Frequency
    registry_unit: Literal["Tasas", "Personas", "Euros", "Índice", "Hipotecas", "Vivienda",
                           "Viajeros", "Pernoctaciones", "Nacimientos", "Años",
                           "Crecimiento por mil habitantes", "Hogares"]
    output_unit: Literal["%", "personas", "€", "hipotecas", "viviendas", "viajeros",
                         "pernoctaciones", "nacimientos", "años", "por mil habitantes", "hogares"]
    scale_factor: int = 1
    filters: tuple[Breakdown, ...]
    compatibility: tuple[str, ...] = ()
    # Términos de búsqueda de tablas propios de la capacidad (p. ej. el
    # padrón municipal, DPOP); si es None, se usa el `search` de la receta.
    search: tuple[str, ...] | None = None

    @property
    def cache_key(self) -> str:
        return self.model_dump_json()


class AnalysisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    answer: str
    interpretation: str = ""
    answer_inputs: list[str] = Field(default_factory=list)
    series: list[dict[str, Any]] = Field(default_factory=list)
    table: list[dict[str, Any]] = Field(default_factory=list)
    chart: dict[str, Any] | None = None
    source: dict[str, Any] | None = None
    calculations: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    trace: list[dict[str, Any]] = Field(default_factory=list)
    plan: dict[str, Any] | None = None


class Verdict(StrEnum):
    CORRECT = "correcta"
    INCORRECT = "incorrecta"
    IMPRECISE = "imprecisa"
    NOT_VERIFIABLE = "no_verificable"


class ClaimVerdict(FrozenModel):
    claim: str = Field(min_length=1, max_length=800)
    verdict: Verdict
    explanation: str = Field(min_length=1, max_length=1200)
    observation_ids: tuple[str, ...] = ()
    calculation_ids: tuple[str, ...] = ()
