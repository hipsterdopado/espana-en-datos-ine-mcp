from datetime import UTC, datetime

import pytest

from app.recipes import Unresolved, route


@pytest.mark.parametrize("question", [
    "Población de Barcelona en 2024",
    "Tasa de paro de Andalucía y Sevilla en 2024",
    "Población de la provincia de Barcelona en 2024",
    "IPC de Gondor en 2024",
    "Predice el paro de España",
    "¿Qué pasará con el IPC mañana?",
    "¿Cuántos habitantes tiene Ronda en 2024?",
    "¿Cuántos habitantes tiene Ronda según el censo en 2024?",
    f"IPC de España en {datetime.now(UTC).year + 1}",
])
def test_no_silent_substitution(question):
    with pytest.raises(Unresolved):
        route(question)


def test_open_range_ends_in_current_year():
    year = datetime.now(UTC).year
    assert route(f"IPC de España desde {year - 6}").years == tuple(range(year - 6, year + 1))


def test_range_ends_at_last_published_observation():
    from app.ine import observations

    current_year = datetime.now(UTC).year
    intent = route(f"IPC de España desde {current_year - 1}")
    segment = {"results": [{
        "Nombre": "Nacional. Índice general. Variación anual.",
        "Unidad": {"Nombre": "Tasas"}, "Escala": {"Factor": "1E0"},
        "Data": [{"Fecha": f"{current_year - 1}-12-01T00:00:00+01:00", "Valor": 0.0}],
    }]}
    rows = observations([segment], intent, {"España": ["Nacional", "Índice general"]})
    assert rows[0]["period"] == f"{current_year - 1}-12-01"
