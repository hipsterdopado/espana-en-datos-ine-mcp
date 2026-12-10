from app.analysis import calculate
import pytest

from app.recipes import Unresolved, route


def rows(unit="personas"):
    return [
        {"id": "o1", "territory": "Madrid", "period": "2024-01-01", "value": 100, "unit": unit},
        {"id": "o2", "territory": "Madrid", "period": "2024-04-01", "value": 120, "unit": unit},
        {"id": "o3", "territory": "Cataluña", "period": "2024-01-01", "value": 90, "unit": unit},
        {"id": "o4", "territory": "Cataluña", "period": "2024-04-01", "value": 130, "unit": unit},
    ]


def test_analysis_engine_calculates_all_requested_operations():
    intent = route("Ranking y evolución de la población de Madrid y Cataluña en 2024 base 100")
    metrics = calculate(rows(), intent)
    kinds = {metric["kind"] for metric in metrics}
    assert {"latest", "minimum", "maximum", "mean", "difference", "relative_change",
            "base_100", "ranking", "territorial_gap"} <= kinds
    ranking = next(metric for metric in metrics if metric["kind"] == "ranking")
    assert ranking["inputs"] == ["o4", "o2"]


def test_followup_preserves_indicator_definition_and_period():
    first = route("Paro juvenil en España frente a Andalucía en 2025")
    followup = route("Ahora compáralo con Cataluña", previous_plan=first.resolved.plan)
    assert followup.resolved.plan.indicator == "epa"
    assert followup.resolved.plan.period.years == (2025,)
    assert followup.territories == ("España", "Andalucía", "Cataluña")
    assert {item.value for item in followup.resolved.plan.breakdowns} == {"Menores de 25 años"}


def test_impossible_followup_does_not_mutate_previous_plan():
    first = route("Paro juvenil en España frente a Andalucía en 2025")
    previous = first.resolved.plan
    with pytest.raises(Unresolved):
        route("Ahora solo mujeres", previous_plan=previous)
    assert previous == first.resolved.plan
