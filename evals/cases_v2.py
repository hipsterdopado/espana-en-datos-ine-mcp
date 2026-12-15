"""Deterministic planner evaluation with more than 200 explicit generated cases."""
from datetime import UTC, datetime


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
    "pib": ("PIB per cápita de {territory} en {year}", "PIB per cápita anual de {territory} en {year}"),
    "ipca": ("IPCA de {territory} en {year}", "Inflación armonizada de {territory} en {year}"),
}

# Territorios con cobertura verificada por dominio; por defecto, todos.
DOMAIN_TERRITORIES = {
    "ipca": (("España", "España"),),  # El IPCA del INE es solo nacional.
}

ROUTING_CASES = tuple(
    {"id": f"{domain}-{index}-{variant}", "question": template.format(territory=alias, year=year),
     "domain": domain, "territory": canonical, "year": year}
    for domain, templates in TEMPLATES.items()
    for index, (alias, canonical) in enumerate(DOMAIN_TERRITORIES.get(domain, TERRITORIES))
    for variant, (template, year) in enumerate(zip(templates, (2024, 2025), strict=True))
)

FUTURE = datetime.now(UTC).year + 1
GUARD_CASES = tuple(
    {"id": f"prediction-{index}", "question": f"Predice {word} de España", "status": "unsupported"}
    for index, word in enumerate(("el IPC", "el paro", "la población", "la vivienda", "el salario",
                                  "el PIB", "el IPCA"))
) + tuple(
    {"id": f"future-{index}", "question": template.format(territory="España", year=FUTURE),
     "status": "unsupported"}
    for index, template in enumerate(template[0] for template in TEMPLATES.values())
) + tuple(
    {"id": f"unknown-{index}", "question": f"{word} de Gondor en 2024", "status": "ambiguous"}
    for index, word in enumerate(("IPC", "Paro", "Población", "Vivienda", "Salario", "PIB", "IPCA"))
) + tuple(
    {"id": f"municipality-{index}", "question": f"Población del municipio de {alias} en 2024",
     "status": "unsupported"}
    for index, (alias, _) in enumerate(TERRITORIES)
)

assert len(ROUTING_CASES) + len(GUARD_CASES) >= 200
