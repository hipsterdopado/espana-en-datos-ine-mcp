"""Fase 1 (quick wins): variación mensual del IPC, vivienda de segunda
mano, salarios de hombres y mediana, generalización de candidatos,
ranking de las 17 CCAA y metadatos (tip=AM) en la respuesta."""
import asyncio
import json

import pytest
from pydantic import ValidationError

from app import ine, main
from app.llm import _check_fidelity
from app.models import QueryPlan
from app.recipes import ALL_CCAA, Unresolved, route
from app.telegram import format_result

ALL_17 = list(ALL_CCAA)


def test_monthly_ipc_variation_resolves_and_labels():
    intent = route("¿Cuánto subió el IPC este mes?")
    assert intent.recipe.key == "ipc"
    assert intent.resolved.capability_ids == ("ipc.monthly.national",)
    assert intent.resolved.table == "79181"
    assert intent.indicator_label == "Variación mensual del IPC"
    assert intent.interpretation.startswith("Variación mensual del IPC · España")
    assert "Variación anual" not in intent.interpretation


def test_monthly_ipc_variation_regional():
    intent = route("Variación mensual del IPC de Cataluña")
    assert intent.resolved.capability_ids == ("ipc.monthly.regional",)
    assert intent.resolved.table == "79182"


def test_bare_month_stays_annual_variation():
    # «IPC noviembre» no menciona «mensual»: no se cuela como variación
    # mensual. Sin año, el mes es relleno y la pregunta equivale al último
    # IPC: el enrutador la resuelve como variación anual del último periodo
    # publicado (Fase 4), sin llamar al planificador.
    intent = route("IPC noviembre")
    assert intent.recipe.key == "ipc"
    assert intent.resolved.capability_ids == ("ipc.general.national",)
    assert all(item.value != "Variación mensual"
               for item in intent.resolved.plan.breakdowns)
    assert "Variación anual del IPC" in intent.interpretation


def test_second_hand_housing_resolves():
    intent = route("Precio de la vivienda de segunda mano en España")
    assert intent.resolved.capability_ids == ("housing.secondhand.national",)
    assert intent.resolved.table == "80270"
    assert "Vivienda segunda mano" in intent.interpretation
    regional = route("Vivienda de segunda mano en Madrid en 2025")
    assert regional.resolved.capability_ids == ("housing.secondhand.regional",)
    assert list(regional.years) == [2025]


def test_men_wages_resolve():
    intent = route("Salario medio anual de hombres en España")
    assert intent.resolved.capability_ids == ("wages.men.national",)
    assert intent.resolved.table == "28191"
    regional = route("Salario medio de hombres en Galicia")
    assert regional.resolved.capability_ids == ("wages.men.regional",)


def test_median_wages_resolve_and_label():
    intent = route("Mediana salarial en España en 2023")
    assert intent.resolved.capability_ids == ("wages.median.national",)
    assert intent.resolved.table == "28191"
    assert intent.indicator_label == "Mediana salarial anual"
    assert intent.interpretation.startswith("Mediana salarial anual · España")
    assert "Ganancia media" not in intent.interpretation


def test_food_ipc_generalized_to_all_ccaa():
    intent = route("IPC de alimentos en Cataluña")
    assert intent.resolved.capability_ids == ("ipc.food.regional",)
    assert intent.resolved.table == "79182"
    assert route("IPC de alimentos en Galicia").resolved.table == "79182"


def test_province_population_generalized():
    intent = route("Población de la provincia de Barcelona en 2024")
    assert list(intent.territories) == ["Barcelona"]
    assert intent.resolved.capability_ids == ("population.total.province",)
    assert intent.resolved.table == "59589"
    assert "provincial" in intent.interpretation


def test_province_ipc_generalized_with_ine_name():
    intent = route("IPC de la provincia de Sevilla en 2024")
    assert list(intent.territories) == ["Sevilla"]
    assert intent.resolved.capability_ids == ("ipc.general.province.annual",)
    assert intent.resolved.table == "76154"


def test_province_alias_uses_ine_display_name():
    # Alicante se llama «Alicante/Alacant» en las tablas del INE.
    intent = route("Población de la provincia de Alicante en 2024")
    assert list(intent.territories) == ["Alicante/Alacant"]
    assert intent.resolved.table == "59589"
    assert route("Población de la provincia de Vizcaya en 2024").territories == ("Bizkaia",)


def test_province_without_the_word_provincia_stays_ambiguous():
    # «Población de Barcelona» sin «provincia» es ambiguo (ciudad o
    # provincia): no se sustituye en silencio por España.
    with pytest.raises(Unresolved) as refusal:
        route("Población de Barcelona en 2024")
    assert refusal.value.status == "ambiguous"


def test_ranking_without_territories_covers_all_ccaa():
    intent = route("¿Qué comunidad tiene el paro más alto?")
    assert list(intent.territories) == ALL_17
    assert intent.resolved.plan.ranking is True
    assert intent.resolved.capability_ids == ("epa.total.regional",)
    assert intent.resolved.table == "72988"
    assert list(route("Ranking de población por comunidades").territories) == ALL_17
    assert list(route("¿Qué comunidad tiene la inflación más alta?").territories) == ALL_17
    assert list(route("¿Qué comunidad paga los salarios más altos?").territories) == ALL_17


def test_plan_accepts_seventeen_territories_and_rejects_eighteen():
    plan = QueryPlan(indicator="epa", territories=tuple(ALL_17), territorial_level="regional",
                     ranking=True)
    assert len(plan.territories) == 17
    with pytest.raises(ValidationError):
        QueryPlan(indicator="epa", territories=tuple(ALL_17) + ("Ceuta",),
                  territorial_level="regional", ranking=True)


def test_ranking_with_restricted_breakdown_stays_unsupported():
    # El paro de mujeres de 20 a 24 años solo está verificado en Andalucía:
    # un ranking de las 17 no se puede construir.
    with pytest.raises(Unresolved):
        route("Ranking del paro de mujeres de 20 a 24 años")


def test_planner_fidelity_accepts_provinces():
    plan = QueryPlan(indicator="population", territories=("Barcelona",),
                     territorial_level="province")
    _check_fidelity(plan, "Población de la provincia de Barcelona en 2024")
    with pytest.raises(ValueError):
        _check_fidelity(
            QueryPlan(indicator="population", territories=("Gondor",),
                      territorial_level="regional"),
            "Población de Gondor en 2024")


def test_source_carries_status_and_table_update():
    from test_evaluation import RECORDINGS, Replay

    intent = route("¿Cuál fue la tasa de paro en España en 2024?")
    rows, source = asyncio.run(ine.fetch(Replay(RECORDINGS["epa"]), intent, []))
    assert rows
    assert source["status"] == "Definitivo"
    assert source["table_updated"]
    result = main.build_result(intent, rows, source, [])
    assert result["source"]["status"] == "Definitivo"
    text = format_result(result)
    assert "Estado de los datos: Definitivo" in text
    assert "Tabla actualizada por el INE:" in text


def test_guards_still_reject_municipalities_predictions_and_rent():
    for question in (
        "Precio de alquiler de vivienda en España",
        "Predice el paro de España",
        "Población del municipio de Ronda en 2024",
        "¿Qué pasará con el IPC mañana?",
    ):
        with pytest.raises(Unresolved):
            route(question)
