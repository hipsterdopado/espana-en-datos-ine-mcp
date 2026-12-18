"""Fase 4: series largas y rangos libres, verificador multi-indicador y de
rankings, gráficos y CSV en Telegram, y proyecciones oficiales (PROP/PROH).
"""
import pytest

from app import ine, telegram
from app.capabilities import REGISTRY
from app.chart import render_chart
from app.main import base_change_warning
from app.models import PeriodSelection, QueryPlan
from app.recipes import Unresolved, route
from app.verifier import verify_claim, verify_multi_indicator
from evals.cases_v2 import ROUTING_CASES


def test_registry_has_41_capabilities_and_windows():
    # 75 en main (Fases 1-4) + 11 de Fase 5 (censo, viviendas y urbanos)
    # + 2 del LLM que discrimina (IPC de alimentos nacional y provincial).
    assert len(REGISTRY.capabilities) == 88
    assert {item.id for item in REGISTRY.capabilities} >= {
        "projection.total.national", "projection.total.regional",
        "households.total.national", "households.total.regional"}
    assert REGISTRY.windows["ipc"].max_years == 15
    assert 2022 in REGISTRY.windows["ipc"].base_changes
    assert REGISTRY.windows["projection"].max_years == 50


# --- Series largas y rangos libres ---------------------------------------

def test_month_range_between_months():
    intent = route("IPC de España entre marzo y junio de 2024")
    assert intent.recipe.key == "ipc"
    assert intent.date_range == ("2024-03-01", "2024-06-30")
    assert intent.years == ()


def test_single_month_range():
    intent = route("IPC de España en noviembre de 2026")
    assert intent.date_range == ("2026-11-01", "2026-11-30")


def test_month_range_across_years():
    intent = route("IPC de España de noviembre de 2023 a febrero de 2024")
    assert intent.date_range == ("2023-11-01", "2024-02-29")


def test_open_month_range():
    intent = route("IPC de España desde marzo de 2020")
    assert intent.date_range[0] == "2020-03-01"
    assert intent.open_range is True
    assert "desde marzo de 2020" in intent.interpretation


def test_last_12_months_uses_count():
    intent = route("Inflación de España en los últimos 12 meses")
    assert intent.resolved.plan.period.count == 12
    assert intent.resolved.frequency == "Mensual"


def test_last_years_scales_with_frequency():
    assert route("Tasa de paro de España en los últimos 5 años").resolved.plan.period.count == 5
    assert route("Inflación de España en los últimos 5 años").resolved.plan.period.count == 60
    assert route("Población de España en los últimos 5 años").resolved.plan.period.count == 20


def test_last_months_over_100_periods_is_rejected():
    # Regresión: «últimos N meses» con N > 100 no tenía el control que sí
    # tiene «últimos N años»; el count > 100 rompía PeriodSelection con
    # ValidationError y la API devolvía «ambiguous» con «El plan editado
    # contiene valores incompatibles» sin que el usuario editara ningún plan.
    with pytest.raises(Unresolved) as error:
        route("Inflación de España en los últimos 150 meses")
    assert error.value.status == "unsupported"
    assert "100 periodos" in str(error.value)


def test_last_100_months_is_allowed():
    assert route("Inflación de España en los últimos 100 meses").resolved.plan.period.count == 100


def test_long_open_range_for_epa():
    intent = route("Tasa de paro de España desde 2010")
    assert intent.years[0] == 2010 and intent.years[-1] == 2026
    assert intent.open_range is True


def test_window_cap_rejects_too_long_ipc_series():
    with pytest.raises(Unresolved) as error:
        route("IPC de España desde 2000")
    assert error.value.status == "unsupported"
    assert "15 años" in str(error.value)


def test_month_range_rejected_for_annual_indicator():
    with pytest.raises(Unresolved) as error:
        route("Tasa de paro de España entre marzo y junio de 2024")
    assert error.value.status == "unsupported"


def test_period_selection_rejects_bad_date_range():
    with pytest.raises(ValueError):
        PeriodSelection(date_range=("2024-06-01", "2024-03-01"))
    with pytest.raises(ValueError):
        PeriodSelection(years=(2024,), date_range=("2024-01-01", "2024-12-31"))


def test_expected_periods_for_monthly_and_quarterly_ranges():
    assert ine._expected_periods(("2024-03-01", "2024-06-30"), "Mensual") == {
        "2024-03-01", "2024-04-01", "2024-05-01", "2024-06-01"}
    assert ine._expected_periods(("2024-01-01", "2024-12-31"), "Trimestral") == {
        "2024-01-01", "2024-04-01", "2024-07-01", "2024-10-01"}
    assert ine._expected_periods(("2030-01-01", "2032-12-31"), "Anual") == {
        "2030-01-01", "2031-01-01", "2032-01-01"}


def test_base_change_warning_crosses_ipc_rebasing():
    intent = route("IPC de España desde 2016")
    warning = base_change_warning(intent)
    assert warning is not None
    assert "2017" in warning and "2022" in warning
    assert base_change_warning(route("IPC de España en 2024")) is None
    assert base_change_warning(route("Tasa de paro de España en 2024")) is None


# --- Proyecciones oficiales ----------------------------------------------

def test_projection_population_future_year():
    intent = route("¿Cuántos habitantes tendrá España en 2050 según la proyección del INE?")
    assert intent.recipe.key == "projection"
    assert intent.years == (2050,)
    assert intent.resolved.table == "36643"
    assert "Proyección oficial del INE" in intent.interpretation
    assert any("Proyección oficial del INE (2026–2076)" in item
               for item in intent.resolved.compatibility)


def test_projection_regional():
    intent = route("Proyección de población de Madrid en 2040")
    assert intent.recipe.key == "projection"
    assert intent.resolved.table == "36680"
    assert intent.territories == ("Madrid",)


def test_projection_households():
    intent = route("¿Cuántos hogares habrá en España en 2040 según la proyección del INE?")
    assert intent.recipe.key == "households"
    assert intent.resolved.table == "54562"
    assert intent.resolved.output_unit == "hogares"
    assert "2026–2041" in intent.resolved.compatibility[0]


def test_projection_without_year_is_ambiguous():
    with pytest.raises(Unresolved) as error:
        route("Proyección de población de España")
    assert error.value.status == "ambiguous"


def test_projection_beyond_horizon_is_rejected():
    with pytest.raises(Unresolved) as error:
        route("¿Cuántos habitantes tendrá España en 2100?")
    assert error.value.status == "unsupported"
    with pytest.raises(Unresolved) as error:
        route("¿Cuántos hogares habrá en España en 2050?")
    assert error.value.status == "unsupported"


def test_non_projection_future_is_still_rejected():
    with pytest.raises(Unresolved) as error:
        route("¿Cuánto subirá el IPC en 2027?")
    assert error.value.status == "unsupported"
    with pytest.raises(Unresolved) as error:
        route("¿Cuál será la tasa de paro en 2030?")
    assert error.value.status == "unsupported"


def test_projection_word_without_population_or_households_is_rejected():
    with pytest.raises(Unresolved) as error:
        route("Proyección del IPC en 2030")
    assert error.value.status == "unsupported"


# --- Verificador: rankings, comparaciones y multi-indicador --------------

RANKING_RESULT = {
    "table": [
        {"id": "o1", "territory": "Andalucía", "period": "2024-01-01", "value": 17.6, "unit": "%"},
        {"id": "o2", "territory": "Madrid", "period": "2024-01-01", "value": 9.8, "unit": "%"},
        {"id": "o3", "territory": "Cataluña", "period": "2024-01-01", "value": 10.2, "unit": "%"},
    ],
    "calculations": [],
}


def test_ranking_claim_correct_and_incorrect():
    assert verify_claim("Andalucía tiene la tasa de paro más alta", RANKING_RESULT).verdict == "correcta"
    assert verify_claim("Madrid tiene la tasa de paro más alta", RANKING_RESULT).verdict == "incorrecta"
    assert verify_claim("Madrid tiene la tasa de paro más baja", RANKING_RESULT).verdict == "correcta"


def test_comparison_claim_between_territories():
    assert verify_claim("Madrid tiene menos paro que Cataluña", RANKING_RESULT).verdict == "correcta"
    assert verify_claim("Madrid tiene más paro que Cataluña", RANKING_RESULT).verdict == "incorrecta"
    assert verify_claim("Cataluña tiene más paro que Madrid", RANKING_RESULT).verdict == "correcta"


def test_ranking_without_two_territories_is_not_verifiable():
    single = {"table": [RANKING_RESULT["table"][0]], "calculations": []}
    verdict = verify_claim("Andalucía tiene la tasa de paro más alta", single)
    assert verdict.verdict == "no_verificable"
    assert "al menos dos territorios" in verdict.explanation


def test_multi_indicator_verdicts():
    ipc = {"table": [{"id": "o1", "territory": "España", "period": "2024-01-01",
                      "value": 3.2, "unit": "%"}], "calculations": []}
    epa = {"table": [{"id": "o2", "territory": "España", "period": "2024-01-01",
                      "value": 11.3, "unit": "%"}], "calculations": []}
    claim = "La inflación fue del 3,2 % en 2024 y el paro del 11,3 %"
    verdict = verify_multi_indicator(claim, [ipc, epa])
    assert verdict.verdict == "correcta"
    assert verdict.observation_ids == ("o1", "o2")
    wrong = verify_multi_indicator("La inflación fue del 3,2 % en 2024 y el paro del 20 %",
                                   [ipc, epa])
    assert wrong.verdict == "incorrecta"
    assert verify_multi_indicator("La inflación subió mucho", [ipc, epa]).verdict == "no_verificable"


def test_multi_indicator_swapped_figures_are_incorrect():
    # Regresión: cada cifra se verifica contra su propio indicador. Antes,
    # las cifras se comparaban con el valor más cercano de cualquier
    # indicador y la afirmación con las cifras cruzadas salía correcta.
    ipc = {"table": [{"id": "o1", "territory": "España", "period": "2024-01-01",
                      "value": 3.2, "unit": "%"}], "calculations": []}
    epa = {"table": [{"id": "o2", "territory": "España", "period": "2024-01-01",
                      "value": 11.3, "unit": "%"}], "calculations": []}
    swapped = verify_multi_indicator("La inflación fue del 11,3 % y el paro del 3,2 %",
                                     [ipc, epa])
    assert swapped.verdict == "incorrecta"
    # La cifra antes de la palabra clave también se asigna a su indicador.
    swapped_before = verify_multi_indicator("El 11,3 % de inflación y el 3,2 % de paro",
                                            [ipc, epa])
    assert swapped_before.verdict == "incorrecta"
    # Sin un resultado por indicador no se verifica contra el otro.
    assert verify_multi_indicator("La inflación fue del 11,3 % y el paro del 3,2 %",
                                  [ipc]).verdict == "no_verificable"


# --- Gráficos y CSV en Telegram ------------------------------------------

def test_render_chart_returns_png_bytes():
    result = {"interpretation": "Variación anual del IPC · España · 2024",
              "chart": {"type": "line", "title": "Variación anual del IPC"},
              "series": [{"name": "España", "points": [
                  {"period": "2024-01-01", "value": 3.2, "unit": "%"},
                  {"period": "2024-02-01", "value": 3.4, "unit": "%"}]}]}
    image = render_chart(result)
    assert image.startswith(b"\x89PNG")
    assert len(image) > 1000


def test_render_chart_bar_for_single_period():
    result = {"interpretation": "", "chart": {"type": "bar", "title": "Tasa de paro"},
              "series": [{"name": "Madrid", "points": [
                  {"period": "2024-01-01", "value": 9.8, "unit": "%"}]},
                  {"name": "Cataluña", "points": [
                  {"period": "2024-01-01", "value": 10.2, "unit": "%"}]}]}
    assert render_chart(result).startswith(b"\x89PNG")


def test_render_chart_without_series_returns_none():
    assert render_chart({"series": [], "chart": {"type": "line"}}) is None


def test_build_csv_matches_web_format():
    result = {"table": [
        {"territory": "España", "period": "2024-01-01", "value": 3.2, "unit": "%", "status": "Definitivo"},
        {"territory": "España", "period": "2024-02-01", "value": 3.4, "unit": "%", "status": None}]}
    csv = telegram.build_csv(result)
    assert csv.startswith("\ufeff\"Territorio\",\"Periodo\",\"Valor\",\"Unidad\",\"Estado\"\r\n")
    assert '"España","2024-01-01","3.2","%","Definitivo"\r\n' in csv
    assert csv.endswith('"España","2024-02-01","3.4","%",""\r\n')


def test_build_csv_keeps_negative_numbers_numeric():
    # Regresión: el CSV anteponía ' a cualquier campo que empezara por -,
    # así que -0,5 salía como '-0.5 y Excel lo trataba como texto. La
    # protección anti-fórmulas solo se aplica a los campos de texto, como
    # en la exportación de la web.
    result = {"table": [
        {"territory": "España", "period": "2024-01-01", "value": -0.5, "unit": "%",
         "status": "Definitivo"},
        {"territory": "=España", "period": "2024-02-01", "value": 3.2, "unit": "%",
         "status": "Definitivo"}]}
    csv = telegram.build_csv(result)
    assert '"España","2024-01-01","-0.5","%","Definitivo"\r\n' in csv
    assert "'-0.5" not in csv
    assert '"\'=España","2024-02-01","3.2","%","Definitivo"\r\n' in csv


def test_format_result_keeps_projection_warning():
    result = {"status": "ok", "answer": "España: 54 558 627,78 personas (2050-01-01).",
              "interpretation": "Población residente proyectada · España · 2050 · Proyección oficial del INE (no un dato observado)",
              "series": [], "warnings": ["Proyección oficial del INE (2026–2076): cifra proyectada, no un dato observado."],
              "source": {"url": "https://www.ine.es/jaxiT3/Tabla.htm?t=36643"}}
    text = telegram.format_result(result)
    assert "Proyección oficial del INE" in text
    assert "Fuente oficial: https://www.ine.es/jaxiT3/Tabla.htm?t=36643" in text


def test_future_routing_cases_cover_projections():
    ids = {case["id"] for case in ROUTING_CASES}
    assert "projection-future" in ids and "households-future" in ids
