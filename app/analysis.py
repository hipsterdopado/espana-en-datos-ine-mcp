from decimal import Decimal


def _metric(kind, label, inputs, value=None, unit=None, period=None):
    result = {"id": f"c-{kind}-{'-'.join(inputs)}", "kind": kind, "label": label, "inputs": inputs}
    if value is not None:
        result["value"] = float(value)
    if unit is not None:
        result["unit"] = unit
    if period is not None:
        result["period"] = period
    return result


def calculate(rows, intent):
    result = []
    requested = set(intent.resolved.plan.analyses) if intent.resolved else set()
    for territory in intent.territories:
        group = [row for row in rows if row["territory"] == territory]
        if not group:
            continue
        last = group[-1]
        if "latest" in requested:
            result.append(_metric("latest", f"Último valor · {territory}", [last["id"]],
                                  Decimal(str(last["value"])), last["unit"], last["period"]))
        values = [Decimal(str(row["value"])) for row in group]
        if "minimum" in requested:
            row = group[values.index(min(values))]
            result.append(_metric("minimum", f"Mínimo · {territory}", [row["id"]],
                                  Decimal(str(row["value"])), row["unit"], row["period"]))
        if "maximum" in requested:
            row = group[values.index(max(values))]
            result.append(_metric("maximum", f"Máximo · {territory}", [row["id"]],
                                  Decimal(str(row["value"])), row["unit"], row["period"]))
        if "mean" in requested:
            mean = sum(values) / len(values)
            result.append(_metric("mean", f"Media aritmética de las observaciones · {territory}",
                                  [row["id"] for row in group], round(mean, 4), last["unit"]))
        if len(group) >= 2:
            first = group[0]
            a, b = values[0], values[-1]
            difference = b - a
            difference_kind = "percentage_points" if last["unit"] == "%" else "absolute_change"
            if difference_kind in requested:
                result.append(_metric("difference", f"Cambio del primer al último dato · {territory}",
                                      [first["id"], last["id"]], difference,
                                      "p. p." if last["unit"] == "%" else last["unit"]))
            if "percentage_change" in requested and a != 0 and last["unit"] != "%":
                result.append(_metric("relative_change", f"Cambio relativo · {territory}",
                                      [first["id"], last["id"]], round(difference / a * 100, 4), "%"))
            if "base_100" in requested and a != 0:
                for row, value in zip(group, values, strict=True):
                    result.append(_metric("base_100", f"Índice base 100 · {territory} · {row['period']}",
                                          [first["id"], row["id"]], round(value / a * 100, 4),
                                          "base 100", row["period"]))
    period_sets = [{row["period"] for row in rows if row["territory"] == territory}
                   for territory in intent.territories]
    common = set.intersection(*period_sets) if period_sets else set()
    if len(period_sets) > 1 and common:
        latest = [row for row in rows if row["period"] == max(common)]
        ordered = sorted(latest, key=lambda row: -row["value"])
        if "ranking" in requested:
            result.append(_metric("ranking", "Orden territorial en el último periodo común",
                                  [row["id"] for row in ordered], period=max(common)))
        high, low = ordered[0], ordered[-1]
        gap = Decimal(str(high["value"])) - Decimal(str(low["value"]))
        result.append(_metric("territorial_gap", f'Diferencia · {high["territory"]} / {low["territory"]}',
                              [high["id"], low["id"]], gap,
                              "p. p." if high["unit"] == "%" else high["unit"]))
    return result
