"""The figure of Deliverable 2, drawn from a pipeline manifest (phase 108).

One chart style for the whole project: a single accent colour for the data, ink colours for
text, a recessive axis, and no decoration. The figure carries no title and takes its bar
labels from the caller, so the same function draws the Spanish and the English version;
the caption lives in the document.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Final

import matplotlib

matplotlib.use("Agg")  # draw to files; no display is needed or assumed

import matplotlib.pyplot as plt  # noqa: E402

ACCENT: Final[str] = "#B95319"
TITLE_INK: Final[str] = "#162B43"
TEXT_INK: Final[str] = "#2C3E50"
AXIS_INK: Final[str] = "#64748B"
BACKGROUND: Final[str] = "#FAFAFA"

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
