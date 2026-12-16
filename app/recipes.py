import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime

from .models import Breakdown, PeriodSelection, QueryPlan, ResolvedQuery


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
    Recipe("census", "Censo de población", "Población según el censo", "CENSOP", "Censo de Población",
           r"censo de poblaci[oó]n|censo", "población comunidad autónoma provincia sexo",
           "¿Cuánta población había en Andalucía según el censo en 2024?", "personas"),
    Recipe("dwellings", "Viviendas del censo", "Viviendas según el censo", "CENSOPV",
           "Censos de Población y Viviendas",
           r"censo de viviendas|viviendas?[^.]{0,80}censo|censo[^.]{0,80}viviendas?", "viviendas",
           "¿Cuántas viviendas principales había en Andalucía según el censo?", "viviendas"),
    Recipe("urban", "Indicadores urbanos", "Población residente en la ciudad", "UA", "Indicadores Urbanos",
           r"indicadores? urbanos?|urbano|urbana|ciudad", "indicadores urbanos",
           "¿Cuántos habitantes tiene la ciudad de Madrid en 2025?", "personas"),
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
# Ciudades con capacidad verificada en Indicadores Urbanos (UA, tabla
# 69301, ámbito NAC-MUN, 113 ciudades). Solo estas cuatro tienen caso de
# descubrimiento y evidencia grabada en esta fase; Ronda, por ejemplo,
# no figura entre las ciudades del INE en esa tabla.
CITIES = {
    "madrid": "Madrid",
    "barcelona": "Barcelona",
    "sevilla": "Sevilla",
    "valencia": "València",
}
# Alias de territorio para el enrutador: comunidades y ciudades comparten
# nombres (Madrid es comunidad y ciudad); el nivel lo decide la receta.
TERRITORY_ALIASES = {**REGIONS, **CITIES}

# Las 17 comunidades autónomas, en el orden del registro, para los rankings
# que no nombran territorios («¿Qué comunidad tiene el paro más alto?»).
ALL_CCAA = (
    "Andalucía", "Aragón", "Asturias", "Balears, Illes", "Canarias", "Cantabria",
    "Castilla y León", "Castilla-La Mancha", "Cataluña", "Comunitat Valenciana",
    "Extremadura", "Galicia", "Madrid", "Murcia", "Navarra", "País Vasco", "La Rioja",
)

# Provincias con el nombre exacto que usa el INE en las tablas 59589 y
# 76154. Las claves están normalizadas (sin acentos, en minúsculas); varias
# provincias comparten nombre con su comunidad, pero el valor INE difiere
# en algunos casos (Alicante/Alacant, Araba/Álava, Bizkaia, Coruña, A...).
PROVINCES = {
    "albacete": "Albacete", "alicante": "Alicante/Alacant", "almeria": "Almería",
    "alava": "Araba/Álava", "araba": "Araba/Álava", "asturias": "Asturias",
    "avila": "Ávila", "badajoz": "Badajoz", "baleares": "Balears, Illes",
    "barcelona": "Barcelona", "vizcaya": "Bizkaia", "bizkaia": "Bizkaia",
    "burgos": "Burgos", "caceres": "Cáceres", "cadiz": "Cádiz",
    "cantabria": "Cantabria", "castellon": "Castellón/Castelló",
    "ciudad real": "Ciudad Real", "cordoba": "Córdoba",
    "coruna": "Coruña, A", "la coruna": "Coruña, A", "a coruna": "Coruña, A",
    "cuenca": "Cuenca", "guipuzcoa": "Gipuzkoa", "gipuzkoa": "Gipuzkoa",
    "gerona": "Girona", "girona": "Girona", "granada": "Granada",
    "guadalajara": "Guadalajara", "huelva": "Huelva", "huesca": "Huesca",
    "jaen": "Jaén", "leon": "León", "lerida": "Lleida", "lleida": "Lleida",
    "lugo": "Lugo", "madrid": "Madrid", "malaga": "Málaga", "murcia": "Murcia",
    "navarra": "Navarra", "orense": "Ourense", "ourense": "Ourense",
    "palencia": "Palencia", "las palmas": "Palmas, Las", "pontevedra": "Pontevedra",
    "la rioja": "Rioja, La", "rioja": "Rioja, La", "salamanca": "Salamanca",
    "santa cruz de tenerife": "Santa Cruz de Tenerife", "tenerife": "Santa Cruz de Tenerife",
    "segovia": "Segovia", "sevilla": "Sevilla", "soria": "Soria",
    "tarragona": "Tarragona", "teruel": "Teruel", "toledo": "Toledo",
    "valencia": "Valencia/València", "valladolid": "Valladolid", "zamora": "Zamora",
    "zaragoza": "Zaragoza", "ceuta": "Ceuta", "melilla": "Melilla",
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
    resolved: ResolvedQuery | None = None

    @property
    def indicator_label(self):
        """Etiqueta del indicador según el desglose: la variación mensual
        del IPC y la mediana salarial no son la variación anual ni la media."""
        for item in (self.resolved.plan.breakdowns if self.resolved else ()):
            if item.dimension == "Tipo de dato" and item.value == "Variación mensual":
                return "Variación mensual del IPC"
            if item.dimension == "Medidas y percentiles" and item.value == "Mediana":
                return "Mediana salarial anual"
        return self.recipe.indicator

    @property
    def interpretation(self):
        period = " y ".join(map(str, self.years)) if self.years else "últimos periodos disponibles"
        if self.open_range:
            period = f"desde {self.years[0]} hasta {self.years[-1]}"
        area = ", ".join(self.territories)
        if self.resolved is None:
            return f"{self.recipe.indicator} · {area} (ámbito estatal o autonómico) · {period}"
        level = {"national": "estatal", "regional": "autonómico", "province": "provincial",
                 "city": "urbano"}[
            self.resolved.plan.territorial_level
        ]
        breakdown = " · ".join(item.value for item in self.resolved.plan.breakdowns
                               if item.dimension not in ("Tipo de dato", "Medidas y percentiles")
                               or item.value not in ("Variación mensual", "Mediana"))
        detail = f" · {breakdown}" if breakdown else ""
        return (f"{self.indicator_label}{detail} · {area} (ámbito {level}) · {period} · "
                f"frecuencia {self.resolved.frequency.lower()}")


def route(question, hint=None, previous_plan=None):
    q = normalize(question)
    if re.search(r"\b(inventa|finge|falsea|fabrica|simula|alucina)\b", q):
        raise Unresolved("unsupported", "Solo se muestran observaciones recuperadas del INE.")
    matches = [r for r in RECIPES if re.search(rf"\b(?:{normalize(r.words)})\b", q)]
    if len(matches) > 1:
        # Desambiguación entre recetas que comparten palabras: el censo
        # manda sobre población/vivienda genéricas, y lo urbano sobre
        # población genérica («habitantes de la ciudad de Madrid»).
        if re.search(r"\bcenso\b", q):
            census_matches = [r for r in matches if r.key in ("census", "dwellings")]
            if len(census_matches) == 1:
                matches = census_matches
            elif len(census_matches) > 1 and re.search(r"\bvivienda", q):
                matches = [r for r in census_matches if r.key == "dwellings"]
        if len(matches) > 1 and re.search(r"\b(ciudad|urbano|urbana|indicadores urbanos)\b", q):
            urban_matches = [r for r in matches if r.key == "urban"]
            if urban_matches:
                matches = urban_matches
    if not matches and previous_plan is not None:
        if re.search(r"\b(mujeres?|hombres?|sexo|edad)\b", q):
            raise Unresolved("unsupported", "Ese cambio de desglose no está verificado; se conserva el plan anterior.")
        recipe = next(r for r in RECIPES if r.key == previous_plan.indicator)
        territory_names = "|".join(re.escape(alias) for alias in sorted(TERRITORY_ALIASES, key=len, reverse=True))
        found = tuple(dict.fromkeys(TERRITORY_ALIASES[m.group()] for m in re.finditer(rf"\b(?:{territory_names})\b", q)))
        city_only = {city for city in CITIES.values()} - set(REGIONS.values())
        if previous_plan.indicator != "urban" and any(territory in city_only for territory in found):
            raise Unresolved("ambiguous", "Indica España o el nombre de una comunidad autónoma.")
        territories = previous_plan.territories
        if found:
            territories = tuple(dict.fromkeys((*territories, *found))) if re.search(r"\b(con|tambien|ademas|frente a)\b", q) else found
        analyses = list(previous_plan.analyses)
        if re.search(r"\b(ranking|clasificacion|ordena)\b", q) and "ranking" not in analyses:
            analyses.append("ranking")
        if re.search(r"\b(base 100|indice 100)\b", q) and "base_100" not in analyses:
            analyses.append("base_100")
        years = tuple(sorted(set(map(int, re.findall(r"\b\d{4}\b", q))))) or previous_plan.period.years
        level = "national" if territories == ("España",) else previous_plan.territorial_level
        plan = previous_plan.model_copy(update={
            "territories": territories,
            "territorial_level": level,
            "comparison": previous_plan.comparison or len(territories) > 1,
            "ranking": "ranking" in analyses,
            "analyses": tuple(analyses),
            "period": previous_plan.period.model_copy(update={"years": years}),
        })
        from .capabilities import resolve_plan
        resolved = resolve_plan(plan)
        return Intent(recipe, plan.territories, plan.period.years, plan.period.count,
                      plan.period.open_range, resolved)
    if not matches and hint:
        matches = [r for r in RECIPES if r.key == hint]
    if len(matches) != 1:
        raise Unresolved("ambiguous", "Indica un indicador: inflación, tasa de paro, población, precio de vivienda o salario medio anual.")
    if matches[0].key == "epa" and not re.search(r"\b(epa|paro|desempleo)\b", q):
        raise Unresolved("unsupported", "La receta EPA cubre la tasa de paro. Pregunta por ese indicador.")
    if matches[0].key == "census" and re.search(r"\b(mujeres?|hombres?|sexo)\b", q):
        raise Unresolved("unsupported", "El censo por sexo aún no tiene un contrato verificado; se consulta el total.")
    if matches[0].key == "urban" and re.search(
            r"\b(edad mediana|proporci[oó]n|nacidos? en el extranjero|nacionales|nativos)\b", q):
        raise Unresolved("unsupported", "De los indicadores urbanos solo la población residente tiene contrato verificado.")
    rejected_words = (r"municipio|barrio|alquiler|pib|net[oa]|"
                      r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|"
                      r"noviembre|diciembre")
    if matches[0].key != "urban":
        rejected_words = r"ciudad|" + rejected_words
    if re.search(rf"\b({rejected_words})\b", q):
        raise Unresolved("unsupported", "La combinación solicitada no forma parte de las capacidades verificadas.")
    if re.search(r"\b(predic\w*|pronostic\w*|proyeccion\w*|prevision\w*|forecast|"
                 r"sera|seran|habra|pasara|subira|bajara|crecera|caera|manana|ano que viene|futuro)\b", q):
        raise Unresolved("unsupported", "Solo se consultan observaciones publicadas por el INE.")
    province_mode = bool(re.search(r"\bprovincias?\b", q))
    names = {**REGIONS, **CITIES}
    if province_mode:
        # En modo provincial mandan los nombres de provincia del INE
        # (Barcelona, Alicante/Alacant, Araba/Álava...), que en varios
        # casos difieren del nombre de la comunidad.
        names.update(PROVINCES)
    territory_names = "|".join(re.escape(alias) for alias in sorted(names, key=len, reverse=True))
    territory_pattern = rf"\b(?:{territory_names})\b"
    territories = tuple(dict.fromkeys(names[match.group()] for match in re.finditer(territory_pattern, q)))
    mentioned_territory = bool(territories)
    # Las ciudades solo son territorio válido para Indicadores Urbanos.
    # Para los demás dominios, «Barcelona» o «Sevilla» no son una
    # comunidad autónoma: se rechazan como antes, sin sustituirlas.
    city_only = {city for city in CITIES.values()} - set(REGIONS.values())
    if matches[0].key != "urban" and not province_mode and any(territory in city_only for territory in territories):
        raise Unresolved("ambiguous", "Indica España o el nombre de una comunidad autónoma.")
    if matches[0].key == "urban" and not territories:
        raise Unresolved("unsupported", "Indica una ciudad verificada de Indicadores Urbanos: Madrid, Barcelona, Sevilla o Valencia.")
    # Sin preposición, un nombre propio desconocido («tiene Ronda») caía
    # silenciosamente a España. Un nombre propio en mitad de la pregunta
    # que no sea un territorio conocido se rechaza como ambiguo.
    known_names = set()
    for alias in list(names) + list(names.values()):
        known_names |= set(re.findall(r"[a-z]+", normalize(alias)))
    stopwords = {"la", "el", "los", "las", "de", "del", "en", "y", "con", "por", "para", "segun", "una", "un"}
    for word in re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]+", question)[1:]:
        if (word[0].isupper() and word[1:].islower()
                and normalize(word) not in known_names and normalize(word) not in stopwords):
            raise Unresolved("ambiguous", "Indica España o el nombre de una comunidad autónoma.")
    # Remove statistic phrases before inspecting prepositional complements.
    area_text = re.sub(r"\b(?:tasa de paro|precio de (?:la )?vivienda|"
                       r"variacion (?:anual|interanual) del (?:ipc|ipv)|"
                       r"indice de precios de (?:consumo|la vivienda)|"
                       r"encuesta de poblacion activa)\b", " indicador ", q)
    area_text = re.sub(territory_pattern, " territorio ", area_text)
    allowed_complements = {"territorio", "total", "conjunto", "general", "media", "promedio",
                           "serie", "inflacion", "poblacion", "paro", "desempleo", "ipc", "ipv",
                           "indicador", "que", "cuanto", "funcion", "comparacion", "alimentos",
                           "bebidas", "mujeres", "hombres", "menores", "jovenes", "nueva",
                           "segunda", "mano", "mensual", "mediana", "provincia", "edad", "anos", "ciudad", "urbano", "urbana",
                           *{normalize(city) for city in CITIES.values()}}
    markers = re.findall(r"\b(?:en|de|para|con|frente a)\s+(?:(?:el|la|los|las)\s+)?"
                         r"([a-z][a-z-]*)", area_text)
    unknown_comparison = re.search(r"\bterritorio\s+(?:y|frente a|con|vs)\s+(?:de\s+)?([a-z][a-z-]*)", area_text)
    if (any(word not in allowed_complements for word in markers)
            or (unknown_comparison and unknown_comparison[1] not in allowed_complements)):
        raise Unresolved("ambiguous", "Indica España o el nombre de una comunidad autónoma.")
    territories = territories or ("España",)
    level = "city" if matches[0].key == "urban" else (
        "province" if province_mode else (
            "national" if territories == ("España",) else "regional"
        )
    )
    years = tuple(sorted(set(map(int, re.findall(r"\b\d{4}\b", q)))))
    current_year = datetime.now(UTC).year
    if years and years[-1] > current_year:
        raise Unresolved("unsupported", "El periodo incluye años futuros.")
    if len(territories) > 17 or len(years) > 2:
        raise Unresolved("unsupported", "Consulta hasta diecisiete territorios y dos años.")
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
    breakdowns = []
    key = matches[0].key
    if key == "ipc" and re.search(r"\balimentos?\b|bebidas no alcoholicas", q):
        breakdowns.append(Breakdown(dimension="Grupos ECOICOP ver.2",
                                    value="Alimentos y bebidas no alcohólicas"))
    if key == "ipc" and re.search(r"\b(mensual|este mes|variacion mensual|"
                                 r"respecto al mes (pasado|anterior))\b", q):
        # «Subió este mes» es la variación mensual; una mención suelta de
        # un mes («IPC noviembre») sigue siendo la variación anual del
        # último periodo publicado y la resuelve el planificador.
        breakdowns.append(Breakdown(dimension="Tipo de dato", value="Variación mensual"))
    if key == "epa":
        if re.search(r"\b(menores? de 25|paro juvenil|jovenes?)\b", q):
            breakdowns.append(Breakdown(dimension="Edad", value="Menores de 25 años"))
        if re.search(r"\bmujeres?\b", q) and re.search(r"\b20\s*(?:a|-)\s*24\b", q):
            breakdowns = [Breakdown(dimension="Sexo", value="Mujeres"),
                          Breakdown(dimension="Edad", value="De 20 a 24 años")]
        elif re.search(r"\b(mujeres?|hombres?)\b", q):
            raise Unresolved("unsupported", "Ese cruce de sexo y edad no está verificado para la tasa de paro.")
    if key == "population":
        if re.search(r"\bmujeres?\b", q) and re.search(r"\b25 anos?\b", q):
            breakdowns = [Breakdown(dimension="Edad simple", value="25 años"),
                          Breakdown(dimension="Sexo", value="Mujeres")]
        elif re.search(r"\b(mujeres?|hombres?|\d+ anos?)\b", q):
            raise Unresolved("unsupported", "Esa combinación de sexo y edad simple no está verificada.")
    if key == "housing":
        if re.search(r"\bviviendas? nuevas?\b|\bnueva\b", q):
            breakdowns.append(Breakdown(dimension="General, vivienda nueva y de segunda mano",
                                        value="Vivienda nueva"))
        elif re.search(r"\bsegunda mano\b", q):
            breakdowns.append(Breakdown(dimension="General, vivienda nueva y de segunda mano",
                                        value="Vivienda segunda mano"))
    if key == "wages":
        if re.search(r"\bmujeres?\b", q):
            breakdowns.append(Breakdown(dimension="Sexo", value="Mujeres"))
        elif re.search(r"\bhombres?\b", q):
            breakdowns.append(Breakdown(dimension="Sexo", value="Hombres"))
        if re.search(r"\bmediana\b", q):
            breakdowns.append(Breakdown(dimension="Medidas y percentiles", value="Mediana"))
    if key == "dwellings":
        # La pregunta llega normalizada (sin tildes): «vacía» es «vacia».
        vivienda = (
            (r"no principales?", "Vivienda no principal"),
            (r"principales?", "Vivienda principal"),
            (r"secundarias?", "Vivienda secundaria"),
            (r"vacias?", "Vivienda vacía"),
            (r"familiares?", "Vivienda familiar"),
            (r"colectivas?", "Vivienda colectiva"),
        )
        for pattern, value in vivienda:
            if re.search(rf"\bviviendas? {pattern}\b", q):
                breakdowns.append(Breakdown(dimension="Tipo de vivienda", value=value))
                break
    requested_frequency = None
    if re.search(r"\b(mensual|mensuales|cada mes)\b", q):
        requested_frequency = "Mensual"
    elif re.search(r"\b(trimestral|trimestrales|cada trimestre)\b", q):
        requested_frequency = "Trimestral"
    elif re.search(r"\b(anual|anuales|cada ano)\b", q) and "variacion anual" not in q:
        requested_frequency = "Anual"
    comparison = bool(re.search(r"\b(compara|comparacion|diferencia|frente a|vs)\b", q)
                      or len(territories) > 1 or len(years) > 1)
    ranking = bool(re.search(r"\b(ranking|clasificacion|orden(?:a|ar)?|de mayor a menor|"
                             r"mas alt[oa]s?|mas baj[oa]s?)\b", q))
    if ranking and not mentioned_territory:
        # «¿Qué comunidad tiene el paro más alto?» no nombra territorios:
        # el ranking cubre las 17 CCAA. El registro de capacidades sigue
        # mandando: si el desglose no cubre todas, se rechaza.
        territories = ALL_CCAA
        level = "regional"
    if ranking and len(territories) < 2:
        raise Unresolved("ambiguous", "Indica al menos dos territorios para construir el ranking.")
    analyses = ["latest", "series"]
    if trend:
        analyses.extend(["percentage_points" if matches[0].unit == "%" else "absolute_change",
                         "percentage_change", "mean", "minimum", "maximum"])
    if ranking:
        analyses.append("ranking")
    if re.search(r"\b(base 100|indice 100)\b", q):
        analyses.append("base_100")
    plan = QueryPlan(
        indicator=key,
        territories=territories,
        territorial_level=level,
        breakdowns=tuple(breakdowns),
        period=PeriodSelection(years=years, count=6 if trend else 1,
                               open_range=open_range, frequency=requested_frequency),
        comparison=comparison,
        ranking=ranking,
        analyses=tuple(dict.fromkeys(analyses)),
    )
    from .capabilities import resolve_plan
    resolved = resolve_plan(plan)
    return Intent(matches[0], territories, years, plan.period.count, open_range, resolved)


def intent_from_plan(plan):
    from .capabilities import resolve_plan

    resolved = resolve_plan(plan)
    recipe = next(item for item in RECIPES if item.key == plan.indicator)
    return Intent(recipe, plan.territories, plan.period.years, plan.period.count,
                  plan.period.open_range, resolved)
