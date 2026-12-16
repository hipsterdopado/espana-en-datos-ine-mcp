"""Gráfico PNG para Telegram (Fase 4).

El mismo gráfico que la web dibuja en el navegador (``result["chart"]``),
renderizado en el servidor con matplotlib (backend Agg, sin display) para
enviarlo como foto por Telegram. Sin matplotlib instalado, devuelve None y
el bot sigue respondiendo solo con texto.
"""

import io
import logging

LOGGER = logging.getLogger(__name__)


def _short_period(period):
    if len(period) == 4:
        return period
    if len(period) >= 7:
        return period[:7]
    return period


def render_chart(result):
    """PNG del gráfico del resultado o None si no hay serie que dibujar."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.ticker import FuncFormatter
    except Exception:
        LOGGER.warning("Gráfico no disponible: matplotlib no instalado.")
        return None
    series = result.get("series") or []
    chart = result.get("chart") or {}
    title = chart.get("title") or "España en datos"
    if "Proyección oficial" in (result.get("interpretation") or ""):
        title += " (proyección oficial del INE)"
    usable = [item for item in series if len(item.get("points") or []) >= 1]
    if not usable:
        return None
    multi_point = any(len(item["points"]) > 1 for item in usable)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    colors = ["#1f4e79", "#c0504d", "#4f81bd", "#8064a2"]
    if chart.get("type") == "bar" or not multi_point:
        names, values, units = [], [], []
        for item in usable:
            point = max(item["points"], key=lambda p: p["period"])
            names.append(item["name"])
            values.append(point["value"])
            units.append(point["unit"])
        bars = ax.bar(names, values, color=colors[:len(names)])
        ax.bar_label(bars, fmt=lambda value: f"{value:,.2f}".replace(",", " ").replace(".", ",").rstrip("0").rstrip(","))
        ax.set_ylabel(units[0] if len(set(units)) == 1 else "")
    else:
        for index, item in enumerate(usable):
            points = sorted(item["points"], key=lambda p: p["period"])
            ax.plot([_short_period(p["period"]) for p in points],
                    [p["value"] for p in points],
                    marker="o", markersize=3, linewidth=1.8,
                    color=colors[index % len(colors)], label=item["name"])
        ax.legend(frameon=False, fontsize=9)
        ax.tick_params(axis="x", labelrotation=35, labelsize=8)
        ax.set_ylabel(points[0]["unit"] if points else "")
    ax.set_title(title, fontsize=12, loc="left")
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    ax.spines[["top", "right"]].set_visible(False)
    ax.yaxis.set_major_formatter(FuncFormatter(
        lambda value, _pos: f"{value:,.2f}".replace(",", " ").replace(".", ",").rstrip("0").rstrip(",")))
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png")
    plt.close(fig)
    return buffer.getvalue()
