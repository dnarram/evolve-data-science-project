"""The typed inputs and outputs of the application's JSON interface (ADR-019)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Phase = Literal["EARLY_PHASE1", "PHASE1", "PHASE2", "PHASE3", "PHASE4", "NA"]
# The purposes a reader may add to the count (ADR-013 and ADR-018, amended 2026-12-16).
Purpose = Literal["SUPPORTIVE_CARE", "PREVENTION", "DIAGNOSTIC"]


class Health(BaseModel):
    """The service's state, and what data it serves."""

    status: Literal["ok"]
    dataset: Literal["cohort", "sample"]
    snapshot_id: str
    manifest_sha256: str
    model_version: int
    site_key: str
    version: str


class Indication(BaseModel):
    """An indication a search can ask for, with its number of trials."""

    mesh_term: str
    trials: int


class Query(BaseModel):
    """What was searched: the indication as typed or as the catalogue spells it, and a phase."""

    mesh_term: str
    phase: Phase | None


class Municipality(BaseModel):
    """A municipality a site's rows were registered in, with their number (version 3)."""

    name: str
    rows: int


class RegistryName(BaseModel):
    """A name the registry gives a site (version 3).

    ``name`` is withheld when it carries a title and is not a listed hospital's.

    ``trials_in_search`` is given when the site is opened from a search.
    """

    name: str | None
    municipality: str | None
    trials: int
    rows: int
    trials_in_search: int | None = None


class TrialDetail(BaseModel):
    """A trial of a search that a site holds, counted or not, and its names in it (version 3)."""

    nct_id: str
    purpose: str | None
    tier: str
    counted: bool
    names: list[str | None]


class OutsideCount(BaseModel):
    """The trials of a search held by an identified site that do not count, by tier."""

    on_selection: list[str]
    never: list[str]


class SiteRow(BaseModel):
    """One site of a search, with the trials behind its count and what it is made of.

    ``unmerged_variants`` counts the sites with a similar name left apart, whose trials are
    never added. Version 3 adds the municipalities the site's rows were registered in, and
    each trial of the search it holds, counted or not.
    """

    site_id: str | None
    name: str | None
    withheld: bool
    n_trials: int
    first_year: int | None
    last_year: int | None
    nct_ids: list[str]
    n_spellings: int
    placeholder: bool
    unmerged_variants: int
    municipalities: list[Municipality] | None = None
    rows_without_municipality: int | None = None
    places_shown: bool | None = None
    more_municipalities: int | None = None
    more_municipality_rows: int | None = None
    trial_details: list[TrialDetail] | None = None


class Sites(BaseModel):
    """The answer to a search: its state and its rows of sites, ordered and not ranked."""

    state: Literal["start", "unknown_term", "no_result", "results"]
    query: Query
    key: str
    lower_bounds: bool
    sites: int
    trials: int
    largest: int
    indication_trials: int
    sites_without_phase: int
    suggestions: list[str]
    popular: list[Indication]
    rows: list[SiteRow]
    tiers: bool | None = None
    purposes: list[Purpose] | None = None
    outside_count: OutsideCount | None = None
    first_screen_term: bool | None = None


class Spelling(BaseModel):
    """One way the registry writes a site.

    ``name`` is withheld when it carries a title and is not a listed hospital's.
    """

    name: str | None
    occurrences: int


class Variant(BaseModel):
    """A site with a similar name that the model did not join; its trials are never added."""

    site_id: str | None
    name: str | None
    withheld: bool
    max_score: float
    n_links: int
    n_trials: int
    n_trials_in_search: int | None
    municipality: str | None = None


class Trial(BaseModel):
    """One trial of a site."""

    nct_id: str
    title: str | None
    phase: str
    start_year: int | None
    status: str | None
    purpose: str | None = None
    tier: str | None = None
    counted: bool | None = None
    names: list[str | None] | None = None


class Search(BaseModel):
    """The search a site's detail was opened from."""

    mesh_term: str
    phase: Phase | None
    n_trials: int


class Site(BaseModel):
    """One site: every name it gathers, the sites with a similar name left apart, its trials."""

    site_id: str
    name: str
    key: str
    lower_bounds: bool
    placeholder: bool
    strict_groups: int = Field(
        description=(
            "The groups the site's names fall into under strict links alone (ADR-013). No "
            "page shows it as a warning: on development data, the mark built on it flagged "
            "38 sites and none held two labelled sites (ADR-013, note of 2026-12-17)."
        )
    )
    n_spellings: int
    spellings: list[Spelling]
    n_trials: int
    first_year: int | None
    last_year: int | None
    search: Search | None
    variants: list[Variant]
    trials: list[Trial]
    municipalities: list[Municipality] | None = None
    rows_without_municipality: int | None = None
    registry_names: list[RegistryName] | None = None
    n_registry_names: int | None = None
    places_shown: bool | None = None
    more_municipalities: int | None = None
    more_municipality_rows: int | None = None
    purposes: list[Purpose] | None = None


class PairRequest(BaseModel):
    """Two facility names to compare."""

    model_config = ConfigDict(extra="forbid")

    name_a: str = Field(max_length=500)
    name_b: str = Field(max_length=500)

    @field_validator("name_a", "name_b")
    @classmethod
    def not_blank(cls, value: str) -> str:
        """Refuse a name that is empty or only white space."""
        if not value.strip():
            raise ValueError("must not be empty")
        return value


class PairScore(BaseModel):
    """The champion's answer for two names.

    ``probability`` and ``same_site`` are given only when ``status`` is ``scored``: a
    sponsor placeholder is ``masked`` and a name that normalizes to nothing is ``blank``.
    A normalized name that carries a physician's title is withheld, unless it is the
    official name of a hospital in the national catalogue (ADR-015, amended 2026-12-21).
    """

    name_a_normalized: str
    name_b_normalized: str
    status: Literal["scored", "masked", "blank"]
    probability: float | None
    same_site: bool | None
    model_version: int
