"""The figures of the deliverables, drawn from committed records (phases 108 and 115).

One chart style for the whole project: an accent colour for the data the figure is about,
ink colours for text, a recessive axis, and no decoration. A figure carries no title and
takes every label from the caller, so the same function draws the Spanish and the English
version; the caption lives in the document.
"""

import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

import matplotlib

matplotlib.use("Agg")  # draw to files; no display is needed or assumed

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.axes import Axes  # noqa: E402

ACCENT: Final[str] = "#B95319"
# The second series colour, checked against ACCENT on BACKGROUND for lightness, chroma,
# colour-blind separation and contrast. A third series has no validated colour: refused.
SECOND: Final[str] = "#257DE0"
TITLE_INK: Final[str] = "#162B43"
TEXT_INK: Final[str] = "#2C3E50"
AXIS_INK: Final[str] = "#64748B"
GRID_INK: Final[str] = "#E2E8F0"
BACKGROUND: Final[str] = "#FAFAFA"
SERIES: Final[tuple[str, ...]] = (ACCENT, SECOND)
UNIT_TICKS: Final[tuple[float, ...]] = (0.0, 0.25, 0.5, 0.75, 1.0)

_BAR_THICKNESS: Final[float] = 0.42  # of the row's height: the rest is air


def plot_name_funnel(counts: Mapping[str, int], dest: Path) -> Path:
    """Draw facility rows, distinct raw names and distinct normalized names as bars.

    Horizontal bars in the order given, each labelled with its name on the left and its
    value at the tip. The bars share one baseline and one colour: they are one series.

    Args:
        counts: Label of each bar and its value, in the order to draw them.
        dest: The PNG file to write.

    Returns:
        The path written.

    Raises:
        ValueError: if ``counts`` is empty or holds a negative value.
    """
    if not counts:
        raise ValueError("nothing to plot: counts is empty")
    if min(counts.values()) < 0:
        raise ValueError("counts must not be negative")
    labels = list(counts)
    values = list(counts.values())
    figure, axes = plt.subplots(figsize=(7.2, 0.62 * len(labels) + 0.5), dpi=200)
    figure.patch.set_facecolor(BACKGROUND)
    axes.set_facecolor(BACKGROUND)
    positions = range(len(labels))
    bars = axes.barh(positions, values, height=_BAR_THICKNESS, color=ACCENT, linewidth=0)
    axes.bar_label(
        bars,
        labels=[f"{value:,}".replace(",", " ") for value in values],
        padding=5,
        color=TEXT_INK,
        fontsize=10,
    )
    axes.set_yticks(positions, labels, color=TEXT_INK, fontsize=10)
    axes.invert_yaxis()
    axes.set_xlim(0, max(values) * 1.14 if max(values) else 1)
    axes.xaxis.set_visible(False)  # every bar carries its value
    axes.tick_params(axis="y", length=0, pad=7)
    for side in ("top", "right", "bottom"):
        axes.spines[side].set_visible(False)
    axes.spines["left"].set_color(AXIS_INK)
    axes.spines["left"].set_linewidth(0.8)
    dest.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(dest, facecolor=BACKGROUND, bbox_inches="tight", pad_inches=0.15)
    plt.close(figure)
    return dest


def _number(value: float, decimal: str, places: int | None = None) -> str:
    """Format a number with the decimal mark of the document's language."""
    text = f"{value:.{places}f}" if places is not None else f"{value:g}"
    return text.replace(".", decimal)


def _quiet(axes: Axes, keep: str) -> None:
    """Hide every spine but ``keep``, which is drawn in the axis ink."""
    axes.set_facecolor(BACKGROUND)
    for side in ("top", "right", "bottom", "left"):
        axes.spines[side].set_visible(side == keep)
    axes.spines[keep].set_color(AXIS_INK)
    axes.spines[keep].set_linewidth(0.8)
    axes.tick_params(colors=TEXT_INK, labelsize=9, length=0)
    axes.set_axisbelow(True)


def _save(figure: Any, dest: Path) -> Path:
    """Write the figure as PNG on the background, and close it."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(dest, facecolor=BACKGROUND, bbox_inches="tight", pad_inches=0.15)
    plt.close(figure)
    return dest


def _float(value: Any) -> float:
    """Return the value as a float; a missing value is ``nan``."""
    return math.nan if value is None else float(value)


def f1_estimates(run: Mapping[str, Any]) -> pd.DataFrame:
    """Return each system's F1 per pair stratum with its interval, from an evaluation entry.

    Args:
        run: One entry of ``runs`` in ``reports/er_evaluation.json``.

    Returns:
        One row per stratum and system: ``stratum``, ``system``, ``f1``, ``low`` and
        ``high``; an undefined figure is ``nan``.
    """
    bounds = {(row["stratum"], row["quantity"]): row for row in run["intervals"]}
    rows = []
    for row in run["systems"]:
        interval = bounds.get((row["stratum"], f"{row['system']}_f1"), {})
        rows.append(
            {
                "stratum": row["stratum"],
                "system": row["system"],
                "f1": _float(row["f1"]),
                "low": _float(interval.get("low")),
                "high": _float(interval.get("high")),
            }
        )
    return pd.DataFrame(rows, columns=["stratum", "system", "f1", "low", "high"])


def plot_f1_by_stratum(
    estimates: pd.DataFrame,
    strata: Mapping[str, str],
    systems: Mapping[str, str],
    highlight: str,
    axis_label: str,
    dest: Path,
    decimal: str = ".",
) -> Path:
    """Draw each system's F1 and its interval, one panel per pair stratum.

    A dot is the F1, the line through it its interval. The system the figure is about is in
    the accent colour and carries its value; the others are in the axis ink, named on the
    left. Panels share the scale from 0 to 1.

    Args:
        estimates: Output of :func:`f1_estimates`.
        strata: Stratum and its panel label, in panel order.
        systems: System and its row label, from top to bottom.
        highlight: The system drawn in the accent colour.
        axis_label: The label under the panels.
        dest: The PNG file to write.
        decimal: The decimal mark of the labels.

    Returns:
        The path written.

    Raises:
        ValueError: if ``strata`` or ``systems`` is empty, ``highlight`` is not a system,
            or a stratum and system has no F1 in ``estimates``.
    """
    if not strata or not systems:
        raise ValueError("nothing to plot: strata and systems must not be empty")
    if highlight not in systems:
        raise ValueError(f"the highlighted system {highlight!r} is not drawn")
    table: dict[tuple[str, str], tuple[float, float, float]] = {
        (str(row["stratum"]), str(row["system"])): (
            float(row["f1"]),
            float(row["low"]),
            float(row["high"]),
        )
        for row in estimates.to_dict(orient="records")
    }
    missing = [key for key in ((s, y) for s in strata for y in systems) if key not in table]
    if missing:
        raise ValueError(f"no F1 for {missing}")
    figure, panels = plt.subplots(
        1,
        len(strata),
        sharey=True,
        figsize=(7.2, 0.42 * len(systems) + 1.2),
        dpi=200,
        layout="constrained",  # keeps the shared axis label clear of the tick labels
    )
    figure.patch.set_facecolor(BACKGROUND)
    for axes, (stratum, title) in zip(
        panels if len(strata) > 1 else [panels], strata.items(), strict=True
    ):
        _quiet(axes, keep="bottom")
        for row, system in enumerate(systems):
            f1, low, high = table[(stratum, system)]
            color = ACCENT if system == highlight else AXIS_INK
            if not (math.isnan(low) or math.isnan(high)):
                axes.hlines(row, low, high, color=color, linewidth=2)
            axes.plot(
                f1, row, "o", markersize=8, color=color,
                markeredgecolor=BACKGROUND, markeredgewidth=1.5, zorder=3,
            )  # fmt: skip
            if system == highlight:
                right = f1 if math.isnan(high) else high
                axes.annotate(
                    _number(f1, decimal, 3), (right, row), xytext=(6, 0),
                    textcoords="offset points", va="center", color=TEXT_INK, fontsize=9,
                )  # fmt: skip
        axes.set_title(title, loc="left", color=TEXT_INK, fontsize=10)
        axes.set_xlim(-0.03, 1.2)
        axes.set_xticks(UNIT_TICKS, [_number(tick, decimal) for tick in UNIT_TICKS])
        axes.grid(axis="x", color=GRID_INK, linewidth=0.8)
        axes.set_yticks(range(len(systems)), list(systems.values()))
    first = panels[0] if len(strata) > 1 else panels
    first.invert_yaxis()
    figure.supxlabel(axis_label, color=TEXT_INK, fontsize=9)
    return _save(figure, dest)


def plot_f1_by_threshold(
    curves: Mapping[str, Sequence[tuple[float, float]]],
    chosen: Mapping[str, float],
    axis_labels: tuple[str, str],
    dest: Path,
    decimal: str = ".",
) -> Path:
    """Draw out-of-fold F1 against the threshold, one line per model family.

    Each line is marked at the threshold its family chose, and named there with its value.
    Colours follow the order of ``curves``: the accent, then the second.

    Args:
        curves: Family label and its ``(threshold, F1)`` points, in threshold order.
        chosen: Family label and the threshold it chose, one of its points.
        axis_labels: The labels of the horizontal and the vertical axis.
        dest: The PNG file to write.
        decimal: The decimal mark of the labels.

    Returns:
        The path written.

    Raises:
        ValueError: if ``curves`` is empty or holds more lines than there are validated
            colours, or a line has no chosen threshold among its points.
    """
    if not curves:
        raise ValueError("nothing to plot: curves is empty")
    if len(curves) > len(SERIES):
        raise ValueError(f"at most {len(SERIES)} lines: a further colour is not validated")
    figure, axes = plt.subplots(figsize=(7.2, 3.6), dpi=200)
    figure.patch.set_facecolor(BACKGROUND)
    _quiet(axes, keep="bottom")
    for (label, points), color in zip(curves.items(), SERIES, strict=False):
        found = dict(points)
        if chosen.get(label) not in found:
            raise ValueError(f"{label!r}: the chosen threshold is not one of its points")
        thresholds, values = zip(*points, strict=True)
        axes.plot(thresholds, values, color=color, linewidth=2, solid_capstyle="round")
        at, best = chosen[label], found[chosen[label]]
        axes.plot(
            at, best, "o", markersize=8, color=color,
            markeredgecolor=BACKGROUND, markeredgewidth=1.5, zorder=3,
        )  # fmt: skip
        axes.annotate(
            f"{label}: {_number(best, decimal, 3)}", (at, best), xytext=(0, 9),
            textcoords="offset points", ha="center", color=TEXT_INK, fontsize=9,
        )  # fmt: skip
    axes.set_xlim(0, 1)
    axes.set_ylim(0, 1.05)
    axes.set_xticks(UNIT_TICKS, [_number(tick, decimal) for tick in UNIT_TICKS])
    axes.set_yticks(UNIT_TICKS, [_number(tick, decimal) for tick in UNIT_TICKS])
    axes.grid(axis="y", color=GRID_INK, linewidth=0.8)
    axes.set_xlabel(axis_labels[0], color=TEXT_INK, fontsize=9)
    axes.set_ylabel(axis_labels[1], color=TEXT_INK, fontsize=9)
    return _save(figure, dest)
