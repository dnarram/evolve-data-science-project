"""Resolved sites and the experience profile: the product's output (phase 110, ADR-009).

The champion's links are turned into resolved sites for the whole cohort, and the profile
says, for an indication, which resolved sites took part in which trials. The tables here are
model output and live outside Gold, which stays a function of the source alone: Gold's
``site_trials.site_key`` remains the normalized name, and ``site_resolution`` maps it to a
site.

Experience is not performance (ADR-013): the profile states where a site has worked and in
which trials, not how many patients it will recruit.
"""

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any, Final

import pandas as pd

from siteforge.datasets.io import table_fingerprint
from siteforge.entity_resolution.blocking import name_records
from siteforge.entity_resolution.cluster import (
    B2,
    C0,
    Scorer,
    build_site_table,
    resolve,
    score_candidates,
)
from siteforge.ingestion.quality import PERSON_NAME_PLACEHOLDER, has_person_title

# Primary key of each table of the resolution, which also orders its rows for fingerprinting.
RESOLUTION_KEYS: Final[dict[str, tuple[str, ...]]] = {
    "site_resolution": ("site_key",),
    "sites": ("site_id",),
    "site_links": ("site_a", "site_b"),
    "site_experience": ("site_id", "nct_id"),
}
EXPERIENCE_COLUMNS: Final[tuple[str, ...]] = ("site_id", "nct_id", "start_date", "phase")
PROFILE_COLUMNS: Final[tuple[str, ...]] = ("site_id", "canonical_name", "n_trials", "nct_ids")
# The shape of a placeholder that ADR-016's closed list does not flag, such as "Facility 1".
# It is used only to count and to mark: no name is ever filtered with it.
PLACEHOLDER_SHAPE: Final[re.Pattern[str]] = re.compile(
    r"^\s*facility\s*#?\s*\d+\s*$|research facility\s*$", re.IGNORECASE
)
OWN_TERM: Final[str] = "mesh"
# The status the registry gives a trial that was registered with its sites and never
# enrolled anyone. Such a trial is not experience (ADR-013, amended 2026-12-14).
WITHDRAWN: Final[str] = "WITHDRAWN"
WITHHELD_SITE: Final[str] = "[withheld]"
SHOWN_IDENTIFIERS: Final[int] = 5


def build_resolution(
    site_names: pd.DataFrame,
    facility_rows: pd.DataFrame,
    scorer: Scorer,
    aliases: Mapping[str, str],
    linkage: str = C0,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return the resolved tables for every name that is neither blank nor masked.

    Args:
        site_names: The Gold table of the same name.
        facility_rows: The Silver table of the same name; it supplies each name's cities.
        scorer: The champion: the trained classifier, or baseline B3 behind its interface.
        aliases: The campus dictionary: institute token to hospital token.
        linkage: The site key, one of
            :data:`siteforge.entity_resolution.cluster.LINKAGES` (ADR-013).

    Returns:
        ``site_resolution``, one row per site key of Gold with its ``site_id``; ``sites``,
        one row per resolved site with ``canonical_name``, ``n_variants``, ``variants`` (the
        raw names as a JSON array) and ``strict_groups``; and ``site_links``, the pairs of
        sites that may be one hospital. A site with more than one strict group is a
        possible mixture.
    """
    records = name_records(site_names, facility_rows)
    resolved = resolve(records, score_candidates(records, scorer), scorer, aliases, linkage=linkage)
    clusters = resolved.clusters
    resolution = pd.DataFrame(
        {"site_key": list(clusters), "site_id": list(clusters.values())}, dtype="string"
    ).sort_values("site_key", ignore_index=True)
    named = site_names[~site_names["is_masked"]]
    raw_to_normalized = dict(zip(named["name"], named["name_normalized"], strict=True))
    table = build_site_table(clusters, raw_to_normalized)
    sites = pd.DataFrame(
        {
            "site_id": table["site_id"].astype("string"),
            "canonical_name": table["canonical_name"].astype("string"),
            "n_variants": table["n_variants"].astype("int64"),
            "variants": table["variants"]
            .map(lambda raws: json.dumps(raws, ensure_ascii=False))
            .astype("string"),
            "strict_groups": table["site_id"].map(resolved.strict_groups).astype("int64"),
        }
    )
    return resolution, sites, resolved.site_links


def withdrawn_trials(site_trials: pd.DataFrame, trials: pd.DataFrame) -> set[str]:
    """Return the withdrawn trials that have a site: those the experience leaves out.

    The rule reads the status the registry publishes, never an enrollment of zero. A trial
    terminated early did enrol, and is not one of these.

    Args:
        site_trials: The Gold table of the same name.
        trials: The Silver table of the same name; it supplies each trial's status.

    Returns:
        The identifiers of the trials of ``site_trials`` whose status is ``WITHDRAWN``.
    """
    withdrawn = set(trials.loc[trials["overall_status"] == WITHDRAWN, "nct_id"])
    return {str(nct_id) for nct_id in set(site_trials["nct_id"]) & withdrawn}


def build_site_experience(
    site_trials: pd.DataFrame, site_resolution: pd.DataFrame, trials: pd.DataFrame
) -> pd.DataFrame:
    """Return one row per resolved site and trial, withdrawn trials left out.

    Two site keys of one trial that resolve to one site count once. A trial the registry
    gives as withdrawn is in no site's experience (ADR-013).

    Args:
        site_trials: The Gold table of the same name.
        site_resolution: Output of :func:`build_resolution`.
        trials: The Silver table of the same name; it supplies each trial's status.

    Returns:
        The columns of :data:`EXPERIENCE_COLUMNS`, ordered by site and trial.

    Raises:
        ValueError: if a site key of ``site_trials`` has no resolved site.
    """
    site_of = site_resolution.set_index("site_key")["site_id"]
    site_id = site_trials["site_key"].map(site_of)
    if site_id.isna().any():
        missing = sorted(set(site_trials.loc[site_id.isna(), "site_key"]))[:5]
        raise ValueError(f"site keys with no resolved site, such as {missing}")
    resolved = site_trials.assign(site_id=site_id.astype("string"))
    resolved = resolved[~resolved["nct_id"].isin(withdrawn_trials(site_trials, trials))]
    resolved = resolved.drop_duplicates(["site_id", "nct_id"])
    ordered = resolved.sort_values(["site_id", "nct_id"], ignore_index=True)
    return ordered[list(EXPERIENCE_COLUMNS)]


def withdrawn_effect(
    site_trials: pd.DataFrame,
    site_resolution: pd.DataFrame,
    trials: pd.DataFrame,
    trial_conditions: pd.DataFrame,
    mesh_term: str,
) -> dict[str, int]:
    """Return what leaving withdrawn trials out changes for the sites of an indication.

    It counts each site's trials twice, with and without the withdrawn ones, from the same
    tables and the same resolution: the difference is the rule's effect and nothing else.

    Args:
        site_trials: The Gold table of the same name.
        site_resolution: Output of :func:`build_resolution`.
        trials: The Silver table of the same name; it supplies each trial's status.
        trial_conditions: The Gold table of the same name.
        mesh_term: The indication; a trial is in it when it carries the term.

    Returns:
        ``sites_before`` and ``trials_before``, counting withdrawn trials; ``sites_after``
        and ``trials_after``, leaving them out; ``withdrawn_trials``, those of the
        indication; ``sites_changed``, the sites whose count differs; ``sites_left``, those
        of them left with no trial; and ``largest_change``, the most trials one site loses.
    """
    in_indication = set(trial_conditions.loc[trial_conditions["mesh_term"] == mesh_term, "nct_id"])
    site_of = site_resolution.set_index("site_key")["site_id"]
    rows = site_trials[site_trials["nct_id"].isin(in_indication)]
    rows = rows.assign(site_id=rows["site_key"].map(site_of)).drop_duplicates(["site_id", "nct_id"])
    kept = rows[~rows["nct_id"].isin(withdrawn_trials(site_trials, trials))]
    before = rows.groupby("site_id")["nct_id"].nunique()
    after = kept.groupby("site_id")["nct_id"].nunique().reindex(before.index, fill_value=0)
    lost = before - after
    return {
        "sites_before": len(before),
        "trials_before": int(rows["nct_id"].nunique()),
        "sites_after": int((after > 0).sum()),
        "trials_after": int(kept["nct_id"].nunique()),
        "withdrawn_trials": int(rows["nct_id"].nunique() - kept["nct_id"].nunique()),
        "sites_changed": int((lost > 0).sum()),
        "sites_left": int((after == 0).sum()),
        "largest_change": int(lost.max()) if len(lost) else 0,
    }


def example_indication(trial_conditions: pd.DataFrame, cohort_term: str) -> str:
    """Return the indication of the committed example, by a rule fixed before any run.

    Args:
        trial_conditions: The Gold table of the same name.
        cohort_term: The term that defines the cohort, which every trial carries.

    Returns:
        The term that most trials carry as their own (``source == "mesh"``), other than the
        cohort's; ties go to the first in alphabetical order.

    Raises:
        ValueError: if no trial carries another term of its own.
    """
    own = trial_conditions[
        (trial_conditions["source"] == OWN_TERM) & (trial_conditions["mesh_term"] != cohort_term)
    ]
    if own.empty:
        raise ValueError(f"no trial carries a term of its own other than {cohort_term!r}")
    trials = own.groupby("mesh_term")["nct_id"].nunique()
    return str(min(trials.index, key=lambda term: (-int(trials[term]), term)))


def experience_profile(
    site_experience: pd.DataFrame,
    trial_conditions: pd.DataFrame,
    sites: pd.DataFrame,
    mesh_term: str,
    phase: str | None = None,
) -> pd.DataFrame:
    """Return, per site with a trial in the indication, its name, its trials and their NCT ids.

    Args:
        site_experience: Output of :func:`build_site_experience`.
        trial_conditions: The Gold table of the same name.
        sites: The second output of :func:`build_resolution`.
        mesh_term: The indication; a trial is in it when it carries the term, as its own
            or as an ancestor.
        phase: Optional phase, such as ``"PHASE2"``; a trial of phases 1 and 2 is in both.

    Returns:
        The columns of :data:`PROFILE_COLUMNS`, ordered by ``n_trials`` descending, then
        ``site_id``. ``nct_ids`` is the sorted list of the trials behind ``n_trials``.
    """
    in_indication = set(trial_conditions.loc[trial_conditions["mesh_term"] == mesh_term, "nct_id"])
    rows = site_experience[site_experience["nct_id"].isin(in_indication)]
    if phase is not None:
        # astype(bool): on no row, the mask must still select rows, not columns.
        in_phase = rows["phase"].map(lambda value: phase in str(value).split("/"))
        rows = rows[in_phase.astype(bool)]
    name_of = sites.set_index("site_id")["canonical_name"]
    profile = [
        {
            "site_id": str(site_id),
            "canonical_name": str(name_of[site_id]),
            "n_trials": int(trials.nunique()),
            "nct_ids": sorted(set(trials)),
        }
        for site_id, trials in rows.groupby("site_id")["nct_id"]
    ]
    table = pd.DataFrame(profile, columns=list(PROFILE_COLUMNS))
    ordered = table.sort_values(["n_trials", "site_id"], ascending=[False, True])
    return ordered.reset_index(drop=True)


def placeholder_shaped_sites(sites: pd.DataFrame) -> list[str]:
    """Return the sites whose every variant has the shape of an unflagged placeholder.

    ADR-016's list of placeholders is closed, so a name such as "Facility 1" counts as a name
    and may come out as a site. Such sites are declared, never filtered.

    Args:
        sites: The second output of :func:`build_resolution`.

    Returns:
        Their identifiers, sorted.
    """
    shaped = sites["variants"].map(
        lambda text: all(PLACEHOLDER_SHAPE.search(raw) for raw in json.loads(text))
    )
    return sorted(sites.loc[shaped, "site_id"])


def resolution_manifest(
    tables: Mapping[str, pd.DataFrame],
    champion: Mapping[str, Any],
    snapshot_id: str,
    mesh_term: str,
    profile: pd.DataFrame,
    key: str,
    withdrawn_excluded: int,
) -> dict[str, Any]:
    """Return the manifest that pins a resolution: what was built, with what, from what.

    Args:
        tables: ``site_resolution``, ``sites``, ``site_links`` and ``site_experience``.
        champion: The champion's ``version``, ``role`` and ``family``.
        snapshot_id: The data timestamp of the Bronze extract.
        mesh_term: The indication of the example.
        profile: Output of :func:`experience_profile` for it.
        key: The site key the tables were built with, one of ADR-013's.
        withdrawn_excluded: How many withdrawn trials with a site the experience left out.

    Returns:
        Rows and fingerprint of each table; the site key and the champion; the snapshot;
        the number of resolved sites, the variants of the largest, the sites flagged as a
        possible mixture and the placeholder-shaped sites; and the example's indication with
        its sites and trials. No clock time and no path.
    """
    sites = tables["sites"]
    return {
        "snapshot_id": snapshot_id,
        "key": key,
        "champion": {key: champion[key] for key in ("version", "role", "family")},
        "tables": {
            name: {
                "rows": len(frame),
                "fingerprint": table_fingerprint(frame, RESOLUTION_KEYS[name]),
            }
            for name, frame in tables.items()
        },
        "sites": len(sites),
        "site_keys": len(tables["site_resolution"]),
        "largest_site_variants": int(sites["n_variants"].max()) if len(sites) else 0,
        "possible_mixtures": int((sites["strict_groups"] > 1).sum()),
        "withdrawn_trials_excluded": withdrawn_excluded,
        "placeholder_shaped_sites": len(placeholder_shaped_sites(sites)),
        "example": {
            "mesh_term": mesh_term,
            "sites": len(profile),
            "trials": len({nct for ncts in profile["nct_ids"] for nct in ncts}),
        },
    }


def _identifiers(nct_ids: Sequence[str]) -> str:
    shown = ", ".join(nct_ids[:SHOWN_IDENTIFIERS])
    rest = len(nct_ids) - SHOWN_IDENTIFIERS
    return f"{shown} and {rest} more" if rest > 0 else shown


def _uncertainty(groups: int, variants: int) -> str:
    notes = ["possible mixture"] if groups > 1 else []
    if variants:
        notes.append(f"{variants:,} possible unmerged variant{'s' if variants > 1 else ''}")
    return "; ".join(notes) or "—"


def render_profile(
    profile: pd.DataFrame,
    sites: pd.DataFrame,
    site_links: pd.DataFrame,
    manifest: Mapping[str, Any],
    top: int,
) -> str:
    """Render the example profile as Markdown, with its attribution and its cautions.

    The table follows ADR-013: it has no rank, it is ordered by trials and says that this
    is not a ranking, and each row states its uncertainty in words. Under B2 a hospital
    written in several ways is several rows, so every count is a lower bound.

    A name with a physician's title is withheld, and so is its site identifier (ADR-015). The
    identifier is the slug of the member with most occurrences, not always of the name shown,
    so both are checked: a titled identifier withholds the row too. A listed site whose every
    variant has the shape of an unflagged placeholder is marked.

    Args:
        profile: Output of :func:`experience_profile`.
        sites: The second output of :func:`build_resolution`.
        site_links: Its third output.
        manifest: Output of :func:`resolution_manifest`.
        top: How many sites to list.

    Returns:
        The report.
    """
    placeholders = set(placeholder_shaped_sites(sites))
    champion, example, key = manifest["champion"], manifest["example"], manifest["key"]
    groups = sites.set_index("site_id")["strict_groups"]
    variants = pd.concat([site_links["site_a"], site_links["site_b"]]).value_counts()
    trials = "Trials (at least)" if key == B2 else "Trials"
    rows = [
        f"| Site | Site identifier | {trials} | Uncertainty | NCT identifiers |",
        "|---|---|---|---|---|",
    ]
    marked = False
    for row in profile.head(top).to_dict(orient="records"):
        titled = has_person_title(str(row["canonical_name"])) or has_person_title(
            str(row["site_id"]).replace("-", " ")
        )
        name = PERSON_NAME_PLACEHOLDER if titled else str(row["canonical_name"])
        site_id = WITHHELD_SITE if titled else f"`{row['site_id']}`"
        if row["site_id"] in placeholders:
            name, marked = f"{name} †", True
        doubt = _uncertainty(int(groups[row["site_id"]]), int(variants.get(row["site_id"], 0)))
        rows.append(
            f"| {name} | {site_id} | {row['n_trials']:,} | {doubt} | "
            f"{_identifiers(row['nct_ids'])} |"
        )
    if key == B2:
        order = (
            "A hospital written in several ways appears in several rows: see its possible "
            "unmerged variants."
        )
        what_a_site_is = (
            "- **A site is a normalized name.** Two spellings are one site only when they "
            "reduce to the same normalized name. The model merges nothing: it proposes the "
            "possible unmerged variants, which `site_links` holds."
        )
    else:
        order = "Each count depends on which names the model has joined: see each site's spellings."
        what_a_site_is = (
            "- **A site is the model's answer.** Two names are one site because the classifier "
            "and the clustering say so; the evaluation report gives how often they are right."
        )
    lines = [
        "# Experience profile: an example of the product's output",
        "",
        "Generated by `scripts/build_experience_profile.py`. Do not edit by hand.",
        "",
        "- Data: ClinicalTrials.gov, a United States Government database (U.S. National Library "
        f"of Medicine), as processed by ClinicalTrials.gov on {manifest['snapshot_id']}. "
        "Modifications: records restricted to the cohort's trials and to the requested fields; "
        "no value changed. Used under the ClinicalTrials.gov Terms and Conditions.",
        f"- Sites resolved with registry version {champion['version']} (`{champion['family']}`, "
        f"{champion['role']}), the champion when the evaluation ran (ADR-017).",
        f"- Site key: **{key.upper()}**, of the four that ADR-013 names.",
        "",
        "## The question",
        "",
        "Given an indication, which Spanish sites have demonstrable experience in similar "
        "trials, and which trials prove it? (ADR-013)",
        "",
        "The indication of this example was fixed by rule before the run: "
        f"**{example['mesh_term']}**, the term that most trials of the cohort carry as "
        "their own. "
        f"{example['sites']:,} resolved sites took part in {example['trials']:,} trials of it.",
        "",
        f"## The {min(top, len(profile))} sites with most trials",
        "",
        f"Ordered by demonstrated trials; not a ranking of sites. {order}",
        "",
        *rows,
        "",
        f"Each row lists the first {SHOWN_IDENTIFIERS} identifiers; the table `site_experience` "
        "holds every one.",
        "",
        "## The resolution behind it",
        "",
        f"{manifest['site_keys']:,} normalized names resolve to {manifest['sites']:,} sites; the "
        f"largest site gathers {manifest['largest_site_variants']:,} spellings. "
        f"{manifest['possible_mixtures']:,} sites are flagged as a possible mixture, and "
        f"{len(site_links):,} pairs of sites may be one hospital.",
        "",
        "## How to read it",
        "",
        "- **Experience is not performance.** The profile says where a site has worked and in "
        "which trials. It does not say how many patients the site recruited or will recruit.",
        "- **The cohort is partial.** It holds interventional trials started from 2010 with "
        "actual enrollment and a completion date, so ongoing experience is missing.",
        "- **Not every row belongs to a site.** Facility rows with a blank name or a sponsor "
        "placeholder identify no site and are in no profile (ADR-016).",
        f"- **Withdrawn trials are not counted.** {manifest['withdrawn_trials_excluded']:,} "
        "trials of the cohort with an identified site were withdrawn before enrolling anyone, "
        "by the status the registry gives them, and are in no profile. A trial terminated "
        "early did enrol, and is counted (ADR-013).",
        f"- **Placeholders the list does not flag.** {manifest['placeholder_shaped_sites']:,} "
        'resolved sites are made only of names shaped like "Facility 1", which state no '
        "institution but are not in ADR-016's closed list. They are counted here, not "
        "filtered" + (", and marked † above." if marked else "; none is listed above."),
        what_a_site_is,
        "",
    ]
    return "\n".join(lines)
