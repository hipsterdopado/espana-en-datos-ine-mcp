from app.verifier import verify_claim


RESULT = {
    "table": [
        {"id": "o1", "territory": "España", "period": "2025-01-01", "value": 10.0, "unit": "%"},
        {"id": "o2", "territory": "España", "period": "2026-01-01", "value": 12.0, "unit": "%"},
    ],
    "calculations": [
        {"id": "c1", "kind": "difference", "value": 2.0, "unit": "p. p.", "inputs": ["o1", "o2"]},
    ],
}


def test_correct_claim_uses_observation():
    verdict = verify_claim("La tasa fue del 12 % en 2026", RESULT)
    assert verdict.verdict == "correcta"
    assert verdict.observation_ids == ("o2",)


def test_percentage_points_are_not_confused_with_percentages():
    verdict = verify_claim("La tasa aumentó 2 puntos porcentuales", RESULT)
    assert verdict.verdict == "correcta"
    assert verdict.calculation_ids == ("c1",)


def test_incorrect_and_imprecise_claims_are_distinguished():
    assert verify_claim("La tasa fue del 20 % en 2026", RESULT).verdict == "incorrecta"
    assert verify_claim("La tasa fue del 12,4 % en 2026", RESULT).verdict == "imprecisa"


def test_claim_without_number_is_not_verifiable():
    assert verify_claim("La tasa aumentó mucho", RESULT).verdict == "no_verificable"
