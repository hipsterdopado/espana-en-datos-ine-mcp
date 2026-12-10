import pytest

from app.recipes import Unresolved, route
from evals.cases_v2 import GUARD_CASES, ROUTING_CASES


@pytest.mark.parametrize("case", ROUTING_CASES, ids=lambda case: case["id"])
def test_v2_routing_matrix(case):
    intent = route(case["question"])
    assert intent.recipe.key == case["domain"]
    assert intent.territories == (case["territory"],)
    assert intent.years == (case["year"],)
    assert intent.resolved is not None


@pytest.mark.parametrize("case", GUARD_CASES, ids=lambda case: case["id"])
def test_v2_guardrail_matrix(case):
    with pytest.raises(Unresolved) as error:
        route(case["question"])
    assert error.value.status == case["status"]
