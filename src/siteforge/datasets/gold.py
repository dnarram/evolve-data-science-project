"""Gold: the tables the modelling phases consume (phase 104).

`site_names` is every distinct facility name of the cohort, sponsor placeholders included;
`site_trials` is each site's participation in a trial, the raw material of the experience
profile; `trial_conditions` lets that experience be filtered by indication. A site is keyed
by its normalized name, baseline B2 (ADR-006), and stays so: Gold depends on no model. The
resolved identity lives outside Gold, in `site_resolution` (ADR-009, amended 2026-12-12).
"""

from typing import Final

import pandas as pd

from siteforge.entity_resolution.annotation import STRATA, THRESHOLD
from siteforge.entity_resolution.normalize import normalize_name

SITE_NAME_COLUMNS: Final[tuple[str, ...]] = (
    "name",
    "name_normalized",
    "occurrences",
    "stratum",
    "is_masked",
)
SITE_TRIAL_COLUMNS: Final[tuple[str, ...]] = ("site_key", "nct_id", "start_date", "phase")
UNKNOWN_PHASE: Final[str] = "UNKNOWN"


def stratum_of(occurrences: int, threshold: int = THRESHOLD) -> str:
    """Return the ADR-006 stratum of a name from its number of facility rows.

    Args:
        occurrences: Facility rows carrying the name; at least 1.
        threshold: Minimum occurrences of a head name.

    Returns:
        ``"head"``, ``"mid"`` (2 to ``threshold - 1``) or ``"tail"`` (1).
    """
    if occurrences >= threshold:
        return "head"
    return "mid" if occurrences >= 2 else "tail"


def build_site_names(facility_rows: pd.DataFrame) -> pd.DataFrame:
    """Return one row per distinct non-blank raw name, with its normalized form and stratum.

    Args:
        facility_rows: The Silver table of the same name.

    Returns:
        The columns of :data:`SITE_NAME_COLUMNS`, ordered by name.
    """
    rows = facility_rows[facility_rows["name_status"] != "blank"]
    grouped = rows.groupby("name", sort=True).agg(
        occurrences=("nct_id", "size"), status=("name_status", "first")
    )
    names = grouped.index.astype(str)
    occurrences = grouped["occurrences"].astype("int64")
    return pd.DataFrame(
        {
            "name": pd.Series(names, dtype="string"),
            "name_normalized": pd.Series([normalize_name(n) for n in names], dtype="string"),
            "occurrences": occurrences.to_numpy(),
            "stratum": pd.Categorical(
                [stratum_of(int(n)) for n in occurrences], categories=list(STRATA)
            ),
            "is_masked": (grouped["status"] == "masked").to_numpy(),
        }
    )


def build_site_trials(facility_rows: pd.DataFrame, trials: pd.DataFrame) -> pd.DataFrame:
    """Return one row per site key and trial, from the rows whose name status is 'named'.

    The site key is the normalized name. A site key repeated in one trial counts once; a
    trial without a phase gets ``"UNKNOWN"``.

    Args:
        facility_rows: The Silver table of the same name.
        trials: The Silver table of the same name.

    Returns:
        The columns of :data:`SITE_TRIAL_COLUMNS`, ordered by site key and trial.
    """
    named = facility_rows[facility_rows["name_status"] == "named"]
    keyed = pd.DataFrame(
        {
            "site_key": named["name"].map(normalize_name).astype("string"),
            "nct_id": named["nct_id"],
        }
    )
    keyed = keyed[keyed["site_key"] != ""].drop_duplicates()
    joined = keyed.merge(trials[["nct_id", "start_date", "phase"]], on="nct_id", how="left")
    joined["phase"] = joined["phase"].fillna(UNKNOWN_PHASE).astype("string")
    ordered = joined.sort_values(["site_key", "nct_id"], ignore_index=True)
    return ordered[list(SITE_TRIAL_COLUMNS)]


def distinct_name_counts(site_names: pd.DataFrame) -> dict[str, int]:
    """Count the distinct names of `site_names`, as registered and after normalization.

    A name that normalizes to nothing is not a normalized name, so the empty string is not
    counted.

    Args:
        site_names: Output of :func:`build_site_names`.

    Returns:
        ``distinct_raw`` and ``distinct_normalized``.
    """
    normalized = site_names["name_normalized"]
    return {
        "distinct_raw": len(site_names),
        "distinct_normalized": int(normalized[normalized != ""].nunique()),
    }


def gold_exclusions(facility_rows: pd.DataFrame, site_trials: pd.DataFrame) -> dict[str, int]:
    """Count the facility rows that did not become a row of `site_trials`, by reason.

    Args:
        facility_rows: The Silver table of the same name.
        site_trials: Output of :func:`build_site_trials`.

    Returns:
        ``blank_name``, ``masked_name``, ``empty_after_normalization`` and
        ``same_site_twice_in_trial``; with ``site_trials`` rows they add up to the facility
        rows.
    """
    status = facility_rows["name_status"]
    named = facility_rows[status == "named"]
    empty = int((named["name"].map(normalize_name) == "").sum())
    return {
        "blank_name": int((status == "blank").sum()),
        "masked_name": int((status == "masked").sum()),
        "empty_after_normalization": empty,
        "same_site_twice_in_trial": len(named) - empty - len(site_trials),
    }
