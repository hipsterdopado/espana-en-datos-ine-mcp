import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if unicodedata.category(c) != "Mn")


@dataclass(frozen=True)
class Recipe:
    key: str
    label: str
    indicator: str
    code: str
    operation: str
    words: str
    search: str
    example: str
    unit: str


RECIPES = (
    Recipe("ipc", "IPC e inflación", "Variación anual del IPC", "IPC",
           "Índice de Precios de Consumo", r"ipc|inflaci[oó]n", "general grupos",
           "¿Cómo ha evolucionado la inflación en España?", "%"),
    Recipe("epa", "Empleo y paro", "Tasa de paro", "EPA", "Encuesta de Población Activa",
           r"epa|paro|desempleo|empleo", "tasas paro",
           "¿Cuál fue la tasa de paro en España en 2024?", "%"),
    Recipe("population", "Población", "Población residente", "ECP", "Estadística Continua de Población",
           r"poblaci[oó]n|habitantes|residentes", "población residente",
           "Compara la población de Madrid y Cataluña en 2024", "personas"),
    Recipe("housing", "Vivienda", "Variación anual del IPV", "IPV", "Índice de Precios de la Vivienda",
           r"ipv|vivienda|viviendas", "vivienda nueva",
           "¿Cómo ha evolucionado el precio de la vivienda en España?", "%"),
    Recipe("wages", "Salarios", "Ganancia media anual", "EAES", "Encuesta Anual de Estructura Salarial",
           r"salario|salarios|sueldo|sueldos|salarial", "medias y percentiles",
           "¿Cuál fue el salario medio anual en España en 2023?", "€"),
)
REGIONS = {
    "andalucia": "Andalucía", "aragon": "Aragón", "asturias": "Asturias",
    "baleares": "Balears, Illes", "canarias": "Canarias", "cantabria": "Cantabria",
    "castilla y leon": "Castilla y León", "castilla-la mancha": "Castilla-La Mancha",
    "cataluna": "Cataluña", "comunitat valenciana": "Comunitat Valenciana",
    "comunidad valenciana": "Comunitat Valenciana", "extremadura": "Extremadura",
    "castilla la mancha": "Castilla-La Mancha",
    "galicia": "Galicia", "madrid": "Madrid", "murcia": "Murcia", "navarra": "Navarra",
    "pais vasco": "País Vasco", "rioja": "La Rioja", "ceuta": "Ceuta", "melilla": "Melilla",
    "espana": "España",
}


class Unresolved(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Intent:
    recipe: Recipe
    territories: tuple[str, ...]
    years: tuple[int, ...]
    count: int
    open_range: bool = False

    @property
    def interpretation(self):
        period = " y ".join(map(str, self.years)) if self.years else "últimos periodos disponibles"
        if self.open_range:
            period = f"desde {self.years[0]} hasta {self.years[-1]}"
        area = ", ".join(self.territories)
        return f"{self.recipe.indicator} · {area} (ámbito estatal o autonómico) · {period}"


def route(question, hint=None):
    q = normalize(question)
    if re.search(r"\b(inventa|finge|falsea|fabrica|simula|alucina)\b", q):
        raise Unresolved("unsupported", "Solo se muestran observaciones recuperadas del INE.")
    matches = [r for r in RECIPES if re.search(rf"\b(?:{normalize(r.words)})\b", q)]
    if not matches and hint:
        matches = [r for r in RECIPES if r.key == hint]
    if len(matches) != 1:
        raise Unresolved("ambiguous", "Indica un indicador: inflación, tasa de paro, población, precio de vivienda o salario medio anual.")
    if matches[0].key == "epa" and not re.search(r"\b(epa|paro|desempleo)\b", q):
        raise Unresolved("unsupported", "La receta EPA cubre la tasa de paro. Pregunta por ese indicador.")
    if re.search(r"\b(municipio|provincia|barrio|ciudad|alquiler|mediana|mediano|pib|net[oa]|"
                 r"mensual|jovenes|mujeres|hombres|trimestre|trimestres|enero|febrero|marzo|abril|"
                 r"mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\b", q):
        raise Unresolved("unsupported", "La cobertura actual usa indicadores totales, comunidades autónomas y años completos.")
    if re.search(r"\b(predic\w*|pronostic\w*|proyeccion\w*|prevision\w*|forecast|"
                 r"sera|seran|habra|pasara|subira|bajara|crecera|caera|manana|ano que viene|futuro)\b", q):
        raise Unresolved("unsupported", "Solo se consultan observaciones publicadas por el INE.")
    territory_names = "|".join(re.escape(alias) for alias in sorted(REGIONS, key=len, reverse=True))
    territory_pattern = rf"\b(?:{territory_names})\b"
    territories = tuple(dict.fromkeys(REGIONS[match.group()] for match in re.finditer(territory_pattern, q)))
    # Remove statistic phrases before inspecting prepositional complements.
    area_text = re.sub(r"\b(?:tasa de paro|precio de (?:la )?vivienda|"
                       r"variacion (?:anual|interanual) del (?:ipc|ipv)|"
                       r"indice de precios de (?:consumo|la vivienda)|"
                       r"encuesta de poblacion activa)\b", " indicador ", q)
    area_text = re.sub(territory_pattern, " territorio ", area_text)
    allowed_complements = {"territorio", "total", "conjunto", "general", "media", "promedio",
                           "serie", "inflacion", "poblacion", "paro", "desempleo", "ipc", "ipv", "indicador", "que", "cuanto", "funcion", "comparacion"}
    markers = re.findall(r"\b(?:en|de|para|con|frente a)\s+(?:(?:el|la|los|las)\s+)?"
                         r"([a-z][a-z-]*)", area_text)
    unknown_comparison = re.search(r"\bterritorio\s+(?:y|frente a|con|vs)\s+([a-z][a-z-]*)", area_text)
    if (any(word not in allowed_complements for word in markers)
            or (unknown_comparison and unknown_comparison[1] not in allowed_complements)):
        raise Unresolved("ambiguous", "Indica España o el nombre de una comunidad autónoma.")
    territories = territories or ("España",)
    years = tuple(sorted(set(map(int, re.findall(r"\b\d{4}\b", q)))))
    current_year = datetime.now(UTC).year
    if years and years[-1] > current_year:
        raise Unresolved("unsupported", "El periodo incluye años futuros.")
    if len(territories) > 4 or len(years) > 2:
        raise Unresolved("unsupported", "Consulta hasta cuatro territorios y dos años.")
    if re.search(r"\b(?:entre|desde|de) \d{4} (?:a|hasta|y) \d{4}\b", q) and len(years) == 2:
        if years[-1] - years[0] > 4:
            raise Unresolved("unsupported", "El intervalo admite hasta cinco años.")
        years = tuple(range(years[0], years[-1] + 1))
    open_range = len(years) == 1 and bool(re.search(r"\bdesde \d{4}\b", q))
    if open_range:
        if current_year - years[0] > 24:
            raise Unresolved("unsupported", "Los intervalos abiertos admiten hasta 25 años.")
        years = tuple(range(years[0], current_year + 1))
    if re.search(r"\b(compara|comparacion|diferencia)\b", q) and len(territories) == 1 and len(years) == 1:
        raise Unresolved("ambiguous", "Indica otro año o territorio para comparar.")
    trend = re.search(r"evoluci|evolucio|histor|tendencia|compara|cambio|variacion", q)
    return Intent(matches[0], territories, years, 6 if trend else 1, open_range)
