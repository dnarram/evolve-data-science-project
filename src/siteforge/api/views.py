"""Views: from the resolved tables to the plain data a page shows (phase 124, ADR-018).

Every function here is pure. It reads tables and returns dictionaries, lists, numbers and
codes; it writes no sentence a user reads, which is the templates' work. What a page may
show is decided here, so that it is decided once and tested: the order of the sites, what
counts as uncertain, and which names are withheld (ADR-015, amended 2026-12-21).
"""

import json
from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from functools import cached_property
from typing import Any, Final

import pandas as pd

from siteforge.api.titled import Phrases, is_withheld
from siteforge.datasets.contracts import PURPOSE_TIERS
from siteforge.datasets.experience import experience_profile, placeholder_shaped_sites
from siteforge.entity_resolution.cluster import B2, LINKAGES
from siteforge.entity_resolution.cluster_v3 import C3

# The site keys a store may have been built with: version 2's four, and version 3's.
SITE_KEYS: Final[tuple[str, ...]] = (*LINKAGES, C3)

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
# The shortest word of a search that is worth matching on its own.
MIN_WORD: Final[int] = 3

# The cautions every page states (ADR-018, and phase 335's A2), in the order of the harm each
# prevents (the domain review of 2026-12-17): how a site is grouped comes first.
SITE_KEY: Final[str] = "site_key"
EXPERIENCE: Final[str] = "experience"
SPONSOR_LIST: Final[str] = "sponsor_list"
MASKING: Final[str] = "masking"
SIMILAR: Final[str] = "similar"
BASKET: Final[str] = "basket"
TIERS: Final[str] = "tiers"
COHORT: Final[str] = "cohort"
WITHDRAWN: Final[str] = "withdrawn"

# The purpose tiers of version 3 (ADR-013, amended 2026-12-16), and the purposes a reader may
# add to the count; the others of their tier are counted always, or never.
COUNTED, ON_SELECTION, NEVER = PURPOSE_TIERS
SELECTABLE_PURPOSES: Final[tuple[str, ...]] = ("SUPPORTIVE_CARE", "PREVENTION", "DIAGNOSTIC")
# A second municipality that holds this share of a row's located rows puts the row's
# municipalities in the results table, the convention of phase 325's record for provinces.
SECOND_PLACE_SHARE: Final[float] = 0.05
# How many municipalities a row of the results table names before "and N more".
SHOWN_PLACES: Final[int] = 3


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
        site_municipalities: Version 3's: each site's municipalities with their rows, code
            ``""`` for the rows whose city names none; ``None`` for version 2.
        site_registered_names: Version 3's: each site's names as registered, with their
            rows, trials and main municipality; ``None`` for version 2.
        titled_hospitals: The phrases of the hospitals whose official name carries a title,
            which are shown (ADR-015, amended 2026-12-21); empty withholds every titled name.
    """

    sites: pd.DataFrame
    site_links: pd.DataFrame
    site_experience: pd.DataFrame
    trial_conditions: pd.DataFrame
    trials: pd.DataFrame
    site_names: pd.DataFrame
    site_municipalities: pd.DataFrame | None = None
    site_registered_names: pd.DataFrame | None = None
    titled_hospitals: Phrases = frozenset()

    @cached_property
    def spellings(self) -> dict[str, list[tuple[str, int]]]:
        """Each site's raw spellings with their occurrences, the most frequent first.

        Built once for the tables and kept: a search reads it for every row it shows.
        """
        occurrences = dict(
            zip(self.site_names["name"], self.site_names["occurrences"], strict=True)
        )
        return {
            str(site_id): sorted(
                ((str(raw), int(occurrences.get(raw, 0))) for raw in json.loads(variants)),
                key=lambda item: (-item[1], item[0]),
            )
            for site_id, variants in zip(self.sites["site_id"], self.sites["variants"], strict=True)
        }

    @cached_property
    def places(self) -> dict[str, tuple[tuple[dict[str, Any], ...], int]] | None:
        """Each site's recognised municipalities, most rows first, and its rows with none.

        Version 3's; ``None`` for version 2. Built once for the tables and kept, as
        :attr:`spellings` is.
        """
        if self.site_municipalities is None:
            return None
        known: dict[str, list[tuple[str, int]]] = {}
        unknown: Counter[str] = Counter()
        table = self.site_municipalities
        columns = ("site_id", "municipality_code", "municipality", "rows")
        for site_id, code, name, rows in zip(*(table[column] for column in columns), strict=True):
            if code == "":
                unknown[str(site_id)] += int(rows)
            else:
                known.setdefault(str(site_id), []).append((str(name), int(rows)))
        return {
            site_id: (
                tuple(
                    {"name": name, "rows": rows}
                    for name, rows in sorted(
                        known.get(site_id, []), key=lambda item: (-item[1], item[0])
                    )
                ),
                unknown[site_id],
            )
            for site_id in {*known, *unknown}
        }

    @cached_property
    def withheld(self) -> frozenset[str]:
        """The sites that are withheld: the name or the identifier carries a title (ADR-015).

        A listed hospital's name is not withheld (:func:`siteforge.api.titled.is_withheld`).
        Built once for the tables and kept, as :attr:`spellings` is.
        """
        canonical = dict(zip(self.sites["site_id"], self.sites["canonical_name"], strict=True))
        return frozenset(
            site_id
            for site_id, spellings in self.spellings.items()
            if any(
                is_withheld(text, self.titled_hospitals)
                for text in (spellings[0][0], str(canonical[site_id]), site_id.replace("-", " "))
            )
        )


def check_purposes(purposes: Collection[str] | None) -> tuple[str, ...]:
    """Return the purposes a reader added to the count, in a fixed order, or refuse others.

    Args:
        purposes: The purposes selected, ``None`` or empty for none.

    Returns:
        The selected purposes, in the order of :data:`SELECTABLE_PURPOSES`.

    Raises:
        ValueError: if one is not selectable (ADR-018, amended 2026-12-16).
    """
    chosen = set(purposes or ())
    unknown = sorted(chosen - set(SELECTABLE_PURPOSES))
    if unknown:
        raise ValueError(f"purposes that cannot be selected: {', '.join(unknown)}")
    return tuple(purpose for purpose in SELECTABLE_PURPOSES if purpose in chosen)


def has_tiers(tables: "Tables") -> bool:
    """Return whether the experience carries each trial's purpose tier (version 3)."""
    return "tier" in tables.site_experience.columns


def counted_experience(experience: pd.DataFrame, purposes: Collection[str] = ()) -> pd.DataFrame:
    """Return the experience that counts: every tier counted by default, and those selected.

    Version 2's experience has no tiers, and all of it counts.

    Args:
        experience: The table ``site_experience``.
        purposes: The selectable purposes the reader added to the count.

    Returns:
        The rows that count.
    """
    if "tier" not in experience.columns:
        return experience
    tier = experience["tier"].astype(str)
    chosen = tier.eq(ON_SELECTION) & experience["purpose"].isin(list(purposes))
    return experience.loc[tier.eq(COUNTED) | chosen]


def _check_key(key: str) -> None:
    if key not in SITE_KEYS:
        raise ValueError(f"unknown site key {key!r}; expected one of {', '.join(SITE_KEYS)}")


def _places(tables: Tables, site_id: str) -> tuple[list[dict[str, Any]] | None, int | None]:
    """Return a site's recognised municipalities with their rows, most first, and the rest.

    Version 3 only (phase 335): ``(None, None)`` for a store with no such table.
    """
    if tables.places is None:
        return None, None
    places, unknown = tables.places.get(site_id, ((), 0))
    return [dict(place) for place in places], unknown


def _main_municipality(tables: Tables, site_id: str) -> str | None:
    """Return the municipality that holds most of a site's recognised rows, if any."""
    places, _ = _places(tables, site_id)
    return str(places[0]["name"]) if places else None


def _registry_names(
    tables: Tables, site_id: str, carried: Mapping[str, int] | None = None
) -> list[dict[str, Any]] | None:
    """Return a site's names as registered, the most trials first; titled ones withheld.

    Given ``carried``, the trials of a search under each name, each entry also gives its
    ``trials_in_search``, and those come first (the domain review of 2026-12-17).
    """
    if tables.site_registered_names is None:
        return None
    table = tables.site_registered_names
    mine = table.loc[table["site_id"] == site_id]
    entries = []
    for name, place, trials, rows in zip(
        mine["name"], mine["municipality"], mine["trials"], mine["rows"], strict=True
    ):
        entry: dict[str, Any] = {
            "name": None if is_withheld(str(name), tables.titled_hospitals) else str(name),
            "municipality": str(place) if place else None,
            "trials": int(trials),
            "rows": int(rows),
        }
        if carried is not None:
            entry["trials_in_search"] = int(carried.get(str(name), 0))
        entries.append(entry)
    in_search = carried is not None
    return sorted(
        entries,
        key=lambda item: (
            -item["trials_in_search"] if in_search else 0,
            -item["trials"],
            -item["rows"],
            item["name"] or "",
        ),
    )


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


def popular_indications(
    trial_conditions: pd.DataFrame,
    n: int = POPULAR,
    site_experience: pd.DataFrame | None = None,
    first_screen: Collection[str] | None = None,
) -> list[dict[str, Any]]:
    """Return the indications a first screen offers: those most trials carry as their own.

    The terms with most trials are the broad ancestors of the MeSH tree, such as the
    cohort's own term, which every trial carries; nobody looks for sites in them. So the
    offer is ordered by the trials that carry a term as their own, and leaves out a term
    that every trial of the cohort carries. Given the experience, it also leaves out a
    term that no site has: a first screen offers searches that find something.

    Args:
        trial_conditions: The Gold table of the same name.
        n: How many to offer.
        site_experience: The table of the same name; ``None`` offers every term.
        first_screen: The terms the first screen may offer, under ADR-018's rule (amended
            2026-12-15 and 2026-12-16), as the store computes them for version 3; ``None``
            keeps version 2's offer.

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
    with_sites = None
    if site_experience is not None:
        experienced = set(site_experience["nct_id"])
        carried = trial_conditions.loc[trial_conditions["nct_id"].isin(experienced), "mesh_term"]
        with_sites = set(carried)
    offered = [
        entry
        for entry in indication_catalogue(trial_conditions)
        if entry["trials"] < cohort
        and int(own.get(entry["mesh_term"], 0)) > 0
        and (with_sites is None or entry["mesh_term"] in with_sites)
        and (first_screen is None or entry["mesh_term"] in first_screen)
    ]
    offered.sort(key=lambda entry: (-int(own[entry["mesh_term"]]), entry["mesh_term"]))
    return offered[:n]


def _variant_counts(site_links: pd.DataFrame) -> pd.Series:
    counts: pd.Series = pd.concat([site_links["site_a"], site_links["site_b"]]).value_counts()
    return counts


def _years(dates: pd.Series) -> tuple[int | None, int | None]:
    years = dates.dropna().dt.year
    if years.empty:
        return None, None
    return int(years.min()), int(years.max())


def _check_phase(phase: str | None) -> None:
    if phase is not None and phase not in PHASES:
        raise ValueError(f"unknown phase {phase!r}; expected one of {', '.join(PHASES)}")


def _known_term(tables: Tables, typed: str) -> str | None:
    """Return a term as the catalogue spells it, matched without regard to case, or ``None``."""
    known = {str(term).casefold(): str(term) for term in tables.trial_conditions["mesh_term"]}
    return known.get(typed.strip().casefold())


def _trials_in(tables: Tables, term: str, phase: str | None) -> set[str]:
    """Return the trials of the cohort that carry a term and, if one is given, a phase."""
    conditions = tables.trial_conditions
    carrying = {str(nct) for nct in conditions.loc[conditions["mesh_term"] == term, "nct_id"]}
    if phase is None:
        return carrying
    phases = tables.trials.set_index("nct_id")["phase"]
    return {nct for nct in carrying if phase in str(phases.get(nct, "")).split("/")}


def suggest_terms(trial_conditions: pd.DataFrame, typed: str) -> list[str]:
    """Return the known terms closest to one that is not known, those with most trials first.

    A term is offered when it contains every word typed. If none does, the terms that
    contain any typed word of three letters or more are offered instead, so that "lung
    cancer" still leads to the lung terms.

    Args:
        trial_conditions: The Gold table of the same name.
        typed: What was typed.

    Returns:
        Up to :data:`SUGGESTIONS` terms.
    """
    words = typed.casefold().split()
    terms = [entry["mesh_term"] for entry in indication_catalogue(trial_conditions)]
    every = [term for term in terms if words and all(word in term.casefold() for word in words)]
    if every:
        return every[:SUGGESTIONS]
    long_words = [word for word in words if len(word) >= MIN_WORD]
    some = [term for term in terms if any(word in term.casefold() for word in long_words)]
    return some[:SUGGESTIONS]


def site_rows(
    tables: Tables,
    mesh_term: str | None,
    phase: str | None,
    key: str,
    purposes: Collection[str] | None = None,
    first_screen: Collection[str] | None = None,
) -> dict[str, Any]:
    """Return what the main screen shows for a search: its state and its rows of sites.

    The rows follow ADR-013: ordered by number of trials, ties by identifier, with no rank.
    Under B2 a hospital written in several ways is several rows, so ``lower_bounds`` is
    true and every count reads "at least". With version 3's tiers, a trial counts by its
    purpose (ADR-013, amended 2026-12-16), and the answer lists the trials left out.

    Args:
        tables: The tables.
        mesh_term: The indication typed, matched without regard to case; ``None`` or blank
            before any search.
        phase: One of :data:`PHASES`, or ``None`` for every phase.
        key: The site key the tables were built with, one of ADR-013's.
        purposes: The selectable purposes the reader adds to the count; version 3 only.
        first_screen: The terms the first screen may offer (version 3); ``None`` keeps
            version 2's offer, and says nothing of the term searched.

    Returns:
        ``state``, one of ``start``, ``unknown_term``, ``no_result`` and ``results``; the
        ``query`` as typed, with the term as the catalogue spells it once known; for an
        unknown term, ``suggestions``, from :func:`suggest_terms`; before any search,
        ``popular``, from :func:`popular_indications`; ``key`` and ``lower_bounds``;
        ``sites``, ``trials`` and ``largest``, the number of rows, of distinct trials behind
        them and the highest count; ``indication_trials``, every trial analysed in the
        indication and the phase, of which ``trials`` are those counted at a site that can
        be identified; ``sites_without_phase``, what the same indication gives with no phase
        filter; and ``rows``. A row has ``site_id`` and ``name``, both ``None`` when
        ``withheld``; ``n_trials``, ``first_year`` and ``last_year``; ``nct_ids``, every
        trial behind the count, the most recent start first and the undated last;
        ``n_spellings``; ``placeholder``; and ``unmerged_variants``. Version 3 adds
        ``tiers``, ``purposes``, ``outside_count`` (the trials at identified sites that do
        not count, by tier) and ``first_screen_term``; and to each row its
        ``municipalities``, ``rows_without_municipality``, ``places_shown`` (also true for
        the rows that share a name with another row, so that they can be told apart) and
        ``trial_details``.

    Raises:
        ValueError: if the phase, the key or a purpose is not a known one.
    """
    _check_key(key)
    _check_phase(phase)
    selected = check_purposes(purposes)
    tiers = has_tiers(tables)
    experience = counted_experience(tables.site_experience, selected)
    typed = (mesh_term or "").strip()
    result: dict[str, Any] = {
        "state": START,
        "query": {"mesh_term": typed, "phase": phase},
        "key": key,
        "lower_bounds": key == B2,
        "sites": 0,
        "trials": 0,
        "largest": 0,
        "indication_trials": 0,
        "sites_without_phase": 0,
        "suggestions": [],
        "popular": [],
        "rows": [],
    }
    if tiers:
        result |= {"tiers": True, "purposes": list(selected)}
    if not typed:
        offered = popular_indications(tables.trial_conditions, POPULAR, experience, first_screen)
        return result | {"popular": offered}
    term = _known_term(tables, typed)
    if term is None:
        suggestions = suggest_terms(tables.trial_conditions, typed)
        return result | {"state": UNKNOWN_TERM, "suggestions": suggestions}
    result["query"] = {"mesh_term": term, "phase": phase}
    searched = _trials_in(tables, term, phase)
    result["indication_trials"] = len(searched)
    if first_screen is not None:
        result["first_screen_term"] = term in first_screen
    everything = (experience, tables.trial_conditions, tables.sites)
    profile = experience_profile(*everything, term, phase)
    result["sites_without_phase"] = len(experience_profile(*everything, term))
    if tiers:
        result["outside_count"] = _outside_count(tables.site_experience, experience, searched)
    if profile.empty:
        return result | {"state": NO_RESULT}

    in_term = experience[
        experience["nct_id"].isin({nct for ids in profile["nct_ids"] for nct in ids})
    ]
    spellings = tables.sites.set_index("site_id")["n_variants"]
    variants = _variant_counts(tables.site_links)
    placeholders = set(placeholder_shaped_sites(tables.sites))
    every = tables.site_experience
    # The trials of the search each site holds, counted or not: read once, not once per row.
    held = every.loc[every["nct_id"].isin(list(searched))] if tiers else every
    rows: list[dict[str, Any]] = []
    for row in profile.to_dict(orient="records"):
        site_id = str(row["site_id"])
        withheld = site_id in tables.withheld
        mine = in_term[(in_term["site_id"] == site_id) & in_term["nct_id"].isin(row["nct_ids"])]
        recent = mine.sort_values(
            ["start_date", "nct_id"], ascending=[False, True], na_position="last"
        )
        first_year, last_year = _years(mine["start_date"])
        nct_ids = [str(nct_id) for nct_id in recent["nct_id"]]
        entry = {
            "site_id": None if withheld else site_id,
            "name": None if withheld else tables.spellings[site_id][0][0],
            "withheld": withheld,
            "n_trials": int(row["n_trials"]),
            "first_year": first_year,
            "last_year": last_year,
            "nct_ids": nct_ids,
            "n_spellings": int(spellings[site_id]),
            "placeholder": site_id in placeholders,
            "unmerged_variants": int(variants.get(site_id, 0)),
            **_composition(tables, site_id),
        }
        if tiers:
            entry["trial_details"] = _trial_details(
                held, site_id, set(nct_ids), tables.titled_hospitals
            )
        rows.append(entry)
    _tell_apart(rows)
    return result | {
        "state": RESULTS,
        "sites": len(rows),
        "trials": len({nct for row in rows for nct in row["nct_ids"]}),
        "largest": max(row["n_trials"] for row in rows),
        "rows": rows,
    }


def _tell_apart(rows: list[dict[str, Any]]) -> None:
    """Show the municipalities of the rows that share a name with another row of the result.

    Two campuses of one institution may carry the same name and read as a duplicate; their
    municipalities tell them apart. Version 3 only: version 2's rows have no municipalities.
    A withheld row shows no name, and is left as it is.
    """
    shown = Counter(str(row["name"]).casefold() for row in rows if row["name"] is not None)
    for row in rows:
        if (
            "places_shown" in row
            and row["name"] is not None
            and shown[str(row["name"]).casefold()] > 1
        ):
            row["places_shown"] = True


def _outside_count(
    experience: pd.DataFrame, counted: pd.DataFrame, searched: Collection[str]
) -> dict[str, list[str]]:
    """Return the trials of a search held by an identified site that do not count, by tier."""
    held = experience.loc[experience["nct_id"].isin(list(searched))]
    left_out = held.loc[~held["nct_id"].isin(set(counted["nct_id"]))]
    tier = left_out["tier"].astype(str)
    return {
        name: sorted({str(nct) for nct in left_out.loc[tier.eq(name), "nct_id"]})
        for name in (ON_SELECTION, NEVER)
    }


def _trial_details(
    held: pd.DataFrame, site_id: str, counted: Collection[str], listed: Phrases
) -> list[dict[str, Any]]:
    """Return each trial of a search a site holds, counted or not: purpose and names.

    ``held`` is the experience in the trials of the search. The registered names are those
    the site carries in that trial, withheld when titled.
    """
    mine = held.loc[held["site_id"] == site_id].sort_values(
        ["start_date", "nct_id"], ascending=[False, True], na_position="last"
    )
    return [
        {
            "nct_id": str(nct_id),
            "purpose": None if pd.isna(purpose) else str(purpose),
            "tier": str(tier),
            "counted": str(nct_id) in counted,
            "names": _shown_names(names, listed),
        }
        for nct_id, purpose, tier, names in zip(
            mine["nct_id"], mine["purpose"], mine["tier"], mine["names"], strict=True
        )
    ]


def _shown_names(names: str, listed: Phrases) -> list[str | None]:
    """Return the names a site carries in a trial, a withheld one as ``None`` (ADR-015)."""
    return [None if is_withheld(str(name), listed) else str(name) for name in json.loads(names)]


def _composition(tables: Tables, site_id: str) -> dict[str, Any]:
    """Return a row's municipalities and its rows with none known; ``{}`` for version 2.

    ``places_shown`` is true when a second municipality holds :data:`SECOND_PLACE_SHARE` or
    more of the row's located rows: the results table then names them (the domain review of
    2026-12-17). A search also sets it for the rows that share a name. The site page and the
    download name them always.
    """
    if tables.site_municipalities is None:
        return {}
    places, unknown = _places(tables, site_id)
    listed = places or []
    located = sum(int(place["rows"]) for place in listed)
    second = int(listed[1]["rows"]) if len(listed) > 1 else 0
    rest = listed[SHOWN_PLACES:]
    return {
        "municipalities": listed,
        "rows_without_municipality": unknown,
        "places_shown": bool(located) and second / located >= SECOND_PLACE_SHARE,
        "more_municipalities": len(rest),
        "more_municipality_rows": sum(int(place["rows"]) for place in rest),
    }


def _detail_extras(
    tables: Tables, site_id: str, searched: Collection[str] | None, counted: Collection[str]
) -> dict[str, Any]:
    """Return what version 3's site page adds: municipalities and registered names.

    Opened from a search, each name also gives the counted trials of the search it is
    registered under. ``{}`` for version 2, whose answers keep their shape.
    """
    if tables.site_municipalities is None:
        return {}
    carried: Counter[str] | None = None
    if searched is not None:
        experience = tables.site_experience
        mine = experience.loc[
            (experience["site_id"] == site_id) & experience["nct_id"].isin(list(counted))
        ]
        carried = Counter(str(name) for listed in mine["names"] for name in set(json.loads(listed)))
    names = _registry_names(tables, site_id, carried) or []
    return {
        **_composition(tables, site_id),
        "registry_names": names,
        "n_registry_names": len(names),
    }


def site_detail(
    tables: Tables,
    site_id: str,
    key: str,
    mesh_term: str | None = None,
    phase: str | None = None,
    purposes: Collection[str] | None = None,
) -> dict[str, Any]:
    """Return what the detail screen shows of one site: its names and its trials.

    A reader who knows the hospitals judges the site from its names, so they are all
    listed, each with its occurrences; a name that carries a physician's title is listed
    with ``name`` set to ``None``, unless it is a listed hospital's official name. The sites
    with a similar name that were left apart are listed with their own trials, which are
    never added to the site's.

    Opened from a search, the detail lists the trials of that search; opened on its own,
    every trial of the site. With version 3's tiers, each trial says whether it counts, and
    the trials that never count are shown here only (ADR-013, amended 2026-12-16).

    Args:
        tables: The tables.
        site_id: The site.
        key: The site key the tables were built with.
        mesh_term: The indication of the search the detail was opened from, if any.
        phase: Its phase, if any.
        purposes: The selectable purposes the reader adds to the count; version 3 only.

    Returns:
        ``site_id``, ``name``, ``key`` and ``lower_bounds``; ``placeholder`` and
        ``strict_groups``; ``n_spellings`` and ``spellings``, each with ``name`` and
        ``occurrences``, the most frequent first; ``n_trials``, ``first_year`` and
        ``last_year``, the trials that count over every indication; ``search``, ``None`` or
        the ``mesh_term``, the ``phase`` and the ``n_trials`` counted of the search the
        detail was opened from; ``variants``, each with ``site_id`` and ``name`` (``None``
        when withheld), ``max_score``, ``n_links``, ``n_trials`` and ``n_trials_in_search``
        (``None`` with no search), the strongest first; and ``trials``, each with
        ``nct_id``, ``title``, ``phase``, ``start_year`` and ``status``, the most recent
        first. Version 3 adds ``purposes``, each trial's ``purpose``, ``tier``, ``counted``
        and ``names``, and the site's municipalities and registered names.

    Raises:
        KeyError: if there is no such site, or it is withheld: a withheld site has no
            detail page (ADR-018).
        ValueError: if the key, the phase, the indication or a purpose is not a known one.
    """
    _check_key(key)
    _check_phase(phase)
    selected = check_purposes(purposes)
    tiers = has_tiers(tables)
    term = None if mesh_term is None else _known_term(tables, mesh_term)
    if mesh_term is not None and term is None:
        raise ValueError(f"unknown indication {mesh_term!r}")
    if site_id not in tables.spellings or site_id in tables.withheld:
        raise KeyError(site_id)
    row = tables.sites.loc[tables.sites["site_id"] == site_id].iloc[0]
    spellings = tables.spellings[site_id]
    every = tables.site_experience
    experience = counted_experience(every, selected)
    counted_ids = set(experience.loc[experience["site_id"] == site_id, "nct_id"])
    mine = every[every["site_id"] == site_id].merge(
        tables.trials[["nct_id", "brief_title", "overall_status"]], on="nct_id", how="left"
    )
    mine = mine.sort_values(["start_date", "nct_id"], ascending=[False, True], na_position="last")
    in_count = mine.loc[mine["nct_id"].isin(counted_ids)]
    n_trials, (first_year, last_year) = len(in_count), _years(in_count["start_date"])
    searched = None if term is None else _trials_in(tables, term, phase)
    search = None
    if searched is not None:
        mine = mine[mine["nct_id"].isin(searched)]
        counted_here = int(mine["nct_id"].isin(counted_ids).sum())
        search = {"mesh_term": term, "phase": phase, "n_trials": counted_here}

    links = tables.site_links
    variants: list[dict[str, Any]] = []
    joined = links[(links["site_a"] == site_id) | (links["site_b"] == site_id)]
    for link in joined.to_dict(orient="records"):
        other = str(link["site_b"] if link["site_a"] == site_id else link["site_a"])
        withheld = other in tables.withheld
        theirs = experience.loc[experience["site_id"] == other, "nct_id"]
        variants.append(
            {
                "site_id": None if withheld else other,
                "name": None if withheld else tables.spellings[other][0][0],
                "withheld": withheld,
                "max_score": float(link["max_score"]),
                "n_links": int(link["n_links"]),
                **(
                    {}
                    if tables.site_municipalities is None
                    else {"municipality": None if withheld else _main_municipality(tables, other)}
                ),
                "n_trials": len(theirs),
                "n_trials_in_search": None
                if searched is None
                else int(theirs.isin(searched).sum()),
            }
        )
    variants.sort(key=lambda item: (-item["max_score"], item["site_id"] or ""))
    start_years = mine["start_date"].dt.year
    trials = [
        {
            "nct_id": str(nct_id),
            "title": None if pd.isna(title) else str(title),
            "phase": str(trial_phase),
            "start_year": None if pd.isna(year) else int(year),
            "status": None if pd.isna(status) else str(status),
            **_trial_extras(mine, index, counted_ids, tables.titled_hospitals),
        }
        for index, nct_id, title, trial_phase, year, status in zip(
            mine.index,
            mine["nct_id"],
            mine["brief_title"],
            mine["phase"],
            start_years,
            mine["overall_status"],
            strict=True,
        )
    ]
    search_counted = None if searched is None else counted_ids & set(searched)
    return {
        **_detail_extras(tables, site_id, searched, search_counted or set()),
        **({"purposes": list(selected)} if tiers else {}),
        "site_id": site_id,
        "name": spellings[0][0],
        "key": key,
        "lower_bounds": key == B2,
        "placeholder": site_id in set(placeholder_shaped_sites(tables.sites)),
        "strict_groups": int(row["strict_groups"]),
        "n_spellings": len(spellings),
        "spellings": [
            {
                "name": None if is_withheld(name, tables.titled_hospitals) else name,
                "occurrences": occurrences,
            }
            for name, occurrences in spellings
        ],
        "n_trials": n_trials,
        "first_year": first_year,
        "last_year": last_year,
        "search": search,
        "variants": variants,
        "trials": trials,
    }


def _trial_extras(
    experience: pd.DataFrame, index: Any, counted: Collection[str], listed: Phrases
) -> dict[str, Any]:
    """Return a trial's purpose, tier, whether it counts and the site's names in it (v3)."""
    if "tier" not in experience.columns:
        return {}
    row = experience.loc[index]
    purpose = row["purpose"]
    return {
        "purpose": None if pd.isna(purpose) else str(purpose),
        "tier": str(row["tier"]),
        "counted": str(row["nct_id"]) in counted,
        "names": _shown_names(row["names"], listed),
    }


def cautions(
    pipeline_manifest: Mapping[str, Any],
    resolution_manifest: Mapping[str, Any],
    evaluation: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return the cautions every page states, as data, in the order of the harm they prevent.

    ADR-018's four, the cautions of phase 335's A2, and version 3's purpose tiers; the
    grouping comes first, with the served version's rates on new names when they are known
    (the domain review of 2026-12-17).

    Args:
        pipeline_manifest: The manifest of the Bronze pipeline run.
        resolution_manifest: The manifest of the resolution the tables come from; it names
            the site key and counts the withdrawn trials left out.
        evaluation: The served version's end-to-end ``precision`` and ``recall`` on new
            names and the number of ``names`` they were measured on, from the single
            evaluation's record; ``None`` when the store has none.

    Returns:
        In order: ``site_key``, with the ``key`` that says what a site is and the
        ``evaluation``; ``experience`` (experience is not performance); ``sponsor_list``;
        ``masking``, with the ``coverage`` of the facility rows; ``similar``; ``basket``;
        ``tiers``, for a resolution that counts by purpose; ``cohort``, with the
        ``snapshot_id`` of the data; and ``withdrawn``, with the number of withdrawn trials
        the experience ``excluded``.

    Raises:
        ValueError: if the key is not a known one.
    """
    key = str(resolution_manifest["key"])
    _check_key(key)
    coverage = float(pipeline_manifest["coverage"])
    found = None if evaluation is None else dict(evaluation)
    listed: list[dict[str, Any]] = [
        {"code": SITE_KEY, "key": key, "evaluation": found},
        {"code": EXPERIENCE},
        {"code": SPONSOR_LIST},
        {"code": MASKING, "coverage": coverage},
        {"code": SIMILAR},
        {"code": BASKET},
    ]
    if "trials_by_tier" in resolution_manifest:
        listed.append({"code": TIERS})
    return [
        *listed,
        {
            "code": COHORT,
            "coverage": coverage,
            "snapshot_id": str(pipeline_manifest["source"]["snapshot_id"]),
        },
        {"code": WITHDRAWN, "excluded": int(resolution_manifest["withdrawn_trials_excluded"])},
    ]


def provenance(
    pipeline_manifest: Mapping[str, Any],
    resolution_manifest: Mapping[str, Any],
    dataset: str | None = None,
    manifest_sha256: str | None = None,
) -> dict[str, Any]:
    """Return what the attribution of a page states: the data, the model and the key.

    Args:
        pipeline_manifest: The manifest of the Bronze pipeline run.
        resolution_manifest: The manifest of the resolution the tables come from.
        dataset: Which data an application serves, ``"sample"`` or ``"cohort"``; ``None``
            when nothing is served.
        manifest_sha256: The fingerprint of the resolution manifest the tables were
            checked against, with ``dataset``.

    Returns:
        ``snapshot_id``, the date ClinicalTrials.gov processed the data (ADR-014);
        ``champion_version`` and ``champion_family``; ``key``; ``product_version``, 3 for a
        resolution of version 3 and 2 otherwise; and what a served page says of its data
        (ADR-018): ``dataset``, ``manifest_sha256`` and ``trials``, the number of trials the
        data hold.
    """
    champion = resolution_manifest["champion"]
    return {
        "snapshot_id": str(pipeline_manifest["source"]["snapshot_id"]),
        "champion_version": int(champion["version"]),
        "champion_family": str(champion["family"]),
        "key": str(resolution_manifest["key"]),
        "product_version": int(resolution_manifest.get("version", 2)),
        "dataset": dataset,
        "manifest_sha256": manifest_sha256,
        "trials": int(pipeline_manifest["tables"]["silver/trials"]["rows"]),
    }
