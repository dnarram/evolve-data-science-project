"""Synthetic tables for the front end's tests: invented hospitals, every state a page shows."""

import dataclasses
import json

import pandas as pd

from siteforge.api.pages import Links
from siteforge.api.views import Tables

# site_id: (canonical name, raw spellings with their occurrences, strict groups)
SITES: dict[str, tuple[str, dict[str, int], int]] = {
    "hospital-universitario-norte": (
        "hospital universitario norte",
        {"Hospital Universitario Norte": 9, "H.U. Norte": 4, "Hosp. Univ. Norte": 1},
        1,
    ),
    "clinica-del-mar-ficticia": (
        "clinica del mar ficticia",
        {"Clínica del Mar Ficticia": 5, "Institut del Mar Ficticio": 2},
        2,  # held together by a weak link: a possible mixture
    ),
    "hospital-dr-ficticio": ("hospital dr ficticio", {"Hospital Dr. Ficticio": 3}, 1),  # withheld
    "facility-1": ("facility 1", {"Facility 1": 2}, 1),  # placeholder-shaped
    "instituto-oncologico-norte": (
        "instituto oncologico norte",
        {"Instituto Oncológico Norte": 2},
        1,
    ),
    "centro-sur": (
        "centro sur",
        {"Centro Sur": 6, "Centro Sur, Dra. Inventada": 1},  # one titled spelling inside
        1,
    ),
}

# nct_id: (title, status, phase, start date, own MeSH term)
TRIALS: dict[str, tuple[str | None, str, str, str | None, str]] = {
    "NCT00000001": ("Estudio A de mama", "COMPLETED", "PHASE2", "2012-03-01", "Breast Neoplasms"),
    "NCT00000002": (
        "Estudio B de mama",
        "TERMINATED",
        "PHASE1/PHASE2",
        "2015-06-01",
        "Breast Neoplasms",
    ),
    "NCT00000003": ("Estudio C de mama", "COMPLETED", "PHASE3", "2019-01-15", "Breast Neoplasms"),
    "NCT00000004": (
        "Estudio D de mama",
        "ACTIVE_NOT_RECRUITING",
        "PHASE3",
        "2021-09-01",
        "Breast Neoplasms",
    ),
    "NCT00000005": ("Estudio E de pulmón", "COMPLETED", "PHASE2", "2014-02-01", "Lung Neoplasms"),
    "NCT00000006": (None, "SUSPENDED", "NA", None, "Breast Neoplasms"),
}

# site_id: the trials it took part in
EXPERIENCE: dict[str, tuple[str, ...]] = {
    "hospital-universitario-norte": (
        "NCT00000001",
        "NCT00000002",
        "NCT00000003",
        "NCT00000004",
        "NCT00000005",
    ),
    "clinica-del-mar-ficticia": ("NCT00000001", "NCT00000003", "NCT00000006"),
    "hospital-dr-ficticio": ("NCT00000002", "NCT00000003"),
    "facility-1": ("NCT00000004",),
    "instituto-oncologico-norte": ("NCT00000003",),
    "centro-sur": ("NCT00000005",),
}

PIPELINE_MANIFEST = {
    "coverage": 0.705732,
    "source": {"snapshot_id": "2026-12-09T10:00:05"},
    "tables": {"silver/trials": {"rows": len(TRIALS)}},
}
RESOLUTION_MANIFEST = {
    "champion": {"version": 2, "role": "trained", "family": "logistic"},
    "key": "b2",
    "withdrawn_trials_excluded": 24,
}


def tables() -> Tables:
    """Return the synthetic tables, typed as the contracts type the real ones."""
    sites = pd.DataFrame(
        [
            {"site_id": site_id, "canonical_name": canonical, "n_variants": len(spellings),
             "variants": json.dumps(sorted(spellings), ensure_ascii=False), "strict_groups": groups}
            for site_id, (canonical, spellings, groups) in sorted(SITES.items())
        ]
    )  # fmt: skip
    site_names = pd.DataFrame(
        [
            {"name": name, "occurrences": occurrences}
            for _, spellings, _ in SITES.values()
            for name, occurrences in spellings.items()
        ]
    )
    trials = pd.DataFrame(
        [
            {"nct_id": nct_id, "brief_title": title, "overall_status": status, "phase": phase,
             "start_date": pd.Timestamp(start) if start else pd.NaT}
            for nct_id, (title, status, phase, start, _) in TRIALS.items()
        ]
    )  # fmt: skip
    conditions = pd.DataFrame(
        [
            {"nct_id": nct_id, "mesh_term": term, "source": source}
            for nct_id, (_, _, _, _, own) in TRIALS.items()
            for term, source in ((own, "mesh"), ("Neoplasms", "ancestor"))
        ]
    )
    start = trials.set_index("nct_id")["start_date"]
    phase = trials.set_index("nct_id")["phase"]
    experience = pd.DataFrame(
        [
            {"site_id": site_id, "nct_id": nct_id, "start_date": start[nct_id],
             "phase": phase[nct_id]}
            for site_id, nct_ids in sorted(EXPERIENCE.items())
            for nct_id in nct_ids
        ]
    )  # fmt: skip
    links = pd.DataFrame(
        {"site_a": ["hospital-universitario-norte", "hospital-dr-ficticio"],
         "site_b": ["instituto-oncologico-norte", "hospital-universitario-norte"],
         "n_links": [1, 1], "max_score": [0.912, 0.655]}
    )  # fmt: skip
    return Tables(sites, links, experience, conditions, trials, site_names)


def links(detail_of: tuple[str, ...] = tuple(SITES)) -> Links:
    """Return links as a static mockup has them: files beside the page."""

    def added(purposes: tuple[str, ...] | list[str]) -> str:
        return "".join(f"-{purpose.lower()}" for purpose in purposes)

    return Links(
        home="index.html",
        stylesheet="siteforge.css",
        search=lambda term, phase, purposes=(): (
            f"buscar-{term}-{phase or 'todas'}{added(purposes)}.html"
        ),
        site=lambda site_id, term, phase, purposes=(): (
            f"centro-{site_id}{added(purposes)}.html" if site_id in detail_of else None
        ),
        shortlist=lambda term, phase, purposes=(): f"lista{added(purposes)}.csv",
    )


# Version 3's additions to the same invented hospitals: each trial's purpose and the names the
# site carries in it, each site's municipalities and registered names (phase 335).
PURPOSES: dict[str, str | None] = {
    "NCT00000001": "TREATMENT",
    "NCT00000002": "SUPPORTIVE_CARE",  # counted only when selected
    "NCT00000003": None,  # no purpose stated: counted by default
    "NCT00000004": "SCREENING",  # never counted
    "NCT00000005": "TREATMENT",
    "NCT00000006": "OTHER",
}
TIER: dict[str | None, str] = {
    "TREATMENT": "counted",
    None: "counted",
    "OTHER": "counted",
    "SUPPORTIVE_CARE": "on_selection",
    "SCREENING": "never",
}
# site_id: (municipality, rows), the first the main one; "" names the rows with none known.
MUNICIPALITIES: dict[str, tuple[tuple[str, str, int], ...]] = {
    "hospital-universitario-norte": (
        ("28079", "Madrid", 60),
        ("28007", "Alcorcón", 30),
        ("", "", 4),
    ),
    "clinica-del-mar-ficticia": (
        ("08019", "Barcelona", 40),
        ("08101", "L'Hospitalet de Llobregat", 1),
    ),
    "hospital-dr-ficticio": (("46250", "València", 5),),
    "facility-1": (("", "", 2),),
    "instituto-oncologico-norte": (("28079", "Madrid", 3),),
    "centro-sur": (("41091", "Sevilla", 7),),
}
RESOLUTION_MANIFEST_V3 = RESOLUTION_MANIFEST | {
    "champion": {"version": 3, "role": "trained", "family": "logistic"},
    "key": "c3",
    "version": 3,
    "trials_by_tier": {"counted": 4, "on_selection": 1, "never": 1},
}
EVALUATION = {"version": 3, "precision": 0.702, "recall": 0.738, "names": 375}


def tables_v3() -> Tables:
    """Return the synthetic tables as version 3 builds them: tiers, places and names."""
    base = tables()
    experience = base.site_experience.copy()
    purposes = [PURPOSES[str(nct_id)] for nct_id in experience["nct_id"]]
    experience["purpose"] = pd.Series(purposes, index=experience.index, dtype=object)
    experience["tier"] = [TIER[purpose] for purpose in purposes]
    experience["names"] = [
        json.dumps(sorted(SITES[site][1])[:1], ensure_ascii=False) for site in experience["site_id"]
    ]
    municipalities = pd.DataFrame(
        [
            {"site_id": site_id, "municipality_code": code, "municipality": name, "rows": rows}
            for site_id, places in sorted(MUNICIPALITIES.items())
            for code, name, rows in places
        ]
    )
    registered = pd.DataFrame(
        [
            {"site_id": site_id, "name": name, "municipality": MUNICIPALITIES[site_id][0][1],
             "trials": len(EXPERIENCE[site_id]), "rows": occurrences}
            for site_id, (_, spellings, _) in sorted(SITES.items())
            for name, occurrences in spellings.items()
        ]
    )  # fmt: skip
    return dataclasses.replace(
        base,
        site_experience=experience,
        site_municipalities=municipalities,
        site_registered_names=registered,
    )
