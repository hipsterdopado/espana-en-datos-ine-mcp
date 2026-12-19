import calendar
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime

from .models import Breakdown, PeriodSelection, QueryPlan, ResolvedQuery


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if unicodedata.category(c) != "Mn")


def is_causal(question):
    """True si la pregunta pide una causa, no un dato.

    «¿Por qué subió el IPC?» no se responde con la cifra: el INE publica
    las observaciones, no sus causas, así que devolver el valor como si
    respondiera al porqué sería engañoso. La guarda vive aquí y no en el
    planificador LLM: el enrutador determinista la aplica antes de resolver
    y `_check_fidelity` la vuelve a aplicar a cualquier plan del LLM.
    """
    q = normalize(question)
    return bool(re.search(
        r"\bpor que\b"
        r"|\bque (?:lo )?(?:caus\w*|provoc\w*|origin\w*|motiv\w*|explic\w*)\b"
        r"|\bcausas?\b|\bprovoc\w*\b|\borigin\w*\b|\bmotiv\w*\b"
        r"|\bdebido a\b|\ba causa de\b|\bpor culpa de\b|\bse debe\b"
        r"|\brazon\b",
        q))


def check_causal(question):
    if is_causal(question):
        raise Unresolved(
            "unsupported",
            "El INE publica las cifras, no sus causas: no puedo explicar por qué "
            "subió o bajó un indicador. Pregunta por el dato, por ejemplo "
            "«¿Cuánto subió el IPC en 2024?».")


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
    # Operaciones adicionales del mismo dominio: (código, texto de búsqueda
    # de la operación, texto de búsqueda de sus tablas). El PIB usa CNTR2010
    # para el crecimiento trimestral y CRE para el PIB per cápita.
    extra_operations: tuple[tuple[str, str, str], ...] = ()

    def search_terms(self, code):
        """Textos de búsqueda de la operación y sus tablas para un código."""
        if code == self.code:
            return self.operation, self.search
        for extra_code, extra_operation, extra_search in self.extra_operations:
            if code == extra_code:
                return extra_operation, extra_search
        raise Unresolved("ine_error", "El indicador no coincide con el plan validado.")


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
    Recipe("rent", "Alquiler", "Variación anual del IPVA", "IPVA", "Índice de Precios de Vivienda en Alquiler",
           r"alquiler|alquileres|arrendamiento|arrendamientos", "vivienda en alquiler",
           "¿Cuánto ha subido el alquiler en España?", "%"),
    Recipe("rent_reference", "Índice de referencia del alquiler", "Variación anual del IRAV", "IRAV",
           "Índice de Referencia de Arrendamientos de Vivienda",
           r"irav|referencia", "arrendamientos de vivienda",
           "¿Cuál es la variación anual del índice de referencia del alquiler?", "%"),
    Recipe("mortgages", "Hipotecas", "Hipotecas constituidas sobre viviendas", "HPT",
           "Estadística de Hipotecas",
           r"hipoteca|hipotecas", "hipotecas",
           "¿Cuántas hipotecas se firmaron en España en 2025?", "hipotecas"),
    Recipe("sales", "Compraventas", "Compraventa de viviendas", "ETDP",
           "Estadística de Transmisión de Derechos de la Propiedad",
           r"compraventa|compraventas|vend\w*", "compraventa",
           "¿Cuántas viviendas se vendieron en España en 2025?", "viviendas"),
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
    Recipe("pib", "PIB y crecimiento", "PIB", "CNTR2010",
           "Contabilidad Nacional Trimestral de España: Principales Agregados",
           r"pib|producto interior bruto", "Contabilidad Nacional Trimestral",
           "¿Cuánto creció el PIB en España?", "%",
           extra_operations=(("CRE", "Contabilidad Regional de España", "Contabilidad Regional"),)),
    Recipe("ipca", "Inflación armonizada", "Variación anual del IPCA", "IPCA",
           "Índice de Precios de Consumo Armonizado (IPCA)",
           r"ipca|inflacion armonizada|armonizad[oa]", "general grupos",
           "¿Cómo ha evolucionado la inflación armonizada en España?", "%"),
    Recipe("tourism", "Turismo hotelero", "Viajeros y pernoctaciones en hoteles", "EOH",
           "Encuesta de Ocupación Hotelera", r"viajeros?|pernoctaciones",
           "viajeros", "¿Cuántos viajeros hubo en hoteles en España?", "viajeros"),
    Recipe("arrivals", "Llegadas de turistas", "Turistas internacionales", "FR",
           "Movimientos Turísticos en Fronteras", r"llegadas|turistas|visitantes|fronteras",
           "llegadas", "¿Cuántos turistas llegaron a España?", "personas"),
    Recipe("employed", "Ocupados", "Ocupados", "EPA", "Encuesta de Población Activa",
           r"ocupad[oa]s?|poblacion ocupada", "ocupados",
           "¿Cuántos ocupados hay en España?", "personas"),
    Recipe("active", "Activos", "Activos", "EPA", "Encuesta de Población Activa",
           r"activ[oa]s?|poblacion activa", "activos",
           "¿Cuántos activos hay en España?", "personas"),
    Recipe("births", "Nacimientos", "Nacimientos", "MNPN", "MNP Estadística de Nacimientos",
           r"nacimientos?|nacidos?|natalidad", "nacimientos",
           "¿Cuántos nacimientos hubo en España en 2024?", "nacimientos"),
    Recipe("deaths", "Defunciones", "Defunciones", "MNPD", "MNP Estadística de Defunciones",
           r"defunciones|fallecidos?|fallecimientos", "defunciones",
           "¿Cuántas defunciones hubo en España en 2024?", "personas"),
    Recipe("life_expectancy", "Esperanza de vida", "Esperanza de vida al nacer", "TM",
           "Tablas de Mortalidad", r"esperanza de vida|longevidad", "esperanza de vida",
           "¿Cuál es la esperanza de vida en España?", "años"),
    Recipe("vegetative", "Saldo vegetativo", "Saldo vegetativo por mil habitantes", "IDB",
           "Indicadores Demográficos Básicos",
           r"saldo vegetativo|crecimiento vegetativo|vegetativo", "saldo vegetativo",
           "¿Cuál es el saldo vegetativo por mil habitantes en España?", "por mil habitantes"),
    Recipe("projection", "Población proyectada", "Población residente proyectada", "PROP",
           "Proyecciones de Población", r"proyeccion\w*|proyectad\w*", "población residente",
           "¿Cuántos habitantes tendrá España en 2050 según la proyección del INE?", "personas"),
    Recipe("households", "Hogares proyectados", "Hogares proyectados", "PROH",
           "Proyección de Hogares", r"hogares|hogar", "hogares",
           "¿Cuántos hogares habrá en España en 2040 según la proyección del INE?", "hogares"),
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

# Municipios con población verificada en el padrón (DPOP, tabla 29005):
# nombre normalizado -> nombre oficial del INE. Solo estos nombres resuelven
# a nivel municipal; los homónimos exigen provincia y los no listados se
# rechazan. Debe coincidir con los territorios de `population.total.municipality`.
MUNICIPALITIES = {
    "ronda": "Ronda", "madrid": "Madrid", "marbella": "Marbella",
    "sevilla": "Sevilla", "malaga": "Málaga", "barcelona": "Barcelona",
    "zaragoza": "Zaragoza", "vitoria-gasteiz": "Vitoria-Gasteiz",
    "arriate": "Arriate", "murcia": "Murcia",
}
# Nombres que solo son municipio (no son comunidad ni provincia): valen sin
# decir «municipio». Los demás exigen «municipio de …» explícito.
BARE_MUNICIPALITIES = frozenset({"ronda", "marbella", "arriate", "vitoria-gasteiz"})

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


def extract_municipalities(q):
    """Municipios verificados mencionados en la pregunta normalizada.

    Devuelve una tupla de nombres oficiales o ``None``. Un nombre vale
    explícito tras «municipio/ciudad (de)» o, si solo es municipio, también
    sin esa palabra. «Por municipio» es un desglose, no un municipio.
    """
    names = "|".join(re.escape(name) for name in sorted(MUNICIPALITIES, key=len, reverse=True))
    explicit = tuple(dict.fromkeys(
        MUNICIPALITIES[m.group(1)] for m in re.finditer(
            rf"\b(?:municipio|ciudad)\s+(?:de\s+)?(?:el\s+|la\s+)?({names})\b", q)))
    bare_names = "|".join(re.escape(name) for name in sorted(BARE_MUNICIPALITIES, key=len, reverse=True))
    bare = tuple(dict.fromkeys(
        MUNICIPALITIES[m.group()] for m in re.finditer(rf"\b(?:{bare_names})\b", q)))
    found = tuple(dict.fromkeys((*explicit, *bare)))
    return found or None
PROJECTION_DOMAINS = ("projection", "households")
# Horizonte verificado en vivo de las proyecciones oficiales: PROP cubre
# 2026–2076 (tablas 36643/36680) y PROH 2026–2041 (tabla 54562).
PROJECTION_RANGE = {"projection": (2026, 2076), "households": (2026, 2041)}
FREQUENCY_BY_DOMAIN = {"ipc": "Mensual", "epa": "Anual", "population": "Trimestral",
                       "housing": "Trimestral", "wages": "Anual",
                       "census": "Anual", "dwellings": "Anual", "urban": "Anual",
                       "projection": "Anual", "households": "Anual"}
PERIODS_PER_YEAR = {"Mensual": 12, "Trimestral": 4, "Anual": 1}
MONTHS = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
          "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11,
          "diciembre": 12}
MONTH_PATTERN = ("enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|"
                 "octubre|noviembre|diciembre")


def _month_end(year, month):
    last = calendar.monthrange(year, month)[1]
    return f"{year}-{month:02d}-{last:02d}"


def _parse_month_range(q):
    """Rango libre con meses: devuelve (inicio, fin, abierto) en ISO o None.

    Admite «entre marzo y junio de 2024», «de marzo de 2023 a junio de 2024»,
    «desde marzo de 2020» (abierto hasta el mes actual) y «en marzo de 2024».
    """
    now = datetime.now(UTC)
    match = re.search(rf"\bentre ({MONTH_PATTERN}) y ({MONTH_PATTERN}) de (\d{{4}})\b", q)
    if match:
        year = int(match.group(3))
        start, end = MONTHS[match.group(1)], MONTHS[match.group(2)]
        if end < start:
            return None
        return f"{year}-{start:02d}-01", _month_end(year, end), False
    match = re.search(rf"\b(?:entre|de) ({MONTH_PATTERN}) de (\d{{4}}) a ({MONTH_PATTERN}) de (\d{{4}})\b", q)
    if match:
        start_year, end_year = int(match.group(2)), int(match.group(4))
        if (end_year, MONTHS[match.group(3)]) < (start_year, MONTHS[match.group(1)]):
            return None
        return (f"{start_year}-{MONTHS[match.group(1)]:02d}-01",
                _month_end(end_year, MONTHS[match.group(3)]), False)
    match = re.search(rf"\bdesde ({MONTH_PATTERN}) de (\d{{4}})\b", q)
    if match:
        year = int(match.group(2))
        return (f"{year}-{MONTHS[match.group(1)]:02d}-01",
                _month_end(now.year, now.month), True)
    match = re.search(rf"\ben ({MONTH_PATTERN}) de (\d{{4}})\b", q)
    if match:
        year = int(match.group(2))
        month = MONTHS[match.group(1)]
        return f"{year}-{month:02d}-01", _month_end(year, month), False
    return None


def _format_date_range(start, end, open_range=False):
    """«2024-03-01» a «2024-06-30» -> «marzo a junio de 2024»."""
    start_year, start_month = int(start[:4]), int(start[5:7])
    end_year, end_month = int(end[:4]), int(end[5:7])
    names = {number: name for name, number in MONTHS.items()}
    if open_range:
        return f"desde {names[start_month]} de {start_year}"
    if start_year == end_year and start_month == end_month:
        return f"{names[start_month]} de {start_year}"
    if start_year == end_year:
        return f"{names[start_month]} a {names[end_month]} de {start_year}"
    return f"{names[start_month]} de {start_year} a {names[end_month]} de {end_year}"


def mentioned_territory_values(question):
    """Valores oficiales de territorio mencionados en la pregunta.

    La misma lógica que usa la guarda de fidelidad del planificador:
    alias normalizados de comunidades, provincias, municipios y
    ciudades. Un alias puede resolver a varios valores («madrid» es
    comunidad y municipio; «rioja», comunidad y provincia).
    """
    q = normalize(question)
    aliases = sorted(set(REGIONS) | set(PROVINCES) | set(MUNICIPALITIES) | set(CITIES),
                     key=len, reverse=True)
    mentioned = set()
    for m in re.finditer(r"\b(?:" + "|".join(re.escape(a) for a in aliases) + r")\b", q):
        mentioned.update(v for v in (REGIONS.get(m.group()), PROVINCES.get(m.group()),
                                     MUNICIPALITIES.get(m.group()), CITIES.get(m.group())) if v)
    return mentioned


def looks_like_followup(question):
    """True si la pregunta parece continuar el plan anterior.

    Es una regla estructural, no por frase: empieza por «y», es un
    fragmento corto (un territorio, un año, un mes, «el mes pasado»),
    o lleva una marca de seguimiento («también», «además», «ahora»,
    «compara», «ranking», «base 100»). Una pregunta completa («¿Cuánto
    ha subido la cesta de la compra en 2024?») no es un seguimiento
    aunque mencione un año: es una pregunta nueva y no debe heredar el
    territorio del plan anterior. Sin nada de eso, es una pregunta
    nueva y el planificador LLM decide con el plan anterior como
    contexto.
    """
    q = normalize(question)
    words = q.split()
    if q.startswith("y ") or q == "y":
        return True
    if re.search(r"\b(tambien|ademas|ahora|compara|ranking|base 100|indice 100|"
                 r"frente a|con)\b", q):
        return True
    if len(words) <= 4 and mentioned_territory_values(q):
        return True
    if len(words) <= 4 and re.search(r"\b\d{4}\b", q):
        return True
    if len(words) <= 4 and re.search(rf"\b(?:{MONTH_PATTERN})\b", q):
        return True
    if len(words) <= 5 and re.search(r"\b(pasado|anterior|ultim[oa]s?)\b", q):
        return True
    return False


# Cadena de ámbitos para ofrecer el más cercano cuando el indicador no
# se publica en el territorio pedido: municipio -> provincia -> comunidad
# -> España. Solo los diez municipios verificados y las cuatro ciudades.
# Municipio -> provincia a la que pertenece (nombre oficial del INE -> valor
# de PROVINCES). Solo se usa para subir por la cadena de ámbitos
# (municipio -> provincia -> comunidad -> España) cuando un indicador no se
# publica por municipio. NO significa que el municipio tenga el indicador
# verificado: los municipios con datos verificados son solo los de
# MUNICIPALITIES. Municipios de más de 100.000 habitantes, capitales de
# provincia y Mérida (capital autonómica). Las variantes de nombre comunes
# que el planificador puede devolver van al final, marcadas.
MUNICIPALITY_PROVINCE = {
    "Ronda": "Málaga", "Madrid": "Madrid", "Marbella": "Málaga", "Sevilla": "Sevilla",
    "Málaga": "Málaga", "Barcelona": "Barcelona", "Zaragoza": "Zaragoza",
    "Vitoria-Gasteiz": "Araba/Álava", "Arriate": "Málaga", "Murcia": "Murcia",
    "Valencia": "Valencia/València", "Palma": "Balears, Illes", "Bilbao": "Bizkaia",
    "Barakaldo": "Bizkaia", "Alicante/Alacant": "Alicante/Alacant",
    "Elche": "Alicante/Alacant", "Córdoba": "Córdoba", "Valladolid": "Valladolid",
    "Vigo": "Pontevedra", "Gijón": "Asturias", "L'Hospitalet de Llobregat": "Barcelona",
    "A Coruña": "Coruña, A", "Granada": "Granada", "Oviedo": "Asturias",
    "Terrassa": "Barcelona", "Badalona": "Barcelona", "Cartagena": "Murcia",
    "Jerez de la Frontera": "Cádiz", "Sabadell": "Barcelona", "Móstoles": "Madrid",
    "Santa Cruz de Tenerife": "Santa Cruz de Tenerife", "Pamplona": "Navarra",
    "Almería": "Almería", "Alcalá de Henares": "Madrid", "Leganés": "Madrid",
    "Fuenlabrada": "Madrid", "Santander": "Cantabria", "Burgos": "Burgos",
    "Castellón de la Plana": "Castellón/Castelló", "Alcorcón": "Madrid",
    "San Cristóbal de La Laguna": "Santa Cruz de Tenerife", "Getafe": "Madrid",
    "Salamanca": "Salamanca", "Logroño": "Rioja, La", "Huelva": "Huelva",
    "Badajoz": "Badajoz", "León": "León", "Tarragona": "Tarragona", "Cádiz": "Cádiz",
    "Lleida": "Lleida", "Dos Hermanas": "Sevilla", "Parla": "Madrid",
    "Torrejón de Ardoz": "Madrid", "Mataró": "Barcelona", "Algeciras": "Cádiz",
    "Reus": "Tarragona", "Alcobendas": "Madrid", "Santa Coloma de Gramenet": "Barcelona",
    "Donostia/San Sebastián": "Gipuzkoa", "Jaén": "Jaén", "Ourense": "Ourense",
    "Girona": "Girona", "Lugo": "Lugo", "Pontevedra": "Pontevedra",
    "Santiago de Compostela": "Coruña, A", "Cáceres": "Cáceres",
    "Guadalajara": "Guadalajara", "Toledo": "Toledo", "Palencia": "Palencia",
    "Ciudad Real": "Ciudad Real", "Zamora": "Zamora", "Cuenca": "Cuenca",
    "Segovia": "Segovia", "Ávila": "Ávila", "Huesca": "Huesca", "Soria": "Soria",
    "Teruel": "Teruel", "Mérida": "Badajoz", "Rivas-Vaciamadrid": "Madrid",
    "Roquetas de Mar": "Almería", "Las Palmas de Gran Canaria": "Palmas, Las",
    "Telde": "Palmas, Las", "Santa Lucía de Tirajana": "Palmas, Las",
    # Variantes de nombre comunes (no oficiales del INE).
    "Hospitalet de Llobregat": "Barcelona", "San Sebastián": "Gipuzkoa",
    "La Coruña": "Coruña, A", "Palma de Mallorca": "Balears, Illes",
}
# Alias cortos inequívocos de municipios del mapa (forma normalizada ->
# nombre oficial): «Torrejón» es Torrejón de Ardoz, «Alcalá» es Alcalá
# de Henares. NO están los ambiguos que también son provincia
# (Las Palmas, Santa Cruz, Coruña, Castellón).
MUNICIPALITY_SHORT_NAMES = {
    "torrejon": "Torrejón de Ardoz",
    "alcala": "Alcalá de Henares",
    "jerez": "Jerez de la Frontera",
    "vitoria": "Vitoria-Gasteiz",
    "donostia": "Donostia/San Sebastián",
    "rivas": "Rivas-Vaciamadrid",
    "roquetas": "Roquetas de Mar",
    "santiago": "Santiago de Compostela",
    "la laguna": "San Cristóbal de La Laguna",
    "santa coloma": "Santa Coloma de Gramenet",
    "hospitalet": "L'Hospitalet de Llobregat",
    "san cristobal": "San Cristóbal de La Laguna",
}
_MUNICIPALITY_BY_NORMALIZED = {normalize(name): name for name in MUNICIPALITY_PROVINCE}


def canonical_municipality(name):
    """Nombre oficial del municipio en el mapa de ámbitos, o None.

    Acepta el nombre oficial («Torrejón de Ardoz») y los alias cortos
    («Torrejón»). Sin esto, un plan con el nombre corto no encadena a
    la provincia y la pregunta por el ámbito más cercano solo ofrece
    España.
    """
    key = normalize(name)
    return _MUNICIPALITY_BY_NORMALIZED.get(key) or MUNICIPALITY_SHORT_NAMES.get(key)


def extract_municipality_chain(q):
    """Municipios del mapa de ámbitos mencionados en la pregunta normalizada.

    Último recurso en seguimientos: cubre los 87 municipios de
    MUNICIPALITY_PROVINCE (no solo los 10 con población verificada) y
    los alias cortos. De más larga a más corta, sin duplicados.
    Devuelve nombres oficiales o None.
    """
    candidates = {**_MUNICIPALITY_BY_NORMALIZED, **MUNICIPALITY_SHORT_NAMES}
    names = sorted(candidates, key=len, reverse=True)
    pattern = r"\b(?:" + "|".join(re.escape(n) for n in names) + r")\b"
    found = tuple(dict.fromkeys(candidates[m.group()] for m in re.finditer(pattern, q)))
    return found or None
PROVINCE_REGION = {
    "Albacete": "Castilla-La Mancha", "Alicante/Alacant": "Comunitat Valenciana",
    "Almería": "Andalucía", "Araba/Álava": "País Vasco", "Asturias": "Asturias",
    "Ávila": "Castilla y León", "Badajoz": "Extremadura", "Balears, Illes": "Balears, Illes",
    "Barcelona": "Cataluña", "Bizkaia": "País Vasco", "Burgos": "Castilla y León",
    "Cáceres": "Extremadura", "Cádiz": "Andalucía", "Cantabria": "Cantabria",
    "Castellón/Castelló": "Comunitat Valenciana", "Ciudad Real": "Castilla-La Mancha",
    "Córdoba": "Andalucía", "Coruña, A": "Galicia", "Cuenca": "Castilla-La Mancha",
    "Gipuzkoa": "País Vasco", "Girona": "Cataluña", "Granada": "Andalucía",
    "Guadalajara": "Castilla-La Mancha", "Huelva": "Andalucía", "Huesca": "Aragón",
    "Jaén": "Andalucía", "León": "Castilla y León", "Lleida": "Cataluña",
    "Lugo": "Galicia", "Madrid": "Madrid", "Málaga": "Andalucía", "Murcia": "Murcia",
    "Navarra": "Navarra", "Ourense": "Galicia", "Palencia": "Castilla y León",
    "Palmas, Las": "Canarias", "Pontevedra": "Galicia", "Rioja, La": "La Rioja",
    "Salamanca": "Castilla y León", "Santa Cruz de Tenerife": "Canarias",
    "Segovia": "Castilla y León", "Sevilla": "Andalucía", "Soria": "Castilla y León",
    "Tarragona": "Cataluña", "Teruel": "Aragón", "Toledo": "Castilla-La Mancha",
    "Valencia/València": "Comunitat Valenciana", "Valladolid": "Castilla y León",
    "Zamora": "Castilla y León", "Zaragoza": "Aragón", "Ceuta": "Ceuta", "Melilla": "Melilla",
}
CITY_PROVINCE = {"Madrid": "Madrid", "Barcelona": "Barcelona", "Sevilla": "Sevilla",
                "València": "Valencia/València"}


def nearest_scopes(plan):
    """Ámbitos más cercanos con el indicador del plan, de cerca a lejos.

    Solo para planes de un territorio cuyo nivel no cubre el indicador
    (p. ej. IPC por municipio): sube por la cadena municipio -> provincia
    -> comunidad -> España y se queda con los ámbitos que sí tienen
    capacidad verificada para ese indicador y desglose. Sin candidatos,
    devuelve [].
    """
    from .capabilities import resolve_plan

    if len(plan.territories) != 1:
        return []
    territory = plan.territories[0]
    if territory == "España":
        return []
    chain = []
    if plan.territorial_level == "municipality":
        province = MUNICIPALITY_PROVINCE.get(canonical_municipality(territory) or territory)
        if province:
            chain.append((province, "province"))
            region = PROVINCE_REGION.get(province)
            if region:
                chain.append((region, "regional"))
    elif plan.territorial_level == "province":
        region = PROVINCE_REGION.get(territory)
        if region:
            chain.append((region, "regional"))
    elif plan.territorial_level == "city":
        province = CITY_PROVINCE.get(territory)
        if province:
            chain.append((province, "province"))
            region = PROVINCE_REGION.get(province)
            if region:
                chain.append((region, "regional"))
    chain.append(("España", "national"))
    scopes = []
    for name, level in chain:
        candidate = plan.model_copy(update={"territories": (name,),
                                            "territorial_level": level})
        try:
            resolve_plan(candidate)
        except Unresolved:
            continue
        scopes.append(candidate)
    return scopes


def nearest_question(plan):
    """Pregunta por el ámbito más cercano, o None si no hay ninguno.

    Devuelve (texto, plan_pendiente): el texto pregunta por los ámbitos
    que sí tienen el indicador y el plan pendiente es el plan intentado,
    para que el seguimiento («Málaga») lo complete sin repetir la
    pregunta. Nunca se responde con otro territorio sin avisar del cambio.
    """
    scopes = nearest_scopes(plan)
    if not scopes:
        return None
    recipe = next(r for r in RECIPES if r.key == plan.indicator)
    if any(item.dimension == "Grupos ECOICOP ver.2" and "Alimentos" in item.value
           for item in plan.breakdowns):
        label = "IPC de alimentos"
    else:
        label = recipe.indicator
    level_word = {"municipality": "municipio", "province": "provincia",
                  "city": "ciudad", "regional": "comunidad autónoma"}.get(
                      plan.territorial_level, "territorio")
    province_names = {
        scope.territories[0] for scope in scopes if scope.territorial_level == "province"
    }
    options = []
    for scope in scopes:
        name = scope.territories[0]
        if scope.territorial_level == "province":
            options.append(f"la provincia de {name}")
        elif scope.territorial_level == "regional" and name in province_names:
            # Provincia y comunidad comparten nombre (Madrid, Murcia...):
            # sin esto las dos opciones dirían lo mismo.
            options.append(f"la Comunidad de {name}")
        else:
            options.append(name)
    joined = options[0] if len(options) == 1 else (
        ", ".join(options[:-1]) + " o " + options[-1])
    return (f"{label} no se publica por {level_word}. ¿Te vale {joined}?", plan)


def is_projection(key):
    return key in PROJECTION_DOMAINS


class Unresolved(ValueError):
    def __init__(self, status, message, plan=None):
        super().__init__(message)
        self.status = status
        # Plan intentado cuando el fallo es de cobertura: el llamador
        # puede ofrecer el ámbito más cercano en vez de la respuesta
        # genérica («¿Te vale la provincia de Málaga, Andalucía o
        # España?»). None cuando no hay plan (pregunta sin indicador).
        self.plan = plan


@dataclass(frozen=True)
class Intent:
    recipe: Recipe
    territories: tuple[str, ...]
    years: tuple[int, ...]
    count: int
    open_range: bool = False
    resolved: ResolvedQuery | None = None
    date_range: tuple[str, str] | None = None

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
        if self.date_range is not None:
            period = _format_date_range(*self.date_range, open_range=self.open_range)
        elif self.years:
            period = " y ".join(map(str, self.years))
        else:
            period = "últimos periodos disponibles"
        if self.open_range and self.years:
            period = f"desde {self.years[0]} hasta {self.years[-1]}"
        area = ", ".join(self.territories)
        if self.resolved is None:
            return f"{self.recipe.indicator} · {area} (ámbito estatal o autonómico) · {period}"
        level = {"national": "estatal", "regional": "autonómico", "province": "provincial",
                 "municipality": "municipal",
                 "city": "urbano"}[self.resolved.plan.territorial_level]
        breakdown = " · ".join(item.value for item in self.resolved.plan.breakdowns
                               if item.dimension not in ("Tipo de dato", "Medidas y percentiles")
                               or item.value not in ("Variación mensual", "Mediana"))
        detail = f" · {breakdown}" if breakdown else ""
        projection = (" · Proyección oficial del INE (no un dato observado)"
                      if is_projection(self.recipe.key) else "")
        return (f"{self.indicator_label}{detail} · {area} (ámbito {level}) · {period} · "
                f"frecuencia {self.resolved.frequency.lower()}{projection}")


def route(question, hint=None, previous_plan=None):
    q = normalize(question)
    # Guarda de causalidad: antes de resolver nada, para que ni el
    # enrutador ni el planificador LLM respondan al porqué con una cifra.
    check_causal(question)
    if re.search(r"\b(inventa|finge|falsea|fabrica|simula|alucina)\b", q):
        raise Unresolved("unsupported", "Solo se muestran observaciones recuperadas del INE.")
    years_mentioned = tuple(sorted(set(map(int, re.findall(r"\b\d{4}\b", q)))))
    current_year = datetime.now(UTC).year
    # Proyecciones oficiales: la ÚNICA excepción a la guarda de años futuros.
    # Una pregunta de proyección se reconoce por la palabra «proyección» o
    # por un año futuro junto a población/hogares. Cualquier otro futuro
    # (IPC, paro...) sigue rechazándose más abajo.
    forced = None
    # «Según el censo» pide datos del censo, no una proyección: un año
    # futuro con censo se rechaza más abajo por la guarda de años futuros.
    if ((re.search(r"\bproyecci\w*|\bproyectad\w*", q)
            or any(year > current_year for year in years_mentioned))
            and not re.search(r"\bcenso\b", q)):
        if re.search(r"\bhogar", q):
            forced = "households"
        elif re.search(r"\bpoblaci|\bhabitante", q):
            forced = "projection"
        elif re.search(r"\bproyecci|\bproyectad", q):
            raise Unresolved(
                "unsupported",
                "Las proyecciones oficiales del INE cubren la población y los hogares. "
                "Indica uno de los dos.")
    matches = ([r for r in RECIPES if r.key == forced] if forced else
               [r for r in RECIPES if re.search(rf"\b(?:{normalize(r.words)})\b", q)])
    if len(matches) > 1 and re.search(r"\bipca\b|armonizad[oa]\b", q):
        # «Inflación armonizada» casa con IPC e IPCA: manda el armonizado.
        matches = [r for r in matches if r.key == "ipca"]
    if re.search(r"\bpoblacion activa\b", q) and any(r.key == "active" for r in matches):
        matches = [r for r in matches if r.key == "active"]
    if re.search(r"\bpoblacion ocupada\b", q) and any(r.key == "employed" for r in matches):
        matches = [r for r in matches if r.key == "employed"]
    if re.search(r"\bvegetativo\b", q) and any(r.key == "vegetative" for r in matches):
        matches = [r for r in matches if r.key == "vegetative"]
    if not matches and previous_plan is not None and looks_like_followup(question):
        if re.search(r"\b(mujeres?|hombres?|sexo|edad)\b", q):
            raise Unresolved("unsupported", "Ese cambio de desglose no está verificado; se conserva el plan anterior.")
        recipe = next(r for r in RECIPES if r.key == previous_plan.indicator)
        # Territorio del seguimiento: municipios explícitos o sin
        # «municipio» si solo son municipio, provincias en modo
        # provincial, comunidades en el resto, y provincias como
        # alternativa cuando no hay comunidad: el bot mismo ofrece «la
        # provincia de Málaga» al preguntar por el ámbito, así que la
        # respuesta («Málaga») tiene que valer sin la palabra «provincia».
        municipalities = extract_municipalities(q)
        province_mode = bool(re.search(r"\bprovincias?\b", q))
        if municipalities:
            found, kind = municipalities, "municipality"
        else:
            province_names = "|".join(re.escape(alias) for alias in sorted(PROVINCES, key=len, reverse=True))
            provinces = tuple(dict.fromkeys(PROVINCES[m.group()] for m in re.finditer(rf"\b(?:{province_names})\b", q)))
            region_names = "|".join(re.escape(alias) for alias in sorted(REGIONS, key=len, reverse=True))
            regions = tuple(dict.fromkeys(REGIONS[m.group()] for m in re.finditer(rf"\b(?:{region_names})\b", q)))
            if province_mode:
                found, kind = provinces, "province"
            elif regions:
                found, kind = regions, "regional"
            else:
                found, kind = provinces, "province"
            if not found:
                # Último recurso: municipios del mapa de ámbitos (los 87,
                # no solo los 10 con población verificada) y alias cortos.
                # Va DESPUÉS de provincias y regiones para que «Madrid»
                # siga siendo provincia/comunidad y «Guadalajara» provincia.
                chain = extract_municipality_chain(q)
                if chain:
                    found, kind = chain, "municipality"
        if found:
            # La respuesta a una pregunta por el ámbito más cercano («¿Te
            # vale la provincia de Madrid, la Comunidad de Madrid o
            # España?») es un territorio que existe en varios ámbitos:
            # «Madrid» solo es la provincia si la pregunta ofrecía ese
            # ámbito primero (el más cercano); «la Comunidad de Madrid»
            # o «la provincia de Madrid» lo dicen en la propia respuesta.
            for scope in nearest_scopes(previous_plan):
                if scope.territories != found:
                    continue
                if re.search(r"\bcomunidad\b", q) and scope.territorial_level != "regional":
                    continue
                if re.search(r"\bprovincias?\b", q) and scope.territorial_level != "province":
                    continue
                kind = scope.territorial_level
                break
        territories = previous_plan.territories
        if found:
            territories = tuple(dict.fromkeys((*territories, *found))) if re.search(r"\b(con|tambien|ademas|frente a)\b", q) else found
        analyses = list(previous_plan.analyses)
        if re.search(r"\b(ranking|clasificacion|ordena)\b", q) and "ranking" not in analyses:
            analyses.append("ranking")
        if re.search(r"\b(base 100|indice 100)\b", q) and "base_100" not in analyses:
            analyses.append("base_100")
        years = tuple(sorted(set(map(int, re.findall(r"\b\d{4}\b", q))))) or previous_plan.period.years
        # El nivel se recalcula desde el territorio nuevo: el anterior no
        # vale (un plan nacional de España seguido de «Madrid» es
        # regional; seguido de «Málaga», provincial). Sin territorio nuevo,
        # se conserva el del plan anterior.
        level = previous_plan.territorial_level
        if found:
            level = "national" if territories == ("España",) else kind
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
                      plan.period.open_range, resolved, plan.period.date_range)
    if not matches and hint:
        matches = [r for r in RECIPES if r.key == hint]
    # Desambiguación por especificidad: «vivienda» es genérica frente a
    # alquiler, hipotecas o compraventas, y el IPVA frente al IRAV.
    if len(matches) > 1:
        specific = re.search(r"alquiler|arrendamiento|hipoteca|compraventa|vend", q)
        if specific and not re.search(r"\bipv\b|precio de (?:la )?vivienda|"
                                      r"indice de precios de la vivienda", q):
            matches = [r for r in matches if r.key != "housing"]
        if re.search(r"irav|indice de referencia", q):
            matches = [r for r in matches if r.key != "rent"]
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
    if hint and any(r.key == hint for r in matches):
        # El verificador multi-indicador y el clasificador Gemini pasan una
        # pista cuando la pregunta mezcla dos indicadores: la pista desempata.
        matches = [r for r in matches if r.key == hint]
    if len(matches) != 1:
        raise Unresolved("ambiguous", "Indica un indicador: inflación, inflación armonizada, tasa de paro, ocupados, activos, "
                         "población, precio de vivienda, alquiler, hipotecas, compraventas, salario medio anual, PIB, "
                         "viajeros y pernoctaciones en hoteles, llegadas de turistas, nacimientos, defunciones, "
                         "esperanza de vida, censo, viviendas del censo, población urbana "
                         "o proyección oficial (población u hogares).")
    if re.search(r"\beurozona\b|zona euro|\beuropa\b", q):
        raise Unresolved("unsupported", "La eurozona no es un territorio del INE: el IPCA del INE solo cubre España y la comparación con la eurozona necesita datos de Eurostat.")
    if matches[0].key == "epa" and not re.search(r"\b(epa|paro|desempleo)\b", q):
        raise Unresolved("unsupported", "La receta EPA cubre la tasa de paro. Pregunta por ese indicador.")
    if matches[0].key == "census" and re.search(r"\b(mujeres?|hombres?|sexo)\b", q):
        raise Unresolved("unsupported", "El censo por sexo aún no tiene un contrato verificado; se consulta el total.")
    if matches[0].key == "urban" and re.search(
            r"\b(edad mediana|proporci[oó]n|nacidos? en el extranjero|nacionales|nativos)\b", q):
        raise Unresolved("unsupported", "De los indicadores urbanos solo la población residente tiene contrato verificado.")
    if not forced and re.search(r"\b(predic\w*|pronostic\w*|prevision\w*|forecast|"
                                r"sera|seran|habra|tendra|tendran|pasara|subira|bajara|crecera|caera|manana|"
                                r"ano que viene|futuro)\b", q):
        raise Unresolved("unsupported", "Solo se consultan observaciones publicadas por el INE.")
    if re.search(r"\bpor municipios?\b", q):
        raise Unresolved("unsupported", "El desglose por municipio no forma parte de las capacidades verificadas.")
    municipalities = extract_municipalities(q)
    if matches[0].key != "urban" and municipalities is None and re.search(r"\b(municipio|ciudad)\b", q):
        # «Municipio de <comunidad>» es una contradicción, no una ambigüedad:
        # una comunidad no es un municipio y no hay nada que desambiguar.
        # El nombre puede tener varias palabras («Castilla y León»), así que
        # se busca cualquier alias de comunidad tras «municipio/ciudad».
        tail = re.split(r"\b(?:municipio|ciudad)\b", q, maxsplit=1)[1]
        region_names = "|".join(re.escape(alias) for alias in sorted(REGIONS, key=len, reverse=True))
        if re.search(rf"\b(?:{region_names})\b", tail):
            raise Unresolved("unsupported", "Ese territorio es una comunidad autónoma, no un municipio.")
        raise Unresolved("ambiguous", "Indica un municipio verificado; si el nombre se repite en varias provincias, añade la provincia.")
    # «municipio/ciudad» los resuelve la extracción de arriba; «pib» y
    # «alquiler» ya son capacidades (Fases 3a y 2) y la mediana salarial
    # también (Fase 1): fuera de esta guarda quedan barrio, distrito,
    # neto/a y financiero/a. Los meses no se bloquean: un mes suelto
    # («IPC noviembre», sin año) es relleno y el enrutador lo resuelve
    # como variación anual del último periodo publicado (Fase 4), y un
    # mes dentro de un rango con año lo resuelve el rango libre.
    if re.search(r"\b(barrio|distrito|net[oa]|financier[oa]s?)\b", q):
        raise Unresolved("unsupported", "La combinación solicitada no forma parte de las capacidades verificadas.")
    # Desgloses no verificados de los dominios nuevos: se rechazan antes de
    # inspeccionar los complementos, para que el estado sea «unsupported».
    key = matches[0].key
    if key == "rent":
        if re.search(r"\b(m2|m²|metros? cuadrados?|euros? por metro)\b", q):
            raise Unresolved("unsupported", "El IPVA no publica niveles en euros por metro cuadrado; solo el índice y su variación anual.")
        if re.search(r"\b(unifamiliar|colectiva|antiguedad)\b", q):
            raise Unresolved("unsupported", "Ese desglose del alquiler no está verificado.")
    if key == "mortgages" and re.search(r"\b(importe|capital|tipo de interes|interes medio|"
                                        r"plazo medio|canceladas?|cambios registrales)\b", q):
        raise Unresolved("unsupported", "Ese desglose de hipotecas no está verificado; el importe se publica en miles de euros.")
    if key == "sales" and re.search(r"\b(segunda mano|nuevas?|libre|protegida)\b", q):
        raise Unresolved("unsupported", "Ese régimen o estado de la vivienda no está verificado para las compraventas.")
    province_mode = bool(re.search(r"\bprovincias?\b", q))
    # Alias de territorio: comunidades y ciudades comparten nombres
    # (Madrid es comunidad y ciudad); el nivel lo decide la receta.
    territory_aliases = {**REGIONS, **CITIES}
    if province_mode:
        # En modo provincial mandan los nombres de provincia del INE
        # (Barcelona, Alicante/Alacant, Araba/Álava...), que en varios
        # casos difieren del nombre de la comunidad.
        territory_aliases.update(PROVINCES)
    if municipalities:
        territory_aliases.update(MUNICIPALITIES)
    territory_names = "|".join(re.escape(alias) for alias in sorted(territory_aliases, key=len, reverse=True))
    territory_pattern = rf"\b(?:{territory_names})\b"
    territories = tuple(dict.fromkeys(territory_aliases[match.group()] for match in re.finditer(territory_pattern, q)))
    # En Indicadores Urbanos mandan las ciudades de CITIES: la extracción
    # de municipios solo vería la primera («ciudad de Madrid») y perdería
    # la segunda en comparaciones («y de Barcelona»).
    if municipalities and matches[0].key != "urban":
        territories = municipalities
    mentioned_territory = bool(territories)
    # Las ciudades solo son territorio válido para Indicadores Urbanos.
    # Para los demás dominios, «Barcelona» o «Sevilla» no son una
    # comunidad autónoma: se rechazan como antes, sin sustituirlas.
    city_only = {city for city in CITIES.values()} - set(REGIONS.values())
    if matches[0].key != "urban" and not province_mode and any(territory in city_only for territory in territories):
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
                           "segunda", "mano", "mensual", "mediana", "provincia", "edad", "anos",
                           "vivienda", "viviendas", "hipoteca", "hipotecas", "compraventa",
                           "compraventas", "alquiler", "alquileres", "arrendamiento",
                           "referencia", "municipio", "ciudad", "ultimo", "este", "trimestre",
                           "pasado", "pib", "capita", "armonizada", "armonizado",
                           "intertrimestral", "interanual", "crecimiento", "ocupados", "ocupadas", "activos", "activas",
                           "viajeros", "viajero", "pernoctaciones", "turistas", "turista",
                           "llegadas", "visitantes", "nacimientos", "nacimiento", "nacidos",
                           "ciudad", "urbano", "urbana",
                           *{normalize(city) for city in CITIES.values()},
                           "defunciones", "defuncion", "fallecidos", "fallecimientos",
                           "esperanza", "vida", "hoteles", "hotel", "ninas", "ninos",
                           "hogares", "proyeccion",
                           "ultimos", "meses", "mes",
                           *MONTHS}
    markers = re.findall(r"\b(?:en|de|para|con|frente a)\s+(?:(?:el|la|los|las)\s+)?"
                         r"([a-z][a-z-]*)", area_text)
    unknown_comparison = re.search(r"\bterritorio\s+(?:y|frente a|con|vs)\s+(?:de\s+)?([a-z][a-z-]*)", area_text)
    if (any(word not in allowed_complements for word in markers)
            or (unknown_comparison and unknown_comparison[1] not in allowed_complements)):
        raise Unresolved("ambiguous", "Indica España o el nombre de una comunidad autónoma.")
    territories = territories or ("España",)
    level = "city" if matches[0].key == "urban" else (
        "municipality" if municipalities else (
            "province" if province_mode else (
                "national" if territories == ("España",) else "regional"
            )
        )
    )
    years = years_mentioned
    if years and years[-1] > current_year and not forced:
        raise Unresolved("unsupported", "El periodo incluye años futuros.")
    # Series largas y rangos libres (Fase 4). Un rango con meses solo lo
    # admite el IPC mensual; el resto de dominios usa años enteros.
    parsed_range = _parse_month_range(q)
    date_range = None
    open_range = False
    if parsed_range is not None:
        if matches[0].key != "ipc":
            raise Unresolved("unsupported", "Los rangos mensuales solo están verificados para el IPC mensual.")
        date_range = (parsed_range[0], parsed_range[1])
        open_range = parsed_range[2]
        years = ()
    if len(territories) > 17 or (date_range is None and len(years) > 2):
        raise Unresolved("unsupported", "Consulta hasta diecisiete territorios y dos años.")
    if date_range is None and re.search(r"\b(?:entre|desde|de) \d{4} (?:a|hasta|y) \d{4}\b", q) and len(years) == 2:
        if years[-1] - years[0] > 4:
            raise Unresolved("unsupported", "El intervalo admite hasta cinco años.")
        years = tuple(range(years[0], years[-1] + 1))
    if date_range is None:
        open_range = len(years) == 1 and bool(re.search(r"\bdesde \d{4}\b", q))
        if open_range:
            years = tuple(range(years[0], current_year + 1))
    if re.search(r"\b(compara|comparacion|diferencia)\b", q) and len(territories) == 1 and len(years) == 1:
        raise Unresolved("ambiguous", "Indica otro año o territorio para comparar.")
    trend = re.search(r"evoluci|evolucio|histor|tendencia|compara|cambio|variacion", q)
    breakdowns = []
    if key == "ipc" and re.search(r"\balimentos?\b|bebidas no alcoholicas", q):
        breakdowns.append(Breakdown(dimension="Grupos ECOICOP ver.2",
                                    value="Alimentos y bebidas no alcohólicas"))
    if key == "ipc" and re.search(r"\b(mensual|este mes|variacion mensual|"
                                 r"respecto al mes (pasado|anterior))\b", q):
        # «Subió este mes» es la variación mensual; una mención suelta de
        # un mes («IPC noviembre») sigue siendo la variación anual del
        # último periodo publicado y la resuelve el enrutador determinista,
        # no el planificador: las frases cortas no llegan a él.
        breakdowns.append(Breakdown(dimension="Tipo de dato", value="Variación mensual"))
    if key == "epa":
        if re.search(r"\bmujeres?\b", q) and re.search(r"\b20\s*(?:a|-)\s*24\b", q):
            breakdowns = [Breakdown(dimension="Sexo", value="Mujeres"),
                          Breakdown(dimension="Edad", value="De 20 a 24 años")]
        elif re.search(r"\b(menores? de 25|paro juvenil|jovenes?)\b", q):
            if re.search(r"\b(mujeres?|hombres?)\b", q):
                raise Unresolved("unsupported", "Ese cruce de sexo y edad no está verificado para la tasa de paro.")
            breakdowns.append(Breakdown(dimension="Edad", value="Menores de 25 años"))
        elif re.search(r"\bmujeres?\b", q):
            breakdowns.append(Breakdown(dimension="Sexo", value="Mujeres"))
        elif re.search(r"\bhombres?\b", q):
            breakdowns.append(Breakdown(dimension="Sexo", value="Hombres"))
    if key == "tourism":
        if re.search(r"\bpernoctaciones\b", q):
            breakdowns.append(Breakdown(dimension="Viajeros y pernoctaciones",
                                        value="Pernoctaciones"))
    if key == "employed":
        if re.search(r"\b(menores? de 25|jovenes?|\d+ anos?|\d+\s*(?:a|-)\s*\d+\s*anos?)\b", q):
            raise Unresolved("unsupported", "Ese cruce de edad no está verificado para los ocupados.")
        if re.search(r"\bmujeres?\b", q):
            breakdowns.append(Breakdown(dimension="Sexo", value="Mujeres"))
        elif re.search(r"\bhombres?\b", q):
            breakdowns.append(Breakdown(dimension="Sexo", value="Hombres"))
    if key == "active":
        if re.search(r"\b(menores? de 25|jovenes?|\d+ anos?|\d+\s*(?:a|-)\s*\d+\s*anos?)\b", q):
            raise Unresolved("unsupported", "Ese cruce de edad no está verificado para los activos.")
        if re.search(r"\bmujeres?\b", q):
            breakdowns.append(Breakdown(dimension="Sexo", value="Mujeres"))
        elif re.search(r"\bhombres?\b", q):
            breakdowns.append(Breakdown(dimension="Sexo", value="Hombres"))
    if key in ("births", "deaths", "life_expectancy"):
        if re.search(r"\b(mujeres?|hombres?|ninas?|ninos?)\b", q):
            raise Unresolved("unsupported", "Ese cruce por sexo no está verificado para este indicador.")
    if key == "population":
        if re.search(r"\bmujeres?\b", q) and re.search(r"\b25 anos?\b", q):
            breakdowns = [Breakdown(dimension="Edad simple", value="25 años"),
                          Breakdown(dimension="Sexo", value="Mujeres")]
        elif re.search(r"\b(mujeres?|hombres?|\d+ anos?)\b",
                       re.sub(r"\bultimos? \d+ (?:an[oa]s?|mes(?:es)?)\b", " ", q)):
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
    if key == "pib":
        if re.search(r"\bper capita\b", q):
            breakdowns.append(Breakdown(dimension="Magnitud", value="Dato base"))
        else:
            # CNTR2010, tabla 67822: índices de volumen encadenado (precios
            # constantes, revisión 2024), serie ajustada de estacionalidad y
            # calendario. Sin matiz trimestral, la pregunta por el crecimiento
            # se responde con la variación interanual del último trimestre.
            base = [Breakdown(dimension="Tipo de dato",
                              value="Datos ajustados de estacionalidad y calendario"),
                    Breakdown(dimension="Agregados macroeconómicos",
                              value="Producto interior bruto a precios de mercado")]
            rate = ("Variación trimestral" if re.search(r"trimestr", q)
                    else "Variación anual")
            breakdowns.extend([*base, Breakdown(dimension="Niveles y tasas", value=rate)])
    requested_frequency = None
    if re.search(r"\b(mensual|mensuales|cada mes)\b", q):
        requested_frequency = "Mensual"
    elif re.search(r"\b(trimestral|trimestrales|cada trimestre)\b", q):
        requested_frequency = "Trimestral"
    elif re.search(r"\b(anual|anuales|cada ano)\b", q) and "variacion anual" not in q:
        requested_frequency = "Anual"
    if key == "pib" and not re.search(r"\bper capita\b", q):
        # En el PIB, «anual» o «trimestral» califican la tasa (interanual o
        # intertrimestral), no la frecuencia de publicación: el desglose ya
        # distingue la serie y la frecuencia la fija el registro.
        requested_frequency = None
    # «Últimos N meses» / «últimos N años»: el recuento es en periodos de la
    # frecuencia del dominio (12 meses = 12 periodos mensuales, 5 años de
    # paro = 5 periodos anuales). El tope del modelo es 100 periodos.
    count = 6 if trend else 1
    last_years_span = 0
    last_months = re.search(r"\bultimos? (\d{1,3}) mes(?:es)?\b", q)
    last_years = re.search(r"\bultimos? (\d{1,3}) an[oa]s?\b", q)
    if last_months:
        count = int(last_months.group(1))
        if count > 100:
            raise Unresolved("unsupported", "El límite es de 100 periodos en una sola consulta.")
        requested_frequency = "Mensual"
        years = ()
    elif last_years:
        last_years_span = int(last_years.group(1))
        count = last_years_span * PERIODS_PER_YEAR[FREQUENCY_BY_DOMAIN[key]]
        if count > 100:
            raise Unresolved("unsupported", "El límite es de 100 periodos en una sola consulta.")
        years = ()
    if is_projection(key):
        start, end = PROJECTION_RANGE[key]
        if not years:
            raise Unresolved("ambiguous", "Indica el año de la proyección (por ejemplo, 2050).")
        if years[0] < start or years[-1] > end:
            raise Unresolved(
                "unsupported",
                f"La proyección oficial del INE cubre de {start} a {end}.")
    # Tope de ventana por dominio (Fase 4, registro de capacidades).
    from .capabilities import REGISTRY
    window = REGISTRY.windows.get(key)
    if window is not None:
        if years:
            span = years[-1] - years[0]
        elif date_range is not None:
            span = int(date_range[1][:4]) - int(date_range[0][:4])
        elif last_years_span:
            span = last_years_span
        else:
            span = 0
        if span > window.max_years:
            raise Unresolved(
                "unsupported",
                f"La ventana máxima para {matches[0].label.lower()} es de {window.max_years} años.")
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
        period=PeriodSelection(years=years, count=count,
                               open_range=open_range, frequency=requested_frequency,
                               date_range=date_range),
        comparison=comparison,
        ranking=ranking,
        analyses=tuple(dict.fromkeys(analyses)),
    )
    from .capabilities import resolve_plan
    resolved = resolve_plan(plan)
    return Intent(matches[0], territories, years, plan.period.count, open_range, resolved,
                  date_range)


def intent_from_plan(plan):
    from .capabilities import resolve_plan

    resolved = resolve_plan(plan)
    recipe = next(item for item in RECIPES if item.key == plan.indicator)
    return Intent(recipe, plan.territories, plan.period.years, plan.period.count,
                  plan.period.open_range, resolved, plan.period.date_range)
