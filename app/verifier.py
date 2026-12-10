import re
from decimal import Decimal, InvalidOperation

from .models import ClaimVerdict, Verdict
from .recipes import normalize


ABSOLUTE_TOLERANCE = Decimal("0.05")
RELATIVE_TOLERANCE = Decimal("0.005")


def _numbers(text):
    values = []
    for raw in re.findall(r"(?<!\d)-?\d+(?:[.,]\d+)?", text):
        try:
            values.append(Decimal(raw.replace(",", ".")))
        except InvalidOperation:
            continue
    return values


def verify_claim(claim, result):
    numbers = _numbers(claim)
    years = {Decimal(year) for year in re.findall(r"\b(?:19|20)\d{2}\b", claim)}
    claimed = [value for value in numbers if value not in years]
    if not claimed:
        return ClaimVerdict(claim=claim, verdict=Verdict.NOT_VERIFIABLE,
                            explanation="La afirmación no contiene una cifra verificable.")
    text = normalize(claim)
    wants_points = "puntos porcentuales" in text or "p. p." in claim.casefold()
    wants_percent = "%" in claim or "por ciento" in text
    candidates = []
    for row in result.get("table", []):
        if wants_points:
            continue
        if wants_percent and row.get("unit") != "%":
            continue
        if not wants_percent and row.get("unit") == "%" and "%" not in claim:
            continue
        if years and Decimal(str(row.get("period", "")[:4])) not in years:
            continue
        candidates.append((Decimal(str(row["value"])), (row["id"],), ()))
    for metric in result.get("calculations", []):
        if "value" not in metric:
            continue
        if wants_points and metric.get("unit") != "p. p.":
            continue
        if wants_percent and not wants_points and metric.get("unit") != "%":
            continue
        candidates.append((Decimal(str(metric["value"])), tuple(metric.get("inputs", ())),
                           (metric.get("id", ""),)))
    if not candidates:
        return ClaimVerdict(claim=claim, verdict=Verdict.NOT_VERIFIABLE,
                            explanation="La unidad, el periodo o el cálculo no coincide con los datos recuperados.")
    target = claimed[-1]
    best = min(candidates, key=lambda item: abs(item[0] - target))
    difference = abs(best[0] - target)
    tolerance = max(ABSOLUTE_TOLERANCE, abs(best[0]) * RELATIVE_TOLERANCE)
    evidence = tuple(item for item in best[1] if item)
    calculations = tuple(item for item in best[2] if item)
    if difference <= tolerance:
        verdict = Verdict.CORRECT
        explanation = "La cifra coincide con la observación o el cálculo validado dentro de la tolerancia de redondeo."
    elif difference <= max(Decimal("0.5"), tolerance * 2):
        verdict = Verdict.IMPRECISE
        explanation = "La cifra está próxima, pero excede la tolerancia documentada de redondeo."
    else:
        verdict = Verdict.INCORRECT
        explanation = "La cifra no coincide con la observación o el cálculo validado más cercano."
    return ClaimVerdict(claim=claim, verdict=verdict, explanation=explanation,
                        observation_ids=evidence, calculation_ids=calculations)
