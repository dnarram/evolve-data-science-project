"""Data-quality measurements on the Bronze extract (phase 20).

Every function here measures; none of them cleans. The report built from them reads only the
Bronze file and its manifest (ADR-014), so every number derives from the pinned extraction.
"""

import difflib
import re
import unicodedata
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.ingestion.bronze import read_jsonl

COHORT_COLUMNS: Final[tuple[str, ...]] = (
    "nct_id",
    "location_index",
    "name",
    "city",
    "state",
    "zip",
    "country",
    "latitude",
    "longitude",
    "facility_status",
    "start_date",
    "primary_completion_date",
    "phase",
    "overall_status",
)

# Provisional: sponsor placeholders that stand in for a real site name. The rule for these
# sites is decided later, with the numbers this report produces (phase 35).
MASKED_NAME_PATTERNS: Final[tuple[str, ...]] = (
    r"\bresearch site\b",
    r"\binvestigative site\b",
    r"\binvestigational site\b",
    r"^local institution\b",
    r"^(clinical )?(study|trial|research|investigator) site\b",
    r"^site\s*(number|no\.?|#|ref(erence)?)?\s*[-:#]?\s*\d+\s*$",
    r"for additional information",
)

_PERSON_TITLE: Final[re.Pattern[str]] = re.compile(r"\b(?:dr|dra)\.?\s+\w", re.IGNORECASE)


def load_bronze(path: Path) -> list[dict[str, Any]]:
    """Read the Bronze extract.

    Args:
        path: The JSON Lines file written by phase 15.

    Returns:
        The study records.
    """
    return read_jsonl(path)


def _get(node: Any, *path: str) -> Any:
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def cohort_frame(records: Iterable[dict[str, Any]], country: str) -> pd.DataFrame:
    """Flatten study records into one row per (trial, location in the country).

    Flattening changes the shape, not the values: dates stay as the registry wrote them and
    a missing field becomes a null, never a default.

    Args:
        records: Bronze study records.
        country: Only locations in this country become rows.

    Returns:
        A frame with the columns of :data:`COHORT_COLUMNS`.
    """
    rows: list[dict[str, Any]] = []
    for record in records:
        protocol = record.get("protocolSection", {})
        status = protocol.get("statusModule", {})
        phases = _get(protocol, "designModule", "phases")
        trial = {
            "nct_id": _get(protocol, "identificationModule", "nctId"),
            "start_date": _get(status, "startDateStruct", "date"),
            "primary_completion_date": _get(status, "primaryCompletionDateStruct", "date"),
            "phase": "/".join(phases) if phases else None,
            "overall_status": status.get("overallStatus"),
        }
        locations = _get(protocol, "contactsLocationsModule", "locations") or []
        for index, location in enumerate(locations):
            if location.get("country") != country:
                continue
            rows.append(
                {
                    **trial,
                    "location_index": index,
                    "name": location.get("facility"),
                    "city": location.get("city"),
                    "state": location.get("state"),
                    "zip": location.get("zip"),
                    "country": location.get("country"),
                    "latitude": _get(location, "geoPoint", "lat"),
                    "longitude": _get(location, "geoPoint", "lon"),
                    "facility_status": location.get("status"),
                }
            )
    return pd.DataFrame(rows, columns=list(COHORT_COLUMNS))


def basic_normalize(name: str) -> str:
    """Apply ADR-002's basic normalization: drop every non-alphanumeric ASCII character.

    Args:
        name: A raw facility name.

    Returns:
        The lower-cased name with only ``[a-z0-9]`` left.
    """
    return re.sub(r"[^a-zA-Z0-9]", "", name).lower()


def _names(df: pd.DataFrame) -> pd.Series:
    names = df["name"].astype("string")
    return names[names.notna() & (names.str.strip() != "")]


def summarize_cohort(df: pd.DataFrame) -> dict[str, int]:
    """Count trials, facility rows and distinct facility names.

    Args:
        df: Frame from :func:`cohort_frame`.

    Returns:
        ``n_trials``, ``n_facility_rows``, ``n_blank_names``, ``n_distinct_names`` (raw)
        and ``n_distinct_basic_normalized`` (ADR-002's basic normalization).
    """
    names = _names(df)
    return {
        "n_trials": int(df["nct_id"].nunique()),
        "n_facility_rows": len(df),
        "n_blank_names": len(df) - len(names),
        "n_distinct_names": int(names.nunique()),
        "n_distinct_basic_normalized": int(names.map(basic_normalize).nunique()),
    }


def name_occurrence_distribution(df: pd.DataFrame) -> pd.DataFrame:
    """Count how many facility rows carry each raw name.

    Args:
        df: Frame from :func:`cohort_frame`.

    Returns:
        Columns ``name`` and ``occurrences``, most frequent first, ties by name.
    """
    counts = _names(df).value_counts()
    out = pd.DataFrame({"name": counts.index.astype(str), "occurrences": counts.to_numpy()})
    return out.sort_values(["occurrences", "name"], ascending=[False, True], ignore_index=True)


def strata_sizes(
    distribution: pd.DataFrame, thresholds: Sequence[int] = (2, 3, 5, 10, 15, 20)
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Measure head and tail sizes, as ADR-006 does, on a name distribution.

    Args:
        distribution: Frame from :func:`name_occurrence_distribution`.
        thresholds: Occurrence thresholds separating head from tail.

    Returns:
        A table of head size (names at or above the threshold) and tail size per threshold,
        and the head / mid / tail populations at threshold 10 (ADR-006's three strata).
    """
    occurrences = distribution["occurrences"]
    table = pd.DataFrame(
        {
            "threshold": list(thresholds),
            "head": [int((occurrences >= t).sum()) for t in thresholds],
            "tail": [int((occurrences < t).sum()) for t in thresholds],
        }
    )
    strata = {
        "head": int((occurrences >= 10).sum()),
        "mid": int(((occurrences >= 2) & (occurrences <= 9)).sum()),
        "tail": int((occurrences == 1).sum()),
    }
    return table, strata


def is_masked(name: str, patterns: Sequence[str] = MASKED_NAME_PATTERNS) -> bool:
    """Return whether a facility name is a sponsor placeholder rather than a site name.

    Args:
        name: A raw facility name.
        patterns: Regular expressions, matched case-insensitively.

    Returns:
        ``True`` when any pattern matches.
    """
    return any(re.search(pattern, name.strip(), re.IGNORECASE) for pattern in patterns)


def masked_name_share(
    df: pd.DataFrame, patterns: Sequence[str] = MASKED_NAME_PATTERNS, top: int = 10
) -> tuple[dict[str, float], pd.DataFrame]:
    """Measure how much of the cohort hides the real site behind a placeholder name.

    Args:
        df: Frame from :func:`cohort_frame`.
        patterns: Placeholder patterns.
        top: Number of most frequent placeholder names to list.

    Returns:
        Shares and counts of rows, trials and distinct names that are placeholders, and the
        most frequent placeholder names with their row counts.
    """
    names = df["name"].fillna("").astype(str)
    masked = names.map(lambda name: is_masked(name, patterns))
    distinct = names[names.str.strip() != ""].unique()
    masked_distinct = [name for name in distinct if is_masked(name, patterns)]
    summary = {
        "rows": int(masked.sum()),
        "rows_share": float(masked.mean()) if len(df) else 0.0,
        "trials": int(df.loc[masked, "nct_id"].nunique()),
        "trials_share": float(df.loc[masked, "nct_id"].nunique() / df["nct_id"].nunique())
        if len(df)
        else 0.0,
        "distinct_names": len(masked_distinct),
    }
    counts = names[masked].value_counts().head(top)
    table = pd.DataFrame({"name": counts.index.astype(str), "rows": counts.to_numpy()})
    return summary, table


def ambiguous_names(df: pd.DataFrame) -> pd.DataFrame:
    """List basic-normalized names recorded under more than one ``state``.

    A normalized name whose raw forms carry a physician's title is withheld (ADR-015):
    normalization would otherwise hide the title while keeping the person's name.

    Args:
        df: Frame from :func:`cohort_frame`.

    Returns:
        Columns ``normalized_name``, ``n_states`` and ``states``, most states first.
    """
    names = _names(df)
    frame = pd.DataFrame(
        {
            "normalized_name": names.map(basic_normalize),
            "titled": names.map(has_person_title),
            "state": df.loc[names.index, "state"],
        }
    ).dropna(subset=["state"])
    grouped = frame.groupby("normalized_name").agg(
        states=("state", lambda s: sorted(set(s))), titled=("titled", "any")
    )
    out = pd.DataFrame(
        {
            "normalized_name": [
                PERSON_NAME_PLACEHOLDER if titled else name
                for name, titled in zip(grouped.index, grouped["titled"], strict=True)
            ],
            "n_states": grouped["states"].map(len).to_numpy(),
            "states": grouped["states"].map(", ".join).to_numpy(),
        }
    )
    out = out[out["n_states"] > 1]
    return out.sort_values(
        ["n_states", "normalized_name"], ascending=[False, True], ignore_index=True
    )


def completeness(df: pd.DataFrame, columns: Sequence[str]) -> pd.DataFrame:
    """Measure the share of null or blank values per column.

    Args:
        df: Any frame.
        columns: Columns to measure.

    Returns:
        Columns ``column``, ``missing`` and ``missing_share``.
    """
    rows = []
    for column in columns:
        values = df[column]
        missing = values.isna() | (values.astype("string").str.strip() == "")
        rows.append(
            {
                "column": column,
                "missing": int(missing.sum()),
                "missing_share": float(missing.mean()) if len(df) else 0.0,
            }
        )
    return pd.DataFrame(rows)


def coordinate_collapse(df: pd.DataFrame) -> pd.DataFrame:
    """Count rows and distinct names per coordinate pair.

    Args:
        df: Frame from :func:`cohort_frame`.

    Returns:
        Columns ``latitude``, ``longitude``, ``rows`` and ``distinct_names``, most rows first.
    """
    located = df.dropna(subset=["latitude", "longitude"])
    grouped = located.groupby(["latitude", "longitude"]).agg(
        rows=("nct_id", "size"), distinct_names=("name", "nunique")
    )
    out = grouped.reset_index().astype({"rows": "int64", "distinct_names": "int64"})
    return out.sort_values(
        ["rows", "latitude", "longitude"], ascending=[False, True, True], ignore_index=True
    )


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold().strip()


def city_near_misses(df: pd.DataFrame, min_ratio: float = 0.85) -> pd.DataFrame:
    """Find city spellings that look like a variant of a more frequent spelling.

    Args:
        df: Frame from :func:`cohort_frame`.
        min_ratio: Minimum similarity, on case- and accent-folded text, to report a pair.

    Returns:
        Columns ``city``, ``rows``, ``likely_variant_of`` and ``variant_rows``, ordered by
        the more frequent spelling.
    """
    counts = df["city"].dropna().astype(str).value_counts()
    cities = list(counts.index)
    rows = []
    for i, city in enumerate(cities):
        for frequent in cities[:i]:
            if counts[frequent] <= counts[city]:
                continue
            ratio = difflib.SequenceMatcher(None, _fold(city), _fold(frequent)).ratio()
            if ratio >= min_ratio:
                rows.append(
                    {
                        "city": city,
                        "rows": int(counts[city]),
                        "likely_variant_of": frequent,
                        "variant_rows": int(counts[frequent]),
                    }
                )
                break
    out = pd.DataFrame(rows, columns=["city", "rows", "likely_variant_of", "variant_rows"])
    return out.sort_values(["variant_rows", "rows"], ascending=False, ignore_index=True)


PERSON_NAME_PLACEHOLDER: Final[str] = "[name with a personal title, withheld]"


def has_person_title(name: str) -> bool:
    """Return whether a facility name carries a physician's title, such as ``Dr``.

    Args:
        name: A raw facility name.

    Returns:
        ``True`` when the name contains a personal title followed by a word.
    """
    return bool(_PERSON_TITLE.search(name))


def withhold_person_names(names: pd.Series) -> pd.Series:
    """Replace names that carry a physician's title with a placeholder (ADR-015).

    Args:
        names: Facility names to be displayed.

    Returns:
        The same series with matching names withheld.
    """
    return names.map(
        lambda name: (
            PERSON_NAME_PLACEHOLDER if isinstance(name, str) and has_person_title(name) else name
        )
    )


def person_name_count(df: pd.DataFrame) -> dict[str, int]:
    """Count facility names that carry a physician's title, such as ``Dr``.

    The names themselves are never listed (ADR-015).

    Args:
        df: Frame from :func:`cohort_frame`.

    Returns:
        ``rows`` and ``distinct_names`` matching.
    """
    names = _names(df)
    matches = names[names.str.contains(_PERSON_TITLE, regex=True)]
    return {"rows": len(matches), "distinct_names": int(matches.nunique())}


def date_precision(df: pd.DataFrame) -> pd.DataFrame:
    """Count full, month-only and missing dates, per trial.

    Args:
        df: Frame from :func:`cohort_frame`.

    Returns:
        One row per date column with counts of ``full`` (``YYYY-MM-DD``), ``month_only``
        (``YYYY-MM``), ``other`` and ``missing``.
    """
    trials = df.drop_duplicates("nct_id")
    rows = []
    for column in ("start_date", "primary_completion_date"):
        values = trials[column].astype("string")
        rows.append(
            {
                "column": column,
                "full": int(values.str.fullmatch(r"\d{4}-\d{2}-\d{2}").fillna(False).sum()),
                "month_only": int(values.str.fullmatch(r"\d{4}-\d{2}").fillna(False).sum()),
                "other": int(
                    (values.notna() & ~values.str.fullmatch(r"\d{4}-\d{2}(-\d{2})?").fillna(False))
                    .fillna(False)
                    .sum()
                ),
                "missing": int(values.isna().sum()),
            }
        )
    return pd.DataFrame(rows)
