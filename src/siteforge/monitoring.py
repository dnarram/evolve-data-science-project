"""What is watched: a metric from the logs, and drift against a baseline (ADR-020).

Everything here is a pure function of numbers and log lines. Nothing opens the annotation:
drift compares scores, never a score with a label (ADR-006).

The traffic these functions are fed in this project is simulated, and every document that
shows one of their figures says so: nobody has used the application.
"""

import json
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

import numpy as np
import pandas as pd

from siteforge.entity_resolution.classifier import BINS

# A share is never taken below this, so that an empty bin does not make the index infinite.
FLOOR: Final[float] = 0.0001
# The conventional mark for a change that calls for action. It is a convention, attributed
# to Lewis (1994) and repeated by Siddiqi (2017), with no stated error rate (Yurdakul and
# Naranjo, 2020). It is not tuned after a measurement.
ALERT: Final[float] = 0.25
_REQUEST: Final[str] = "request"
_PAIR: Final[str] = "pair_scored"


def histogram(scores: Iterable[float]) -> list[int]:
    """Count scores in the ten equal bins the calibration uses; a score of 1 is in the last.

    Args:
        scores: Scores between 0 and 1.

    Returns:
        One count per bin, :data:`~siteforge.entity_resolution.classifier.BINS` in all.
    """
    values = np.asarray(list(scores), dtype=float)
    edges = np.arange(1, BINS) / BINS
    index = np.searchsorted(edges, values, side="right")
    return [int(count) for count in np.bincount(index, minlength=BINS)]


def log_metric(lines: Iterable[str]) -> dict[str, Any]:
    """Derive the metric from log lines: what was asked, what was scored, and how.

    Args:
        lines: Lines of the application's log; a line that is not one of its JSON objects
            is skipped and counted.

    Returns:
        ``requests``, a count per ``"METHOD route status"``; ``pairs``, a count per status
        of a scored pair; ``scores``, the histogram of the scores given; and ``skipped``.
    """
    requests: Counter[str] = Counter()
    pairs: Counter[str] = Counter()
    scores: list[float] = []
    skipped = 0
    for line in lines:
        try:
            entry = json.loads(line)
            event = entry["event"]
            if event == _REQUEST:
                request = f"{entry['method']} {entry['route']} {entry['status']}"
            elif event == _PAIR:
                status, probability = str(entry["status"]), entry.get("probability")
                score = None if probability is None else float(probability)
        except (ValueError, KeyError, TypeError, AttributeError):
            # Not one of the application's lines, or one cut short: counted, never fatal.
            skipped += 1
            continue
        if event == _REQUEST:
            requests[request] += 1
        elif event == _PAIR:
            pairs[status] += 1
            if score is not None:
                scores.append(score)
    return {
        "requests": dict(sorted(requests.items())),
        "pairs": dict(sorted(pairs.items())),
        "scores": histogram(scores),
        "skipped": skipped,
    }


def pairs_with_a_new_name(scored_pairs: pd.DataFrame, known: Iterable[str]) -> pd.DataFrame:
    """Return the scored pairs that hold a name the baseline does not: the current window.

    New spellings are what the model meets in use; pairs of names it has already seen
    would hide a change.

    Args:
        scored_pairs: Output of :func:`siteforge.entity_resolution.cluster.score_candidates`
            for a later extract: ``left_name``, ``right_name`` and ``score``.
        known: The normalized names of the baseline.

    Returns:
        The rows where either name is not one of ``known``.
    """
    names = set(known)
    new = ~scored_pairs["left_name"].isin(names) | ~scored_pairs["right_name"].isin(names)
    return scored_pairs.loc[new]


def stability_index(baseline: Sequence[int], current: Sequence[int]) -> float:
    """Return the population stability index of two histograms over the same bins.

    It is the sum, over the bins, of the difference of the two shares times the logarithm
    of their ratio, each share floored at :data:`FLOOR`. It is zero for equal shares and
    grows as they part.

    Args:
        baseline: The counts the comparison starts from.
        current: The counts compared with them.

    Returns:
        The index, never negative.

    Raises:
        ValueError: if the histograms differ in length or one holds nothing.
    """
    if len(baseline) != len(current):
        raise ValueError("the two histograms have different bins")
    totals = (sum(baseline), sum(current))
    if min(totals) <= 0:
        raise ValueError("a histogram holds no score: there is nothing to compare")
    index = 0.0
    for before, now in zip(baseline, current, strict=True):
        old, new = max(before / totals[0], FLOOR), max(now / totals[1], FLOOR)
        index += (new - old) * math.log(new / old)
    return index


def drift_alert(index: float) -> bool:
    """Return whether an index calls for attention: it has reached :data:`ALERT`.

    Args:
        index: Output of :func:`stability_index`.

    Returns:
        ``True`` at the threshold or above.
    """
    return index >= ALERT


def drift_record(baseline: Mapping[str, Any], current: Mapping[str, Any]) -> dict[str, Any]:
    """Return the record of a drift check: both sides, the index and the alert.

    Args:
        baseline: What the cohort gave: its ``snapshot_id``, ``fingerprint``, ``names``,
            ``pairs`` and ``histogram``.
        current: The same for the later extract, with ``new_names``.

    Returns:
        The record. It holds counts and fingerprints, and no name.
    """
    index = stability_index(baseline["histogram"], current["histogram"])
    return {
        "simulated": True,
        "window": "candidate pairs of a later extract that hold a name the baseline does not",
        "bins": BINS,
        "floor": FLOOR,
        "alert_threshold": ALERT,
        "baseline": dict(baseline),
        "current": dict(current),
        "index": index,
        "alert": drift_alert(index),
    }


def render_drift(record: Mapping[str, Any]) -> str:
    """Render a drift record as Markdown.

    Args:
        record: Output of :func:`drift_record`, as built or as read from its file.

    Returns:
        The report.
    """
    baseline, current = record["baseline"], record["current"]
    edges = [
        f"{low / record['bins']:.1f}–{(low + 1) / record['bins']:.1f}"
        for low in range(record["bins"])
    ]
    rows = [
        f"| {edge} | {before:,} | {now:,} |"
        for edge, before, now in zip(
            edges, baseline["histogram"], current["histogram"], strict=True
        )
    ]
    fired = "**The alert fired.**" if record["alert"] else "The alert did not fire."
    return "\n".join(
        [
            "# Drift of the scores: a later extract against the cohort",
            "",
            "Generated by `scripts/check_drift.py`. Do not edit by hand.",
            "",
            "## What this is, and what it is not",
            "",
            "- **Simulated traffic.** Nobody has used the application. The current window is "
            "not use of the service: it is a later extract of the registry.",
            f"- **Baseline.** The cohort of {baseline['snapshot_id']}: the scores of its "
            f"{baseline['pairs']:,} candidate pairs, among {baseline['names']:,} names.",
            f"- **Current window.** The extract of {current['snapshot_id']}: "
            f"{current['new_names']:,} of its {current['names']:,} names are not in the "
            f"baseline, and the {current['pairs']:,} candidate pairs that hold one are scored.",
            "- No label is read: a score is compared with a score, never with the annotation.",
            "",
            "## The two histograms",
            "",
            "| Score | Baseline pairs | Current pairs |",
            "|---|---|---|",
            *rows,
            "",
            "## The index and the alert",
            "",
            f"The population stability index is {record['index']:.3f}. {fired} The threshold "
            f"is {record['alert_threshold']}, a convention with no stated error rate, not "
            "tuned after this measurement (ADR-020).",
            "",
        ]
    )
