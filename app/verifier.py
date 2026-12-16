import re
from decimal import Decimal, InvalidOperation

from .models import ClaimVerdict, Verdict
from .recipes import RECIPES, normalize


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


def _territories_in(text, available):
    """Territorios de la tabla mencionados en el texto, en orden de aparición."""
    normalized = normalize(text)
    found = []
    for territory in available:
        words = [word for word in re.split(r"\W+", normalize(territory)) if word]
        pattern = r"\b" + r"\W+".join(re.escape(word) for word in words) + r"\b"
        match = re.search(pattern, normalized)
        if match:
            found.append((match.start(), territory))
    return [territory for _, territory in sorted(found)]


def _latest_common_table(result):
    """Último periodo común: {territorio: (id, valor)} o {} si no hay."""
    rows = result.get("table", [])
    territories = sorted({row["territory"] for row in rows})
    if len(territories) < 2:
        return {}
    period_sets = [{row["period"] for row in rows if row["territory"] == territory}
                   for territory in territories]
    common = set.intersection(*period_sets)
    if not common:
        return {}
    latest = max(common)
    return {row["territory"]: (row["id"], Decimal(str(row["value"])))
            for row in rows if row["period"] == latest}


def _verify_ranking_or_comparison(claim, result):
    """Verifica «X tiene el paro más alto» o «X tiene más paro que Y».

    Usa el último periodo común de la tabla, sin cifras en la afirmación.
    Devuelve None si la afirmación no es un ranking ni una comparación.
    """
    latest = _latest_common_table(result)
    if not latest:
        return None
    text = normalize(claim)
    mentioned = _territories_in(claim, list(latest))
    observation_ids = tuple(value[0] for value in latest.values())
    if len(mentioned) == 1:
        territory = mentioned[0]
        wants_high = re.search(r"\b(mas alt[oa]|mayor|primer[oa])\b", text)
        wants_low = re.search(r"\b(mas baj[oa]|menor|ultim[oa])\b", text)
        if not wants_high and not wants_low:
            return None
        ordered = sorted(latest.items(), key=lambda item: item[1][1])
        extreme, label = (ordered[-1][0], "más alto") if wants_high else (ordered[0][0], "más bajo")
        if territory == extreme:
            return ClaimVerdict(
                claim=claim, verdict=Verdict.CORRECT,
                explanation=(f"En el último periodo común, {territory} tiene el valor {label} "
                             "entre los territorios comparados."),
                observation_ids=observation_ids)
        return ClaimVerdict(
            claim=claim, verdict=Verdict.INCORRECT,
            explanation=(f"En el último periodo común, el valor {label} es el de {extreme}, "
                         f"no el de {territory}."),
            observation_ids=observation_ids)
    if len(mentioned) == 2:
        first, second = mentioned
        comparative = re.search(
            r"\b(mas|menos|mayor|menor|superior|inferior|por encima|por debajo)\b", text)
        if not comparative:
            return None
        word = comparative.group(1)
        first_value, second_value = latest[first][1], latest[second][1]
        if word in ("mas", "mayor", "superior", "por encima"):
            holds = first_value > second_value
            relation = "mayor que"
        else:
            holds = first_value < second_value
            relation = "menor que"
        return ClaimVerdict(
            claim=claim,
            verdict=Verdict.CORRECT if holds else Verdict.INCORRECT,
            explanation=(f"En el último periodo común, {first} ({first_value}) "
                         f"{'es' if holds else 'no es'} {relation} {second} ({second_value})."),
            observation_ids=observation_ids)
    return None


def verify_claim(claim, result):
    numbers = _numbers(claim)
    years = {Decimal(year) for year in re.findall(r"\b(?:19|20)\d{2}\b", claim)}
    claimed = [value for value in numbers if value not in years]
    if not claimed:
        ranked = _verify_ranking_or_comparison(claim, result)
        if ranked is not None:
            return ranked
        if re.search(r"\b(mas alt[oa]|mas baj[oa]|mayor|menor|primer[oa]|ultim[oa])\b",
                     normalize(claim)):
            return ClaimVerdict(
                claim=claim, verdict=Verdict.NOT_VERIFIABLE,
                explanation="Un ranking necesita comparar al menos dos territorios y "
                            "la consulta solo cubre uno.")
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


def _numbers_with_positions(text):
    values = []
    for match in re.finditer(r"(?<!\d)-?\d+(?:[.,]\d+)?", text):
        try:
            values.append((Decimal(match.group().replace(",", ".")), match.start(), match.end()))
        except InvalidOperation:
            continue
    return values


def _keyword_positions(text, key):
    """Posiciones (inicio, fin) de las palabras clave de un indicador en el texto."""
    recipe = next(item for item in RECIPES if item.key == key)
    return [(match.start(), match.end())
            for match in re.finditer(rf"\b(?:{normalize(recipe.words)})\b", text)]


def _assign_indicator(number_start, number_end, positions_by_key):
    """Indicador al que pertenece una cifra: el de la palabra clave más cercana.

    La distancia se mide desde la palabra clave hasta la cifra; en caso de
    empate gana la palabra clave que precede a la cifra. Así una cifra
    pegada a «inflación» nunca se verifica contra el paro, aunque su valor
    coincida con el de ese otro indicador.
    """
    best_key, best_distance, best_preceding = None, None, False
    for key, positions in positions_by_key.items():
        for start, end in positions:
            if end <= number_start:
                distance, preceding = number_start - end, True
            elif start >= number_end:
                distance, preceding = start - number_end, False
            else:
                distance, preceding = 0, True
            if (best_distance is None or distance < best_distance
                    or (distance == best_distance and preceding and not best_preceding)):
                best_key, best_distance, best_preceding = key, distance, preceding
    return best_key


def _candidates_for(result):
    candidates = []
    for row in result.get("table", []):
        candidates.append((Decimal(str(row["value"])), (row["id"],), ()))
    for metric in result.get("calculations", []):
        if "value" not in metric:
            continue
        candidates.append((Decimal(str(metric["value"])), tuple(metric.get("inputs", ())),
                           (metric.get("id", ""),)))
    return candidates


def verify_multi_indicator(claim, results):
    """Verifica una afirmación con cifras de varios indicadores a la vez.

    Cada cifra se verifica solo contra su propio indicador: la cifra se
    asigna al indicador cuya palabra clave («inflación», «paro»...) tiene
    más cerca en la afirmación, y se compara únicamente con las
    observaciones y cálculos del resultado de ese indicador. El veredicto
    es correcta solo si todas coinciden; incorrecta si alguna se aleja más
    del doble de la tolerancia de su valor más cercano dentro de su
    indicador.

    Contrato con el llamador: ``results[i]`` es el resultado del indicador
    ``detect_indicators(claim)[i]`` (mismo orden en el que /api/verify los
    construye); si no hay un resultado por indicador, la afirmación no es
    verificable en vez de compararse contra el indicador equivocado.
    """
    normalized = normalize(claim)
    years = {Decimal(year) for year in re.findall(r"\b(?:19|20)\d{2}\b", claim)}
    claimed = [(value, start, end) for value, start, end
               in _numbers_with_positions(normalized) if value not in years]
    if not claimed:
        return ClaimVerdict(claim=claim, verdict=Verdict.NOT_VERIFIABLE,
                            explanation="La afirmación no contiene una cifra verificable.")
    indicators = detect_indicators(claim)
    if len(indicators) < 2 or len(results) != len(indicators):
        return ClaimVerdict(
            claim=claim, verdict=Verdict.NOT_VERIFIABLE,
            explanation="La afirmación mezcla varios indicadores y no hay un resultado "
                        "por indicador con el que verificar cada cifra.")
    positions_by_key = {key: _keyword_positions(normalized, key) for key in indicators}
    if any(not positions for positions in positions_by_key.values()):
        return ClaimVerdict(claim=claim, verdict=Verdict.NOT_VERIFIABLE,
                            explanation="No se ha localizado en la afirmación la palabra "
                                        "clave de cada indicador.")
    candidates_by_key = {key: _candidates_for(result)
                         for key, result in zip(indicators, results)}
    observation_ids, calculation_ids, verdicts = [], [], []
    for target, start, end in claimed:
        key = _assign_indicator(start, end, positions_by_key)
        candidates = candidates_by_key[key]
        if not candidates:
            return ClaimVerdict(
                claim=claim, verdict=Verdict.NOT_VERIFIABLE,
                explanation="No hay datos recuperados con los que comparar una de las cifras.")
        best = min(candidates, key=lambda item: abs(item[0] - target))
        difference = abs(best[0] - target)
        tolerance = max(ABSOLUTE_TOLERANCE, abs(best[0]) * RELATIVE_TOLERANCE)
        observation_ids.extend(item for item in best[1] if item)
        calculation_ids.extend(item for item in best[2] if item)
        if difference <= tolerance:
            verdicts.append(Verdict.CORRECT)
        elif difference <= max(Decimal("0.5"), tolerance * 2):
            verdicts.append(Verdict.IMPRECISE)
        else:
            verdicts.append(Verdict.INCORRECT)
    if all(item == Verdict.CORRECT for item in verdicts):
        verdict = Verdict.CORRECT
        explanation = "Todas las cifras coinciden con los datos oficiales de su indicador dentro de la tolerancia de redondeo."
    elif any(item == Verdict.INCORRECT for item in verdicts):
        verdict = Verdict.INCORRECT
        explanation = "Al menos una cifra no coincide con los datos oficiales de su indicador."
    else:
        verdict = Verdict.IMPRECISE
        explanation = "Alguna cifra está próxima, pero excede la tolerancia documentada de redondeo."
    return ClaimVerdict(claim=claim, verdict=verdict, explanation=explanation,
                        observation_ids=tuple(dict.fromkeys(observation_ids)),
                        calculation_ids=tuple(dict.fromkeys(calculation_ids)))


def detect_indicators(text):
    """Claves de indicador mencionadas en el texto (puede haber varias)."""
    q = normalize(text)
    return [recipe.key for recipe in RECIPES
            if re.search(rf"\b(?:{normalize(recipe.words)})\b", q)]
