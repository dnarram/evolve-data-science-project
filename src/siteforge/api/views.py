"""Views: from the resolved tables to the plain data a page shows (phase 124, ADR-018).

Every function here is pure. It reads tables and returns dictionaries, lists, numbers and
codes; it writes no sentence a user reads, which is the templates' work. What a page may
show is decided here, so that it is decided once and tested: the order of the sites, what
counts as uncertain, and which names are withheld (ADR-015).
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

import pandas as pd

from siteforge.datasets.experience import experience_profile, placeholder_shaped_sites
from siteforge.entity_resolution.cluster import B2, LINKAGES
from siteforge.ingestion.quality import has_person_title

# The phases a trial may carry, in the order a filter lists them.
PHASES: Final[tuple[str, ...]] = ("EARLY_PHASE1", "PHASE1", "PHASE2", "PHASE3", "PHASE4", "NA")

# What a search can come to; a template shows each differently.
START: Final[str] = "start"
UNKNOWN_TERM: Final[str] = "unknown_term"
NO_RESULT: Final[str] = "no_result"
RESULTS: Final[str] = "results"

# How many known terms an unknown one is answered with, and how many the first screen offers.
SUGGESTIONS: Final[int] = 5
POPULAR: Final[int] = 8

# The three cautions of ADR-018, in the order a page states them.
EXPERIENCE: Final[str] = "experience"
SITE_KEY: Final[str] = "site_key"
COHORT: Final[str] = "cohort"


@dataclass(frozen=True)
class Tables:
    """The tables a view reads.

    Attributes:
        sites: The resolved table of the same name, with ``strict_groups``.
        site_links: The resolved table of the same name.
        site_experience: The resolved table of the same name.
        trial_conditions: The Gold table of the same name.
        trials: The Silver table of the same name; it supplies titles and statuses.
        site_names: The Gold table of the same name; it supplies each spelling's occurrences.
    """

    sites: pd.DataFrame
    site_links: pd.DataFrame
    site_experience: pd.DataFrame
    trial_conditions: pd.DataFrame
    trials: pd.DataFrame
    site_names: pd.DataFrame


def _check_key(key: str) -> None:
    if key not in LINKAGES:
        raise ValueError(f"unknown site key {key!r}; expected one of {', '.join(LINKAGES)}")


def indication_catalogue(trial_conditions: pd.DataFrame) -> list[dict[str, Any]]:
    """Return every indication a search can ask for, with its number of trials.

    Args:
        trial_conditions: The Gold table of the same name.

    Returns:
        One entry per MeSH term, ``mesh_term`` and ``trials``, with most trials first and
        ties in alphabetical order. A trial counts under a term it carries as its own or as
        an ancestor, as in the profile.
    """
    trials = trial_conditions.groupby("mesh_term")["nct_id"].nunique()
    ordered = sorted(trials.index, key=lambda term: (-int(trials[term]), str(term)))
    return [{"mesh_term": str(term), "trials": int(trials[term])} for term in ordered]


def popular_indications(trial_conditions: pd.DataFrame, n: int = POPULAR) -> list[dict[str, Any]]:
    """Return the indications a first screen offers: those most trials carry as their own.

    The terms with most trials are the broad ancestors of the MeSH tree, such as the
    cohort's own term, which every trial carries; nobody looks for sites in them. So the
    offer is ordered by the trials that carry a term as their own, and leaves out a term
    that every trial of the cohort carries.

    Args:
        trial_conditions: The Gold table of the same name.
        n: How many to offer.

    Returns:
        Up to ``n`` entries, ``mesh_term`` and ``trials``, the latter counted as the
        catalogue counts it; ties in alphabetical order.
    """
    cohort = trial_conditions["nct_id"].nunique()
    own = (
        trial_conditions.loc[trial_conditions["source"] == "mesh"]
        .groupby("mesh_term")["nct_id"]
        .nunique()
    )
    offered = [
        entry
        for entry in indication_catalogue(trial_conditions)
        if entry["trials"] < cohort and int(own.get(entry["mesh_term"], 0)) > 0
    ]
    offered.sort(key=lambda entry: (-int(own[entry["mesh_term"]]), entry["mesh_term"]))
    return offered[:n]


def _spellings(tables: Tables, site_id: str) -> list[tuple[str, int]]:
    """Return a site's raw spellings with their occurrences, the most frequent first."""
    row = tables.sites.loc[tables.sites["site_id"] == site_id].iloc[0]
    occurrences = tables.site_names.set_index("name")["occurrences"]
    spellings = [(str(raw), int(occurrences.get(raw, 0))) for raw in json.loads(row["variants"])]
    return sorted(spellings, key=lambda item: (-item[1], item[0]))


def _withheld(tables: Tables, site_id: str) -> bool:
    """Return whether a site is withheld: its name or its identifier carries a title."""
    row = tables.sites.loc[tables.sites["site_id"] == site_id].iloc[0]
    shown = _spellings(tables, site_id)[0][0]
    candidates = (shown, str(row["canonical_name"]), site_id.replace("-", " "))
    return any(has_person_title(text) for text in candidates)


def _variant_counts(site_links: pd.DataFrame) -> pd.Series:
    counts: pd.Series = pd.concat([site_links["site_a"], site_links["site_b"]]).value_counts()
    return counts


def _years(dates: pd.Series) -> tuple[int | None, int | None]:
    years = dates.dropna().dt.year
    if years.empty:
        return None, None
    return int(years.min()), int(years.max())


def site_rows(tables: Tables, mesh_term: str | None, phase: str | None, key: str) -> dict[str, Any]:
    """Return what the main screen shows for a search: its state and its rows of sites.

    The rows follow ADR-013: ordered by number of trials, ties by identifier, with no rank.
    Under B2 a hospital written in several ways is several rows, so ``lower_bounds`` is
    true and every count reads "at least".

    Args:
        tables: The tables.
        mesh_term: The indication typed, matched without regard to case; ``None`` or blank
            before any search.
        phase: One of :data:`PHASES`, or ``None`` for every phase.
        key: The site key the tables were built with, one of ADR-013's.

    Returns:
        ``state``, one of ``start``, ``unknown_term``, ``no_result`` and ``results``; the
        ``query`` as typed, with the term as the catalogue spells it once known; for an
        unknown term, ``suggestions``, the known terms that contain what was typed, those
        with most trials first; before any search, ``popular``, from
        :func:`popular_indications`; ``key`` and ``lower_bounds``; ``sites``, ``trials`` and
        ``largest``, the number of rows, of distinct trials behind them and the highest
        count; ``sites_without_phase``, what
        the same indication gives with no phase filter; and ``rows``. A row has ``site_id``
        and ``name``, both ``None`` when ``withheld``; ``n_trials``, ``first_year`` and
        ``last_year``; ``nct_ids``, every trial behind the count, the most recent start
        first and the undated last; ``n_spellings``; ``placeholder``; ``possible_mixture``
        and ``unmerged_variants``.

    Raises:
        ValueError: if the phase or the key is not a known one.
    """
    _check_key(key)
    if phase is not None and phase not in PHASES:
        raise ValueError(f"unknown phase {phase!r}; expected one of {', '.join(PHASES)}")
    typed = (mesh_term or "").strip()
    result: dict[str, Any] = {
        "state": START,
        "query": {"mesh_term": typed, "phase": phase},
        "key": key,
        "lower_bounds": key == B2,
        "sites": 0,
        "trials": 0,
        "largest": 0,
        "sites_without_phase": 0,
        "suggestions": [],
        "popular": [],
        "rows": [],
    }
    if not typed:
        return result | {"popular": popular_indications(tables.trial_conditions)}
    known = {str(term).casefold(): str(term) for term in tables.trial_conditions["mesh_term"]}
    if typed.casefold() not in known:
        containing = [
            entry["mesh_term"]
            for entry in indication_catalogue(tables.trial_conditions)
            if typed.casefold() in entry["mesh_term"].casefold()
        ]
        return result | {"state": UNKNOWN_TERM, "suggestions": containing[:SUGGESTIONS]}
    term = known[typed.casefold()]
    result["query"] = {"mesh_term": term, "phase": phase}
    everything = (tables.site_experience, tables.trial_conditions, tables.sites)
    profile = experience_profile(*everything, term, phase)
    result["sites_without_phase"] = len(experience_profile(*everything, term))
    if profile.empty:
        return result | {"state": NO_RESULT}

    in_term = tables.site_experience[
        tables.site_experience["nct_id"].isin({nct for ids in profile["nct_ids"] for nct in ids})
    ]
    groups = tables.sites.set_index("site_id")["strict_groups"]
    spellings = tables.sites.set_index("site_id")["n_variants"]
    variants = _variant_counts(tables.site_links)
    placeholders = set(placeholder_shaped_sites(tables.sites))
    rows: list[dict[str, Any]] = []
    for row in profile.to_dict(orient="records"):
        site_id = str(row["site_id"])
        withheld = _withheld(tables, site_id)
        mine = in_term[(in_term["site_id"] == site_id) & in_term["nct_id"].isin(row["nct_ids"])]
        recent = mine.sort_values(
            ["start_date", "nct_id"], ascending=[False, True], na_position="last"
        )
        first_year, last_year = _years(mine["start_date"])
        rows.append(
            {
                "site_id": None if withheld else site_id,
                "name": None if withheld else _spellings(tables, site_id)[0][0],
                "withheld": withheld,
                "n_trials": int(row["n_trials"]),
                "first_year": first_year,
                "last_year": last_year,
                "nct_ids": [str(nct_id) for nct_id in recent["nct_id"]],
                "n_spellings": int(spellings[site_id]),
                "placeholder": site_id in placeholders,
                "possible_mixture": int(groups[site_id]) > 1,
                "unmerged_variants": int(variants.get(site_id, 0)),
            }
        )
    return result | {
        "state": RESULTS,
        "sites": len(rows),
        "trials": len({nct for row in rows for nct in row["nct_ids"]}),
        "largest": max(row["n_trials"] for row in rows),
        "rows": rows,
    }


def site_detail(tables: Tables, site_id: str, key: str) -> dict[str, Any]:
    """Return what the detail screen shows of one site: its spellings and its trials.

    A reader who knows the hospitals judges the site from its spellings, so they are all
    listed, each with its occurrences; a spelling that carries a physician's title is
    listed with ``name`` set to ``None``. The possible unmerged variants are listed with
    their own trials, which are never added to the site's.

    Args:
        tables: The tables.
        site_id: The site.
        key: The site key the tables were built with.

    Returns:
        ``site_id``, ``name``, ``key`` and ``lower_bounds``; ``placeholder``,
        ``possible_mixture`` and ``strict_groups``; ``n_spellings`` and ``spellings``, each
        with ``name`` and ``occurrences``, the most frequent first; ``variants``, each with
        ``site_id`` and ``name`` (``None`` when withheld), ``max_score``, ``n_links`` and
        ``n_trials``, the strongest first; ``n_trials``, ``first_year`` and ``last_year``; and
        ``trials``, each with ``nct_id``, ``title``, ``phase``, ``start_year`` and ``status``,
        the most recent first.

    Raises:
        KeyError: if there is no such site, or it is withheld: a withheld site has no
            detail page (ADR-018).
        ValueError: if the key is not a known one.
    """
    _check_key(key)
    if site_id not in set(tables.sites["site_id"]) or _withheld(tables, site_id):
        raise KeyError(site_id)
    row = tables.sites.loc[tables.sites["site_id"] == site_id].iloc[0]
    spellings = _spellings(tables, site_id)
    experience = tables.site_experience
    mine = experience[experience["site_id"] == site_id].merge(
        tables.trials[["nct_id", "brief_title", "overall_status"]], on="nct_id", how="left"
    )
    mine = mine.sort_values(["start_date", "nct_id"], ascending=[False, True], na_position="last")
    links = tables.site_links
    variants: list[dict[str, Any]] = []
    joined = links[(links["site_a"] == site_id) | (links["site_b"] == site_id)]
    for link in joined.to_dict(orient="records"):
        other = str(link["site_b"] if link["site_a"] == site_id else link["site_a"])
        withheld = _withheld(tables, other)
        variants.append(
            {
                "site_id": None if withheld else other,
                "name": None if withheld else _spellings(tables, other)[0][0],
                "withheld": withheld,
                "max_score": float(link["max_score"]),
                "n_links": int(link["n_links"]),
                "n_trials": int((experience["site_id"] == other).sum()),
            }
        )
    variants.sort(key=lambda item: (-item["max_score"], item["site_id"] or ""))
    first_year, last_year = _years(mine["start_date"])
    start_years = mine["start_date"].dt.year
    trials = [
        {
            "nct_id": str(nct_id),
            "title": None if pd.isna(title) else str(title),
            "phase": str(phase),
            "start_year": None if pd.isna(year) else int(year),
            "status": None if pd.isna(status) else str(status),
        }
        for nct_id, title, phase, year, status in zip(
            mine["nct_id"],
            mine["brief_title"],
            mine["phase"],
            start_years,
            mine["overall_status"],
            strict=True,
        )
    ]
    return {
        "site_id": site_id,
        "name": spellings[0][0],
        "key": key,
        "lower_bounds": key == B2,
        "placeholder": site_id in set(placeholder_shaped_sites(tables.sites)),
        "possible_mixture": int(row["strict_groups"]) > 1,
        "strict_groups": int(row["strict_groups"]),
        "n_spellings": len(spellings),
        "spellings": [
            {"name": None if has_person_title(name) else name, "occurrences": occurrences}
            for name, occurrences in spellings
        ],
        "variants": variants,
        "n_trials": len(mine),
        "first_year": first_year,
        "last_year": last_year,
        "trials": trials,
    }


def cautions(pipeline_manifest: Mapping[str, Any], key: str) -> list[dict[str, Any]]:
    """Return the three cautions every page states, as data (ADR-018).

    Args:
        pipeline_manifest: The manifest of the Bronze pipeline run.
        key: The site key the tables were built with.

    Returns:
        Three entries, in order: ``experience`` (experience is not performance);
        ``site_key``, with the ``key`` that says what a site is; and ``cohort``, with the
        ``coverage`` of the facility rows and the ``snapshot_id`` of the data.

    Raises:
        ValueError: if the key is not a known one.
    """
    _check_key(key)
    return [
        {"code": EXPERIENCE},
        {"code": SITE_KEY, "key": key},
        {
            "code": COHORT,
            "coverage": float(pipeline_manifest["coverage"]),
            "snapshot_id": str(pipeline_manifest["source"]["snapshot_id"]),
        },
    ]


def provenance(
    pipeline_manifest: Mapping[str, Any], resolution_manifest: Mapping[str, Any]
) -> dict[str, Any]:
    """Return what the attribution of a page states: the data, the model and the key.

    Args:
        pipeline_manifest: The manifest of the Bronze pipeline run.
        resolution_manifest: The manifest of the resolution the tables come from.

    Returns:
        ``snapshot_id``, the date ClinicalTrials.gov processed the data (ADR-014);
        ``champion_version`` and ``champion_family``; and ``key``.
    """
    champion = resolution_manifest["champion"]
    return {
        "snapshot_id": str(pipeline_manifest["source"]["snapshot_id"]),
        "champion_version": int(champion["version"]),
        "champion_family": str(champion["family"]),
        "key": str(resolution_manifest["key"]),
    }
