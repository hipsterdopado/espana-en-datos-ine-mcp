"""Deterministic planner evaluation with more than 200 explicit generated cases."""
from datetime import UTC, datetime

from app.recipes import MUNICIPALITIES


TERRITORIES = (
    ("España", "España"), ("Andalucía", "Andalucía"), ("Aragón", "Aragón"),
    ("Asturias", "Asturias"), ("Baleares", "Balears, Illes"), ("Canarias", "Canarias"),
    ("Cantabria", "Cantabria"), ("Castilla y León", "Castilla y León"),
    ("Castilla-La Mancha", "Castilla-La Mancha"), ("Cataluña", "Cataluña"),
    ("Comunidad Valenciana", "Comunitat Valenciana"), ("Extremadura", "Extremadura"),
    ("Galicia", "Galicia"), ("Madrid", "Madrid"), ("Murcia", "Murcia"),
    ("Navarra", "Navarra"), ("País Vasco", "País Vasco"), ("La Rioja", "La Rioja"),
)

TEMPLATES = {
    "ipc": ("IPC de {territory} en {year}", "Inflación de {territory} en {year}"),
    "epa": ("Tasa de paro de {territory} en {year}", "Desempleo de {territory} en {year}"),
    "population": ("Población de {territory} en {year}", "Habitantes de {territory} en {year}"),
    "housing": ("IPV de {territory} en {year}", "Precio de vivienda de {territory} en {year}"),
    "wages": ("Salario medio anual de {territory} en {year}", "Sueldo medio anual de {territory} en {year}"),
    # Fase 2: el alquiler, las hipotecas y las compraventas cubren España y
    # todas las comunidades; el IRAV es solo nacional y no entra aquí.
    "rent": ("Alquiler de {territory} en {year}", "Variación anual del alquiler de {territory} en {year}"),
    "mortgages": ("Hipotecas de {territory} en {year}", "Hipotecas constituidas en {territory} en {year}"),
    "sales": ("Compraventa de viviendas de {territory} en {year}", "Viviendas vendidas en {territory} en {year}"),
    "pib": ("PIB per cápita de {territory} en {year}", "PIB per cápita anual de {territory} en {year}"),
    "ipca": ("IPCA de {territory} en {year}", "Inflación armonizada de {territory} en {year}"),
    # El censo tiene datos anuales 2021-2026; las viviendas del censo solo
    # 2011, así que no entran en esta matriz de años 2024/2025.
    "census": ("Población de {territory} según el censo en {year}",
               "Habitantes de {territory} según el censo en {year}"),
}

# Territorios con cobertura verificada por dominio; por defecto, todos.
DOMAIN_TERRITORIES = {
    "ipca": (("España", "España"),),  # El IPCA del INE es solo nacional.

}

FUTURE = datetime.now(UTC).year + 1

ROUTING_CASES = tuple(
    {"id": f"{domain}-{index}-{variant}", "question": template.format(territory=alias, year=year),
     "domain": domain, "territory": canonical, "year": year}
    for domain, templates in TEMPLATES.items()
    for index, (alias, canonical) in enumerate(DOMAIN_TERRITORIES.get(domain, TERRITORIES))
    for variant, (template, year) in enumerate(zip(templates, (2024, 2025), strict=True))
) + (
    # Fase 4: años futuros con población u hogares son proyecciones oficiales.
    {"id": "projection-future", "question": f"Población de España en {FUTURE}",
     "domain": "projection", "territory": "España", "year": FUTURE},
    {"id": "households-future", "question": "Hogares de España en 2030",
     "domain": "households", "territory": "España", "year": 2030},
)

GUARD_CASES = tuple(
    {"id": f"prediction-{index}", "question": f"Predice {word} de España", "status": "unsupported"}
    for index, word in enumerate(("el IPC", "el paro", "la población", "la vivienda", "el salario",
                                  "el PIB", "el IPCA"))
) + tuple(
    # Fase 4: un año futuro con población ya no es una predicción libre, sino
    # la proyección oficial del INE. Los demás indicadores siguen sin futuro.
    {"id": f"future-{index}", "question": template.format(territory="España", year=FUTURE),
     "status": "unsupported"}
    for index, template in enumerate(template[0] for domain, template in TEMPLATES.items()
                                     if domain != "population")
) + tuple(
    {"id": f"unknown-{index}", "question": f"{word} de Gondor en 2024", "status": "ambiguous"}
    for index, word in enumerate(("IPC", "Paro", "Población", "Vivienda", "Salario",
                                  "Alquiler", "Hipotecas", "Compraventa", "PIB", "IPCA"))
) + tuple(
    {"id": f"municipality-{index}", "question": f"Población del municipio de {alias} en 2024",
     "status": "unsupported"}
    # Madrid y Murcia son municipios verificados desde la Fase 2 y resuelven;
    # el resto de comunidades no son municipios y se siguen rechazando.
    for index, (alias, canonical) in enumerate(
        (item for item in TERRITORIES if item[1] not in MUNICIPALITIES.values()))
)

assert len(ROUTING_CASES) + len(GUARD_CASES) >= 200
