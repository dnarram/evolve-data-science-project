"""Version 3's candidates, measured out of fold on development data, and the choice (phase 320).

ADR-021 (points 2 and 4, as amended and closed on 2026-12-16) fixes everything here:

- **The 36 systems** combine four switches, each off in version 2: normalization v3;
  classifier v3; a province veto, V1 or V2; and, with a veto, key C3's strict pass with
  k = 20, 15 or 10. Every system, version 2's recipe included, has the fixed inputs of
  version 3: its campus rules, the units of the names two sites share, both placeholder files
  and the list of persons' names.
- **Development data** are the 476 annotated names, on both sides of version 2's split. The
  new test sample is never read.
- **Five folds**, by site, stratified by the split's stratum, seed 42. In each, the system's
  classifier is trained on the other four folds, its threshold chosen out of fold within
  them by version 2's rule; it scores every candidate pair of the cohort; the key clusters
  the whole cohort, with the campus rules; and the fold's pairs are read end to end.
- **The rule.** A system is eligible when its pooled precision on all pairs is at least
  version 2's recipe's minus 0.01. The highest pooled F1 leads; an eligible system within
  0.005 of it with fewer switches on is preferred; among equals, the first in ADR-021's order.
- **The signals** are chosen next, on the chosen system's out-of-fold clusterings, by the same
  rule, version 2's signals giving the precision floor.
"""

import itertools
import math
import random
import re
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from siteforge.datasets.cohort_v3 import load_product_trials, nct
from siteforge.datasets.masked import is_masked
from siteforge.datasets.masked_v3 import name_status_v3, patterns_v3, read_pattern_files
from siteforge.datasets.pairs import PAIR_STRATA, pair_stratum
from siteforge.datasets.province import (
    facility_rows,
    municipality_codes,
    municipality_provinces,
    postal_code_digits,
    read_municipalities,
    read_place_names,
    read_provinces,
    read_shared_names,
    row_province,
)
from siteforge.datasets.province import fold as fold_city
from siteforge.entity_resolution.annotation import (
    AMBIGUOUS,
    MASKED,
    SITE_ID_PATTERN,
    annotation_status,
    load_gold_standard,
    read_split,
)
from siteforge.entity_resolution.blocking import candidate_pairs
from siteforge.entity_resolution.campus_v3 import CampusRule, NameRow, campus_moves
from siteforge.entity_resolution.classifier import (
    FOLDS,
    TRAIN,
    PairClassifier,
    training_fingerprint,
)
from siteforge.entity_resolution.classifier_v3 import (
    FeatureModel,
    as_pair_classifier,
    train_features,
)
from siteforge.entity_resolution.cluster import C2, Scorer, resolve, score_candidates
from siteforge.entity_resolution.cluster_v3 import (
    NO_VETO,
    STRICT_LINKS,
    V1,
    V2,
    VETOES,
    NameUnits,
    ResolutionV3,
    resolve_v3,
)
from siteforge.entity_resolution.evaluate import pairwise_prf
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3
from siteforge.entity_resolution.records import read_record
from siteforge.entity_resolution.similarity import FEATURE_NAMES
from siteforge.entity_resolution.similarity_v3 import (
    FEATURE_NAMES_V3,
    TokenRarity,
    add_features_v3,
    document_frequencies,
    read_token_table,
)
from siteforge.ingestion.bronze import read_jsonl
from siteforge.ingestion.manifest import file_sha256, verify_pinned
from siteforge.ingestion.quality import PERSON_NAME_PLACEHOLDER
from siteforge.ingestion.report import markdown_table
from siteforge.test_sample import is_withheld, name_digest, read_digests

SEED: Final[int] = 42
MARGIN: Final[float] = 0.01
BAND: Final[float] = 0.005
DECIMALS: Final[int] = 3
ALL: Final[str] = "all"
STRATA_AND_ALL: Final[tuple[str, ...]] = (*PAIR_STRATA, ALL)
NORMALIZATIONS: Final[dict[str, Callable[[str], str]]] = {
    "v2": normalize_name,
    "v3": normalize_name_v3,
}
CORRECTION_COLUMNS: Final[tuple[str, ...]] = ("name", "site_id", "reason")
# ADR-021's order among equals: normalization before classifier before veto, V1 before V2,
# and k = 20 before 15 before 10.
_VETO_ORDER: Final[dict[str, int]] = {V1: 0, V2: 1, NO_VETO: 2}
_LINK_ORDER: Final[dict[int, int]] = {20: 0, 15: 1, 10: 2, 0: 3}
# The signals of uncertainty and their two versions: version 2's, and version 3's switch.
MIXTURE: Final[str] = "possible_mixture"
VARIANTS: Final[str] = "unmerged_variants"
SIGNALS: Final[tuple[str, ...]] = (MIXTURE, VARIANTS)
SIGNAL_VERSIONS: Final[tuple[str, ...]] = ("v2", "v3")
# The three campus dictionaries the chosen system is also measured with.
DICTIONARIES: Final[tuple[str, ...]] = ("v3_rules", "v2_file", "none")


@dataclass(frozen=True)
class Cohort:
    """Version 3's cohort, as every system clusters it.

    Attributes:
        snapshot_id: The data timestamp of version 3's extract.
        product_trials: The number of the product's trials.
        rows: The facility rows in Spain of the product's trials.
        named: The rows version 3 clusters: named, and not only a person's name.
        placed: Each named row's province, postal code and municipalities.
        persons: Digests of the names that are only a person's name.
        patterns: Version 3's placeholder patterns, both files.
    """

    snapshot_id: str
    product_trials: int
    rows: pd.DataFrame
    named: pd.DataFrame
    placed: list[NameRow]
    persons: frozenset[str]
    patterns: tuple[str, ...] = ()


def load_cohort(root: Path) -> Cohort:
    """Read version 3's extract and the inputs every system shares, checking them.

    Args:
        root: The repository's root.

    Returns:
        The cohort.

    Raises:
        FileNotFoundError: if the extract or an input is missing.
        ValueError: if the extract is not the pinned one, or an input is malformed.
    """
    extract = root / "data" / "v3" / "bronze" / "studies.jsonl"
    if not extract.exists():
        raise FileNotFoundError(f"{extract} not found; extract it first (phase 302)")
    records = read_jsonl(extract)
    manifest = read_record(root / "data" / "manifests" / "v3" / "bronze.json")
    verify_pinned(records, manifest)
    return cohort_of(
        root, records, str(manifest["snapshot_id"]), load_product_trials(root, records)
    )


def cohort_of(
    root: Path, records: Sequence[Mapping[str, Any]], snapshot_id: str, product: Collection[str]
) -> Cohort:
    """Return the cohort of some records of version 3's extract, with the shared inputs.

    Args:
        root: The repository's root.
        records: Records of version 3's extract, already checked against their manifest.
        snapshot_id: Their data timestamp.
        product: The product's trials among them.

    Returns:
        The cohort.

    Raises:
        FileNotFoundError: if an input is missing.
        ValueError: if an input is malformed.
    """
    chosen = set(product)
    rows = facility_rows([record for record in records if nct(record) in chosen], "Spain")
    curation, reference = root / "data" / "curation", root / "data" / "reference"
    patterns = patterns_v3(
        read_pattern_files(
            [
                curation / "placeholder_patterns_v3.csv",
                curation / "placeholder_patterns_v3_draw.csv",
            ]
        )
    )
    persons = read_digests(curation / "person_names_v3.csv")
    named = named_rows(rows, patterns, persons)
    municipalities = read_municipalities(reference / "ine_municipalities_2026.csv")
    register = municipality_provinces(municipalities)
    province_names = municipality_provinces(read_provinces(reference / "ine_provinces.csv"))
    places = read_place_names(reference / "place_names.csv", register, province_names)
    placed = place_rows(named, register, province_names, places, municipality_codes(municipalities))
    return Cohort(
        snapshot_id=snapshot_id,
        product_trials=len(chosen),
        rows=rows,
        named=named,
        placed=placed,
        persons=persons,
        patterns=patterns,
    )


def named_rows(
    rows: pd.DataFrame, patterns: Sequence[str], persons: frozenset[str]
) -> pd.DataFrame:
    """Return the facility rows version 3 clusters: named, and not only a person's name.

    Args:
        rows: Facility rows in Spain, with ``name``, ``city`` and ``zip``.
        patterns: Version 3's placeholder patterns (both files).
        persons: Digests of the names that are only a person's name (ADR-015).

    Returns:
        Those rows, with a fresh index.
    """
    status = [
        name_status_v3(name if isinstance(name, str) else None, patterns) for name in rows["name"]
    ]
    named = rows.loc[[value == "named" for value in status]]
    person = named["name"].map(lambda name: name_digest(str(name)) in persons)
    return named.loc[~person].reset_index(drop=True)


def place_rows(
    rows: pd.DataFrame,
    register: Mapping[str, frozenset[str]],
    province_names: Mapping[str, frozenset[str]],
    place_names: Mapping[str, str],
    codes: Mapping[str, frozenset[str]],
) -> list[NameRow]:
    """Return each row's province, postal code and municipalities, as the rules read them.

    Args:
        rows: Facility rows with ``city`` and ``zip``.
        register: The INE register's names to their provinces.
        province_names: The INE's province names to their provinces.
        place_names: The short table's names to their province.
        codes: Folded municipality names to their INE codes.

    Returns:
        One :class:`~siteforge.entity_resolution.campus_v3.NameRow` per row, in order.
    """
    placed = []
    for city, code in zip(rows["city"], rows["zip"], strict=True):
        city_text = city if isinstance(city, str) else None
        code_text = code if isinstance(code, str) else None
        placed.append(
            NameRow(
                row_province(code_text, city_text, register, province_names, place_names),
                postal_code_digits(code_text),
                codes.get(fold_city(city_text) if city_text else "", frozenset()),
            )
        )
    return placed


def shared_units(shared: pd.DataFrame, label: str) -> dict[str, frozenset[str]]:
    """Return one normalization's names that two sites share, with their units' provinces.

    Args:
        shared: ``data/curation/shared_names.csv``, as read.
        label: ``v2`` or ``v3``.

    Returns:
        Each shared name to the provinces whose rows form a unit.
    """
    part = shared.loc[shared["normalization"] == label]
    units: dict[str, set[str]] = {name: set() for name in part["name"]}
    for name, province, unit in zip(part["name"], part["province"], part["unit"], strict=True):
        if unit == "yes":
            units[name].add(province)
    return {name: frozenset(provinces) for name, provinces in units.items()}


def is_shared_name(shared: pd.DataFrame) -> Callable[[str], bool]:
    """Return whether a raw name is one two sites share, under either normalization.

    Args:
        shared: ``data/curation/shared_names.csv``, as read.

    Returns:
        The test, as the draw's pool applies it.
    """
    names = set(shared["name"])
    return lambda raw: normalize_name(raw) in names or normalize_name_v3(raw) in names


def token_counts(
    raw_names: Sequence[str], persons: frozenset[str]
) -> dict[str, tuple[int, Counter[str]]]:
    """Count the token document frequencies of the cohort's names, under each normalization.

    Names that carry a title or are only a person's name are left out (ADR-015).

    Args:
        raw_names: The cohort's named facility names, as written.
        persons: Digests of the names that are only a person's name.

    Returns:
        Normalization label to the output of
        :func:`~siteforge.entity_resolution.similarity_v3.document_frequencies`.
    """
    kept = sorted({name for name in raw_names if not is_withheld(name, persons)})
    return {
        label: document_frequencies(normalize(name) for name in kept)
        for label, normalize in NORMALIZATIONS.items()
    }


@dataclass(frozen=True)
class System:
    """One candidate system of ADR-021: four switches, each off in version 2's recipe.

    Attributes:
        normalization: Whether normalization v3 replaces version 2's.
        classifier: Whether classifier v3, with the fourth similarity, replaces version 2's.
        veto: The province veto: none, V1 or V2.
        links: Key C3's k; 0 when the strict pass is off.
    """

    normalization: bool = False
    classifier: bool = False
    veto: str = NO_VETO
    links: int = 0

    def __post_init__(self) -> None:
        """Refuse a system outside ADR-021's list."""
        if self.veto not in VETOES or self.links not in STRICT_LINKS:
            raise ValueError(f"no such candidate: veto {self.veto!r}, k {self.links}")
        if self.links and self.veto == NO_VETO:
            raise ValueError("key C3's strict pass needs a veto")

    @property
    def switches(self) -> int:
        """The number of switches on."""
        return int(self.normalization) + int(self.classifier) + bool(self.veto) + bool(self.links)

    @property
    def normalization_label(self) -> str:
        """``v3`` when normalization v3 is on, else ``v2``."""
        return "v3" if self.normalization else "v2"

    @property
    def feature_names(self) -> tuple[str, ...]:
        """The classifier's features."""
        return FEATURE_NAMES_V3 if self.classifier else FEATURE_NAMES

    @property
    def label(self) -> str:
        """A short name: ``recipe``, or the switches on, joined by ``+``."""
        parts = [
            *(["normalization v3"] if self.normalization else []),
            *(["classifier v3"] if self.classifier else []),
            *([self.veto.upper()] if self.veto else []),
            *([f"C3 k={self.links}"] if self.links else []),
        ]
        return " + ".join(parts) if parts else "recipe"

    def order(self) -> tuple[int, int, int, int]:
        """Return the key that ranks equals by ADR-021's order; the smallest wins."""
        return (
            0 if self.normalization else 1,
            0 if self.classifier else 1,
            _VETO_ORDER[self.veto],
            _LINK_ORDER[self.links],
        )


RECIPE: Final[System] = System()
SYSTEMS: Final[tuple[System, ...]] = tuple(
    System(normalization, classifier, veto, links)
    for normalization in (False, True)
    for classifier in (False, True)
    for veto, links in ((NO_VETO, 0), *((v, k) for v in (V1, V2) for k in STRICT_LINKS))
)


def read_corrections(path: Path) -> dict[str, str]:
    """Read the overlay of corrected development labels, which only version 3 reads (ADR-006).

    Args:
        path: ``data/annotations/label_corrections_v3.csv``; it may not exist.

    Returns:
        Name to its corrected ``site_id``; empty when there is no file.

    Raises:
        ValueError: if a column is missing, a name repeats, a label is neither a reserved
            value nor a slug, or a correction gives no reason.
    """
    if not path.exists():
        return {}
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [column for column in CORRECTION_COLUMNS if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    if table["name"].duplicated().any():
        raise ValueError(f"{path}: a name is corrected twice")
    for site, reason in zip(table["site_id"], table["reason"], strict=True):
        valid = site in (MASKED, AMBIGUOUS) or re.fullmatch(SITE_ID_PATTERN, site) is not None
        if not valid or not reason.strip():
            raise ValueError(f"{path}: {site!r} is no label, or a correction lacks its reason")
    return dict(zip(table["name"], table["site_id"], strict=True))


def development_names(
    gold: pd.DataFrame,
    split: pd.DataFrame,
    corrections: Mapping[str, str],
    shared: Callable[[str], bool],
) -> pd.DataFrame:
    """Return the development names that enter pairs, with their site and strata.

    Args:
        gold: The annotation, from ``load_gold_standard``.
        split: Version 2's split, whose stratum fixes each site's folds.
        corrections: Output of :func:`read_corrections`.
        shared: Whether a raw name is one two sites share; such a name leaves every pair
            (ADR-006, amended 2026-12-16).

    Returns:
        ``name``, ``site_id``, ``stratum`` (the name's recorded stratum) and
        ``site_stratum`` (its site's in the split, or its rarest name's when the split does
        not hold it), for every name annotated with a site, sorted by name.

    Raises:
        ValueError: if a correction names a name that is not annotated.
    """
    unknown = sorted(set(corrections) - set(gold["name"]))
    if unknown:
        raise ValueError(f"corrections of names that are not annotated: {len(unknown)}")
    labels = [
        corrections.get(name, site)
        for name, site in zip(gold["name"], gold["site_id"], strict=True)
    ]
    labelled = gold.assign(site_id=pd.Series(labels, index=gold.index, dtype=object))
    named = labelled.loc[annotation_status(labelled) == "site"]
    named = named.loc[~named["name"].map(shared)]
    rank = {stratum: position for position, stratum in enumerate(PAIR_STRATA)}
    rarest = named.groupby("site_id")["stratum"].agg(lambda s: min(s, key=rank.__getitem__))
    recorded = dict(zip(split["site_id"], split["stratum"], strict=True))
    table = pd.DataFrame(
        {
            "name": named["name"].astype(str).to_numpy(),
            "site_id": named["site_id"].astype(str).to_numpy(),
            "stratum": named["stratum"].astype(str).to_numpy(),
        }
    )
    table["site_stratum"] = [recorded.get(site, rarest[site]) for site in table["site_id"]]
    return table.sort_values("name", ignore_index=True)


def development_folds(
    site_strata: Mapping[str, str], k: int = FOLDS, seed: int = SEED
) -> dict[str, int]:
    """Deal the development sites into k folds, stratified as the split, reproducibly.

    Within each stratum, from tail to head, the sites are sorted and shuffled by one
    ``random.Random(seed)``, then dealt round-robin, the deal continuing from one stratum to
    the next: each stratum's folds differ by one site at most, and so do the folds.

    Args:
        site_strata: Each site's stratum.
        k: The number of folds.
        seed: The seed.

    Returns:
        Each site's fold, from 0 to ``k - 1``.
    """
    rng = random.Random(seed)
    folds: dict[str, int] = {}
    position = 0
    for stratum in PAIR_STRATA:
        sites = sorted(site for site, value in site_strata.items() if value == stratum)
        rng.shuffle(sites)
        for site in sites:
            folds[site] = position % k
            position += 1
    return folds


def development_pairs(
    names: pd.DataFrame, folds: Mapping[str, int], normalize: Callable[[str], str]
) -> pd.DataFrame:
    """Return every pair of development names, labelled, with the folds of their sites.

    Args:
        names: Output of :func:`development_names`.
        folds: Output of :func:`development_folds`.
        normalize: The normalization the names are written in for the classifier.

    Returns:
        ``name_a < name_b``, their normalized forms, ``site_a``, ``site_b``, ``same_site``,
        ``pair_stratum``, ``fold_a``, ``fold_b`` and ``split``, ``train`` for every pair.
    """
    records = names.sort_values("name").to_dict(orient="records")
    rows = [
        (
            a["name"],
            b["name"],
            a["site_id"],
            b["site_id"],
            pair_stratum(a["stratum"], b["stratum"]),
        )
        for a, b in itertools.combinations(records, 2)
    ]
    pairs = pd.DataFrame(rows, columns=["name_a", "name_b", "site_a", "site_b", "pair_stratum"])
    normalized = {name: normalize(name) for name in names["name"]}
    pairs.insert(2, "name_a_normalized", pairs["name_a"].map(normalized))
    pairs.insert(3, "name_b_normalized", pairs["name_b"].map(normalized))
    pairs["same_site"] = pairs["site_a"] == pairs["site_b"]
    pairs["fold_a"] = pairs["site_a"].map(folds).astype("int64")
    pairs["fold_b"] = pairs["site_b"].map(folds).astype("int64")
    pairs["split"] = TRAIN
    return pairs


def read_pairs(pairs: pd.DataFrame, readable: Callable[[str], bool]) -> pd.DataFrame:
    """Return the pairs a fold reads end to end: both sites in one fold, both names readable.

    Args:
        pairs: Output of :func:`development_pairs`.
        readable: Whether a raw name has a place in the cohort's clustering.

    Returns:
        Those pairs, with ``fold``, and a fresh index.
    """
    inside = pairs["fold_a"] == pairs["fold_b"]
    both = pairs["name_a"].map(readable) & pairs["name_b"].map(readable)
    kept = pairs.loc[inside & both].reset_index(drop=True)
    return kept.assign(fold=kept["fold_a"])


def candidate_frame(records: pd.DataFrame, rarity: TokenRarity) -> pd.DataFrame:
    """Return the cohort's candidate pairs with the four features of classifier v3.

    Args:
        records: The records of :class:`~siteforge.entity_resolution.cluster_v3.NameUnits`.
        rarity: The document frequencies of the records' normalization.

    Returns:
        ``left_index``, ``right_index``, ``left_name``, ``right_name`` and the columns of
        :data:`~siteforge.entity_resolution.similarity_v3.FEATURE_NAMES_V3`, ordered by the
        two positions.
    """
    pairs = sorted(candidate_pairs(records))
    names = records["name_normalized"]
    frame = pd.DataFrame(pairs, columns=["left_index", "right_index"], dtype="int64")
    frame["left_name"] = names.iloc[frame["left_index"]].to_numpy()
    frame["right_name"] = names.iloc[frame["right_index"]].to_numpy()
    return add_features_v3(frame, "left_name", "right_name", rarity)


def scored(candidates: pd.DataFrame, model: FeatureModel) -> pd.DataFrame:
    """Return the candidate pairs with one model's ``score``.

    Args:
        candidates: Output of :func:`candidate_frame`.
        model: A fold's model.

    Returns:
        ``left_index``, ``right_index`` and ``score``.
    """
    frame = candidates[["left_index", "right_index"]].copy()
    frame["score"] = model.scores(candidates) if len(candidates) else np.zeros(0)
    return frame


@dataclass(frozen=True)
class CohortView:
    """The cohort's names as one normalization writes them, ready to be clustered.

    Attributes:
        units: The names and units, their rows and the raw names' keys.
        candidates: Output of :func:`candidate_frame`.
        moved: The names version 3's campus rules move, keyed by record key.
    """

    units: NameUnits
    candidates: pd.DataFrame
    moved: dict[str, tuple[str, ...]]

    def positions(self, raw_names: pd.Series) -> np.ndarray:
        """Return each raw name's record position, or -1 when it has none.

        Args:
            raw_names: Raw facility names.

        Returns:
            One position per name.
        """
        index = {key: i for i, key in enumerate(self.units.records["key"])}
        keys = raw_names.map(self.units.raw_keys)
        return np.array([index.get(key, -1) if isinstance(key, str) else -1 for key in keys])


def cohort_view(units: NameUnits, rarity: TokenRarity, rules: Sequence[CampusRule]) -> CohortView:
    """Return one normalization's view of the cohort: candidates, features and campus moves.

    Args:
        units: Output of :func:`~siteforge.entity_resolution.cluster_v3.name_units`.
        rarity: The document frequencies of that normalization.
        rules: Version 3's campus rules.

    Returns:
        The view.
    """
    moves = campus_moves(rules, units.rows)
    return CohortView(units, candidate_frame(units.records, rarity), dict(moves.moved))


def train_fold_models(
    pairs: pd.DataFrame, feature_names: Sequence[str], k: int = FOLDS, seed: int = SEED
) -> list[FeatureModel]:
    """Train one model per outer fold, on the pairs whose two sites are in the other folds.

    Args:
        pairs: Output of :func:`development_pairs`, with the feature columns.
        feature_names: The classifier's features.
        k: The number of outer folds.
        seed: The seed of the inner folds and of every fit.

    Returns:
        The k models, in fold order.
    """
    models = []
    for fold in range(k):
        training = pairs.loc[(pairs["fold_a"] != fold) & (pairs["fold_b"] != fold)]
        models.append(train_features(training.reset_index(drop=True), feature_names, seed))
    return models


def resolve_system(
    system: System,
    view: CohortView,
    model: FeatureModel,
    rules: Sequence[CampusRule],
    dictionary: str = "v3_rules",
    aliases: Mapping[str, str] | None = None,
) -> ResolutionV3:
    """Resolve the cohort with one system and one fold's model.

    Args:
        system: The system.
        view: The cohort as the system's normalization writes it.
        model: The fold's model.
        rules: Version 3's campus rules.
        dictionary: One of :data:`DICTIONARIES`.
        aliases: Version 2's dictionary, read when ``dictionary`` is ``v2_file``.

    Returns:
        The resolution.
    """
    v3_rules = dictionary == "v3_rules"
    return resolve_v3(
        view.units.records,
        scored(view.candidates, model),
        model.threshold,
        model.strict_threshold,
        system.veto,
        system.links,
        moved=view.moved if v3_rules else None,
        rules=rules if v3_rules else (),
        aliases=aliases if dictionary == "v2_file" else None,
    )


def predicted_same(
    sites: Sequence[str], positions_a: np.ndarray, positions_b: np.ndarray
) -> np.ndarray:
    """Return whether each pair's two names are in one site.

    Args:
        sites: Each record's site.
        positions_a: Each pair's first name's position.
        positions_b: Each pair's second name's position.

    Returns:
        One boolean per pair.
    """
    named = np.asarray(sites, dtype=object)
    return np.asarray(named[positions_a] == named[positions_b], dtype=bool)


def figures(predicted: np.ndarray, pairs: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """Return pooled precision, recall and F1 by pair stratum and on all pairs.

    Args:
        predicted: Whether each pair is put in one site.
        pairs: The pairs read, with ``same_site`` and ``pair_stratum``.

    Returns:
        Stratum to ``precision``, ``recall``, ``f1``, ``pairs`` and ``positive``.
    """
    strata = pairs["pair_stratum"].astype(str).to_numpy()
    truth = pairs["same_site"].to_numpy(dtype=bool)
    result = {}
    for stratum in STRATA_AND_ALL:
        rows = np.ones(len(pairs), dtype=bool) if stratum == ALL else strata == stratum
        precision, recall, f1 = pairwise_prf(pd.Series(predicted[rows]), pd.Series(truth[rows]))
        result[stratum] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "pairs": int(rows.sum()),
            "positive": int(truth[rows].sum()),
        }
    return result


@dataclass(frozen=True)
class Measurement:
    """Every system's out-of-fold predictions on the pairs read, and the models behind them.

    Attributes:
        predictions: Each system's predictions, aligned with the pairs read.
        models: For each normalization and classifier, the five fold models.
    """

    predictions: dict[System, np.ndarray]
    models: dict[tuple[str, bool], list[FeatureModel]]


def measure_systems(
    systems: Sequence[System],
    views: Mapping[str, CohortView],
    training: Mapping[str, pd.DataFrame],
    pairs: pd.DataFrame,
    rules: Sequence[CampusRule],
    k: int = FOLDS,
    seed: int = SEED,
    progress: Callable[[str], None] | None = None,
) -> Measurement:
    """Measure every system out of fold: train, score, cluster the cohort, read the fold.

    Args:
        systems: The systems.
        views: The cohort by normalization label.
        training: Development pairs with their features, by normalization label.
        pairs: Output of :func:`read_pairs`.
        rules: Version 3's campus rules.
        k: The number of outer folds.
        seed: The seed.
        progress: Called with a line after each system and fold; it shows no name.

    Returns:
        The measurement.
    """
    models: dict[tuple[str, bool], list[FeatureModel]] = {}
    predictions: dict[System, np.ndarray] = {}
    for system in systems:
        group = (system.normalization_label, system.classifier)
        if group not in models:
            models[group] = train_fold_models(training[group[0]], system.feature_names, k, seed)
        view = views[group[0]]
        positions_a = view.positions(pairs["name_a"])
        positions_b = view.positions(pairs["name_b"])
        predicted = np.zeros(len(pairs), dtype=bool)
        for fold in range(k):
            rows = (pairs["fold"] == fold).to_numpy()
            resolution = resolve_system(system, view, models[group][fold], rules)
            predicted[rows] = predicted_same(resolution.sites, positions_a[rows], positions_b[rows])
            if progress:
                progress(f"{system.label}: fold {fold} resolved")
        predictions[system] = predicted
    return Measurement(predictions, models)


def _rounded(value: Any) -> float:
    number = float(value) if value is not None else math.nan
    return round(number, DECIMALS) if not math.isnan(number) else -math.inf


def eligibility(rows: Mapping[System, Mapping[str, Any]]) -> dict[System, bool]:
    """Apply the rule's first step: precision on all pairs at least the recipe's minus 0.01.

    Args:
        rows: Each system's output of :func:`figures`.

    Returns:
        Each system's eligibility. The recipe always is; a system that joins no pair has no
        precision and is not.
    """
    floor = round(float(rows[RECIPE][ALL]["precision"]) - MARGIN, DECIMALS)
    return {
        system: system == RECIPE or _rounded(row[ALL]["precision"]) >= floor
        for system, row in rows.items()
    }


def choose_system(rows: Mapping[System, Mapping[str, Any]]) -> tuple[System, dict[str, Any]]:
    """Apply ADR-021's rule of choice to every system's pooled figures.

    Args:
        rows: Each system's output of :func:`figures`.

    Returns:
        The chosen system and why: the floor, the leader, the band and the systems in it.
    """
    eligible = eligibility(rows)
    candidates = [system for system in rows if eligible[system]]
    leader = max(candidates, key=lambda s: (_rounded(rows[s][ALL]["f1"]), [-x for x in s.order()]))
    lead_f1 = _rounded(rows[leader][ALL]["f1"])
    floor = round(lead_f1 - BAND, DECIMALS)
    band = [system for system in candidates if _rounded(rows[system][ALL]["f1"]) >= floor]
    chosen = min(band, key=lambda s: (s.switches, s.order()))
    return chosen, {
        "precision_floor": round(float(rows[RECIPE][ALL]["precision"]) - MARGIN, DECIMALS),
        "leader": leader.label,
        "leader_f1": lead_f1,
        "band_floor": floor,
        "band": [system.label for system in sorted(band, key=lambda s: (s.switches, s.order()))],
    }


@dataclass(frozen=True)
class Held:
    """The development names a fold reads, as positions in one normalization's records.

    Attributes:
        positions: Each name's record position.
        sites: Each name's labelled site.
        strata: Each name's recorded stratum.
    """

    positions: np.ndarray
    sites: np.ndarray
    strata: np.ndarray


def held_names(names: pd.DataFrame, folds: Mapping[str, int], view: CohortView, fold: int) -> Held:
    """Return a fold's readable development names, as positions in a view.

    Args:
        names: Output of :func:`development_names`.
        folds: Output of :func:`development_folds`.
        view: The cohort as the chosen system writes it.
        fold: The fold.

    Returns:
        The fold's names that have a record.
    """
    inside = names.loc[names["site_id"].map(folds) == fold]
    positions = view.positions(inside["name"])
    keep = positions >= 0
    return Held(
        positions=positions[keep],
        sites=inside["site_id"].to_numpy(dtype=object)[keep],
        strata=inside["stratum"].to_numpy(dtype=object)[keep],
    )


def _rarest(strata: Sequence[str]) -> str:
    return min(strata, key=PAIR_STRATA.index)


def mixture_judgements(resolution: ResolutionV3, held: Held) -> pd.DataFrame:
    """Judge the △ signal on one fold: a flagged site is right when it holds two labelled sites.

    Args:
        resolution: The chosen system's resolution in that fold.
        held: The fold's names.

    Returns:
        One row per site holding a name of the fold: ``site``, ``truth``, ``v2`` (more than
        one strict group), ``v3`` (that, or two provinces that count) and ``stratum``, its
        rarest name's.
    """
    labels: dict[str, set[str]] = {}
    strata: dict[str, list[str]] = {}
    for position, label, stratum in zip(held.positions, held.sites, held.strata, strict=True):
        site = resolution.sites[int(position)]
        labels.setdefault(site, set()).add(str(label))
        strata.setdefault(site, []).append(str(stratum))
    rows = []
    for site in sorted(labels):
        groups = resolution.strict_groups.get(site, 1) > 1
        rows.append(
            {
                "site": site,
                "truth": len(labels[site]) > 1,
                "v2": groups,
                "v3": groups or len(resolution.provinces.get(site, frozenset())) >= 2,
                "stratum": _rarest(strata[site]),
            }
        )
    return pd.DataFrame(rows, columns=["site", "truth", "v2", "v3", "stratum"])


def variant_judgements(resolution: ResolutionV3, held: Held) -> pd.DataFrame:
    """Judge the ≈ signal on one fold: a flagged link is right when one labelled site spans it.

    Every pair of distinct sites that both hold names of the fold is judged. It is truly one
    site's split when a labelled site has names in both.

    Args:
        resolution: The chosen system's resolution in that fold.
        held: The fold's names.

    Returns:
        One row per such pair: ``site_a``, ``site_b``, ``truth``, ``v2`` (a strict link joins
        them), ``v3`` (that, and one main province) and ``stratum``, the rarest of their names'.
    """
    labels: dict[str, set[str]] = {}
    strata: dict[str, list[str]] = {}
    for position, label, stratum in zip(held.positions, held.sites, held.strata, strict=True):
        site = resolution.sites[int(position)]
        labels.setdefault(site, set()).add(str(label))
        strata.setdefault(site, []).append(str(stratum))
    links = resolution.site_links
    linked = {
        (a, b): bool(same)
        for a, b, same in zip(links["site_a"], links["site_b"], links["same_province"], strict=True)
    }
    rows = []
    for a, b in itertools.combinations(sorted(labels), 2):
        flagged = (a, b) in linked
        rows.append(
            {
                "site_a": a,
                "site_b": b,
                "truth": bool(labels[a] & labels[b]),
                "v2": flagged,
                "v3": flagged and linked[(a, b)],
                "stratum": _rarest(strata[a] + strata[b]),
            }
        )
    return pd.DataFrame(rows, columns=["site_a", "site_b", "truth", "v2", "v3", "stratum"])


def detector_figures(judged: pd.DataFrame, version: str) -> dict[str, dict[str, Any]]:
    """Return a signal's precision, recall and F1 as a detector, by stratum and on all.

    Args:
        judged: Output of :func:`mixture_judgements` or :func:`variant_judgements`, pooled
            over the folds.
        version: ``v2`` or ``v3``.

    Returns:
        Stratum to ``precision``, ``recall``, ``f1``, ``flagged`` and ``true``.
    """
    result = {}
    for stratum in STRATA_AND_ALL:
        part = judged if stratum == ALL else judged.loc[judged["stratum"] == stratum]
        flagged = part[version].astype(bool)
        truth = part["truth"].astype(bool)
        precision, recall, f1 = pairwise_prf(flagged, truth)
        result[stratum] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "flagged": int(flagged.sum()),
            "true": int(truth.sum()),
        }
    return result


def choose_signal(rows: Mapping[str, Mapping[str, Any]]) -> tuple[str, dict[str, Any]]:
    """Choose one signal's version by the rule of the systems, version 2's giving the floor.

    Args:
        rows: ``v2`` and ``v3`` to their output of :func:`detector_figures`.

    Returns:
        The version chosen, and why.
    """
    floor = round(float(rows["v2"][ALL]["precision"]) - MARGIN, DECIMALS)
    eligible = {
        version: version == "v2" or _rounded(rows[version][ALL]["precision"]) >= floor
        for version in SIGNAL_VERSIONS
    }
    candidates = [version for version in SIGNAL_VERSIONS if eligible[version]]
    leader = max(
        candidates, key=lambda v: (_rounded(rows[v][ALL]["f1"]), -SIGNAL_VERSIONS.index(v))
    )
    band_floor = round(_rounded(rows[leader][ALL]["f1"]) - BAND, DECIMALS)
    band = [v for v in candidates if _rounded(rows[v][ALL]["f1"]) >= band_floor]
    chosen = min(band, key=SIGNAL_VERSIONS.index)
    return chosen, {
        "precision_floor": floor,
        "eligible": eligible,
        "leader": leader,
        "band": band,
    }


def shown(name: str, persons: frozenset[str]) -> str:
    """Return a name as a record may show it (ADR-015).

    Args:
        name: A development name as written.
        persons: Digests of the names that are only a person's name.

    Returns:
        The name, or the placeholder when it carries a title or is a person's name.
    """
    return PERSON_NAME_PLACEHOLDER if is_withheld(name, persons) else name


def pair_list(
    pairs: pd.DataFrame, rows: np.ndarray, persons: frozenset[str]
) -> list[dict[str, Any]]:
    """Return the chosen pairs as a record lists them.

    Args:
        pairs: The pairs read.
        rows: Which of them to list.
        persons: Digests of the names that are only a person's name.

    Returns:
        ``name_a``, ``name_b``, ``same_site``, ``pair_stratum`` and ``fold``, sorted.
    """
    part = pairs.loc[rows]
    listed = [
        {
            "name_a": shown(str(a), persons),
            "name_b": shown(str(b), persons),
            "same_site": bool(same),
            "pair_stratum": str(stratum),
            "fold": int(fold),
        }
        for a, b, same, stratum, fold in zip(
            part["name_a"],
            part["name_b"],
            part["same_site"],
            part["pair_stratum"],
            part["fold"],
            strict=True,
        )
    ]
    return sorted(listed, key=lambda row: (row["fold"], row["name_a"], row["name_b"]))


def chosen_readings(
    chosen: System,
    view: CohortView,
    models: Sequence[FeatureModel],
    pairs: pd.DataFrame,
    development: pd.DataFrame,
    folds: Mapping[str, int],
    rules: Sequence[CampusRule],
    aliases: Mapping[str, str],
) -> tuple[dict[str, dict[str, Any]], dict[str, np.ndarray]]:
    """Read the chosen system's out-of-fold clusterings: its signals and its dictionaries.

    Args:
        chosen: The system chosen.
        view: The cohort as its normalization writes it.
        models: Its five fold models.
        pairs: Output of :func:`read_pairs`.
        development: Output of :func:`development_names`.
        folds: Output of :func:`development_folds`.
        rules: Version 3's campus rules.
        aliases: Version 2's campus dictionary.

    Returns:
        Each signal's versions' figures, the version chosen and why; and the chosen system's
        predictions under each campus dictionary of :data:`DICTIONARIES`.
    """
    positions_a, positions_b = view.positions(pairs["name_a"]), view.positions(pairs["name_b"])
    judged: dict[str, list[pd.DataFrame]] = {MIXTURE: [], VARIANTS: []}
    predictions = {name: np.zeros(len(pairs), dtype=bool) for name in DICTIONARIES}
    for fold, model in enumerate(models):
        inside = (pairs["fold"] == fold).to_numpy()
        for dictionary in DICTIONARIES:
            resolution = resolve_system(chosen, view, model, rules, dictionary, aliases)
            predictions[dictionary][inside] = predicted_same(
                resolution.sites, positions_a[inside], positions_b[inside]
            )
            if dictionary == DICTIONARIES[0]:
                held = held_names(development, folds, view, fold)
                judged[MIXTURE].append(mixture_judgements(resolution, held))
                judged[VARIANTS].append(variant_judgements(resolution, held))
    signals = {}
    for signal, parts in judged.items():
        pooled = pd.concat(parts, ignore_index=True)
        versions = {version: detector_figures(pooled, version) for version in SIGNAL_VERSIONS}
        choice, why = choose_signal(versions)
        signals[signal] = {"figures": versions, "chosen": choice, "why": why}
    return signals, predictions


def veto_pairs(
    measurement: Measurement, chosen: System, pairs: pd.DataFrame, persons: frozenset[str]
) -> dict[str, list[dict[str, Any]]]:
    """Return, for each veto, the pairs labelled one site that it keeps apart.

    A pair is kept apart by a veto when the chosen system's normalization and classifier
    join it with no veto and leave it in two sites with that veto, the strict pass off.

    Args:
        measurement: Output of :func:`measure_systems`.
        chosen: The system chosen.
        pairs: The pairs read.
        persons: Digests of the names that are only a person's name.

    Returns:
        ``v1`` and ``v2`` to their pairs, as :func:`pair_list` gives them.
    """
    truth = pairs["same_site"].to_numpy(dtype=bool)
    without = measurement.predictions[System(chosen.normalization, chosen.classifier)]
    return {
        veto: pair_list(
            pairs,
            truth
            & without
            & ~measurement.predictions[System(chosen.normalization, chosen.classifier, veto)],
            persons,
        )
        for veto in (V1, V2)
    }


def changed_pairs(
    measurement: Measurement, chosen: System, pairs: pd.DataFrame, persons: frozenset[str]
) -> dict[str, list[dict[str, Any]]]:
    """Return the pairs the chosen system reads differently from version 2's recipe.

    Args:
        measurement: Output of :func:`measure_systems`.
        chosen: The system chosen.
        pairs: The pairs read.
        persons: Digests of the names that are only a person's name.

    Returns:
        ``worse``: wrong now and right under the recipe; ``better``: the reverse.
    """
    truth = pairs["same_site"].to_numpy(dtype=bool)
    now = measurement.predictions[chosen] == truth
    before = measurement.predictions[RECIPE] == truth
    return {
        "worse": pair_list(pairs, ~now & before, persons),
        "better": pair_list(pairs, now & ~before, persons),
    }


def old_test_side(
    measurement: Measurement,
    chosen: System,
    pairs: pd.DataFrame,
    test_sites: Collection[str],
    clusters: Mapping[str, str],
) -> dict[str, dict[str, Any]]:
    """Return point 5's first analysis on development data, where version 2 is out of sample.

    Version 2 as registered was trained on its own train side. On the pairs read whose two
    names are on its old test side it never saw them, and it is read there beside the recipe,
    trained on the other folds of all 476 names, and the chosen system.

    Args:
        measurement: Output of :func:`measure_systems`.
        chosen: The system chosen.
        pairs: The pairs read.
        test_sites: The sites of version 2's test side.
        clusters: Version 2's sites over version 3's cohort (:func:`version_2_sites`).

    Returns:
        ``version_2``, ``recipe`` and ``chosen`` to their figures on those pairs.
    """
    inside = (pairs["site_a"].isin(test_sites) & pairs["site_b"].isin(test_sites)).to_numpy()
    subset = pairs.loc[inside].reset_index(drop=True)
    first = subset["name_a"].map(normalize_name).map(clusters)
    second = subset["name_b"].map(normalize_name).map(clusters)
    return {
        "version_2": figures((first.notna() & (first == second)).to_numpy(dtype=bool), subset),
        "recipe": figures(measurement.predictions[RECIPE][inside], subset),
        "chosen": figures(measurement.predictions[chosen][inside], subset),
    }


def version_2_records(names: Sequence[str], cities: Sequence[str | None]) -> pd.DataFrame:
    """Return the cohort's names as version 2 clusters them: its placeholders, its normalization.

    Args:
        names: Each facility row's raw name, ``None`` when blank.
        cities: Each row's city field.

    Returns:
        ``name_normalized``, ``occurrences`` and ``cities``, as version 2's ``name_records``
        gives them, sorted by name, with a fresh index.
    """
    occurrences: Counter[str] = Counter()
    located: dict[str, set[str]] = {}
    for raw, city in zip(names, cities, strict=True):
        if not isinstance(raw, str) or not raw.strip() or is_masked(raw):
            continue
        key = normalize_name(raw)
        if not key:
            continue
        occurrences[key] += 1
        if isinstance(city, str):
            located.setdefault(key, set()).add(city)
    keys = sorted(occurrences)
    return pd.DataFrame(
        {
            "name_normalized": keys,
            "occurrences": [occurrences[key] for key in keys],
            "cities": [tuple(sorted(located.get(key, set()))) for key in keys],
        }
    )


def version_2_sites(
    records: pd.DataFrame, scorer: Scorer, aliases: Mapping[str, str]
) -> dict[str, str]:
    """Resolve the cohort as version 2 does: its classifier, key C2 and its dictionary.

    Args:
        records: Output of :func:`version_2_records`.
        scorer: Version 2's registered classifier.
        aliases: Version 2's campus dictionary.

    Returns:
        Normalized name to site identifier.
    """
    scored_pairs = score_candidates(records, scorer)
    return resolve(records, scored_pairs, scorer, aliases, linkage=C2).clusters


@dataclass(frozen=True)
class SelectionInputs:
    """What the record states besides the measurement.

    Attributes:
        counts: Sizes of the cohort and of the development data.
        folds: Each fold's sites, names, pairs read and positive pairs.
        inputs: SHA-256 of every input read.
        snapshot_id: The data timestamp of version 3's extract.
        thresholds: For each normalization and classifier, each fold model's two thresholds.
    """

    counts: dict[str, Any]
    folds: list[dict[str, int]]
    inputs: dict[str, str]
    snapshot_id: str
    thresholds: dict[str, list[dict[str, float]]] = field(default_factory=dict)


def selection_record(
    rows: Mapping[System, Mapping[str, Any]],
    signals: Mapping[str, Mapping[str, Any]],
    vetoes: Mapping[str, list[dict[str, Any]]],
    changes: Mapping[str, list[dict[str, Any]]],
    analyses: Mapping[str, Any],
    dictionaries: Mapping[str, Mapping[str, Any]],
    context: SelectionInputs,
) -> dict[str, Any]:
    """Return the record of phase 320: what was compared, what was chosen, and why.

    Args:
        rows: Each system's output of :func:`figures`.
        signals: Each signal to its versions' figures, the version chosen and why.
        vetoes: For V1 and V2, the pairs labelled one site that the veto keeps apart.
        changes: ``worse`` and ``better``: the pairs the chosen system gets wrong that the
            recipe got right, and the reverse.
        analyses: Point 5's two analyses on development data.
        dictionaries: The chosen system's figures with each campus dictionary.
        context: Counts, folds, inputs and the extract's timestamp.

    Returns:
        The record. It holds no clock time, path or run identifier.
    """
    chosen, why = choose_system(rows)
    eligible = eligibility(rows)
    return {
        "rule": {
            "folds": FOLDS,
            "seed": SEED,
            "margin": MARGIN,
            "band": BAND,
            "decimals": DECIMALS,
            "side": "development",
            "order": "normalization, classifier, veto (V1, V2), k (20, 15, 10)",
        },
        "systems": [
            {
                "system": system.label,
                "normalization": system.normalization_label,
                "classifier": "v3" if system.classifier else "v2",
                "veto": system.veto or "none",
                "k": system.links,
                "switches": system.switches,
                "eligible": eligible[system],
                "figures": dict(rows[system]),
            }
            for system in SYSTEMS
            if system in rows
        ],
        "chosen": {"system": chosen.label, **why},
        "thresholds": dict(context.thresholds),
        "signals": {name: dict(value) for name, value in signals.items()},
        "vetoes": {name: list(value) for name, value in vetoes.items()},
        "changes": {name: list(value) for name, value in changes.items()},
        "analyses": dict(analyses),
        "dictionaries": {name: dict(value) for name, value in dictionaries.items()},
        "counts": dict(context.counts),
        "folds": list(context.folds),
        "inputs": dict(context.inputs),
        "snapshot_id": context.snapshot_id,
    }


def _figure(value: Any) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "not measurable"
    return f"{value:.{DECIMALS}f}"


def _pairs_table(listed: Sequence[Mapping[str, Any]]) -> str:
    if not listed:
        return "None."
    table = pd.DataFrame(
        [
            {
                "Fold": row["fold"],
                "Stratum": row["pair_stratum"],
                "Name A": row["name_a"],
                "Name B": row["name_b"],
                "One site": "yes" if row["same_site"] else "no",
            }
            for row in listed
        ]
    )
    return markdown_table(table)


def render_selection(record: Mapping[str, Any]) -> str:
    """Render the record of phase 320 as Markdown.

    Args:
        record: Output of :func:`selection_record`, as built or as read from its file.

    Returns:
        The report.
    """
    rule, chosen, counts = record["rule"], record["chosen"], record["counts"]
    systems = pd.DataFrame(
        [
            {
                "System": row["system"],
                "Switches": row["switches"],
                "Eligible": "yes" if row["eligible"] else "no",
                "Precision": _figure(row["figures"][ALL]["precision"]),
                "Recall": _figure(row["figures"][ALL]["recall"]),
                "F1": _figure(row["figures"][ALL]["f1"]),
                **{f"F1 {s}": _figure(row["figures"][s]["f1"]) for s in PAIR_STRATA},
            }
            for row in record["systems"]
        ]
    )
    signal_rows = []
    for name, part in record["signals"].items():
        for version in SIGNAL_VERSIONS:
            figures_all = part["figures"][version][ALL]
            signal_rows.append(
                {
                    "Signal": name.replace("_", " "),
                    "Version": version,
                    "Flagged": f"{figures_all['flagged']:,}",
                    "Precision": _figure(figures_all["precision"]),
                    "Recall": _figure(figures_all["recall"]),
                    "F1": _figure(figures_all["f1"]),
                    "Chosen": "yes" if part["chosen"] == version else "",
                }
            )
    dictionaries = pd.DataFrame(
        [
            {
                "Campus dictionary": name.replace("_", " "),
                "Precision": _figure(part[ALL]["precision"]),
                "Recall": _figure(part[ALL]["recall"]),
                "F1": _figure(part[ALL]["f1"]),
            }
            for name, part in record["dictionaries"].items()
        ]
    )
    analyses = pd.DataFrame(
        [
            {
                "System": name.replace("_", " "),
                "Pairs": f"{part[ALL]['pairs']:,}",
                "Precision": _figure(part[ALL]["precision"]),
                "Recall": _figure(part[ALL]["recall"]),
                "F1": _figure(part[ALL]["f1"]),
            }
            for name, part in record["analyses"]["old_test_side"].items()
        ]
    )
    lines = [
        "# Version 3: the candidates, and the choice on development data",
        "",
        "Generated by `scripts/select_version_3.py`. Do not edit by hand.",
        "",
        "## What this is",
        "",
        f"- ADR-021's rule, on development data only: {counts['read_names']:,} development "
        f"names of {counts['read_sites']:,} sites, read in {rule['folds']} folds by site "
        f"(seed {rule['seed']}). The new test sample is not read.",
        f"- {counts['read_pairs']:,} pairs are read end to end, {counts['read_positive']:,} "
        "of them one site. Each system's classifier is trained on the other four folds, its "
        "threshold chosen out of fold within them by version 2's rule.",
        f"- The cohort: {counts['product_trials']:,} trials, {counts['named_rows']:,} named "
        f"facility rows in Spain. Data of {record['snapshot_id']}.",
        "",
        "## The 36 systems",
        "",
        markdown_table(systems),
        "",
        f"Eligible: precision on all pairs at least the recipe's minus {rule['margin']}, "
        f"{_figure(chosen['precision_floor'])}. Figures are read at {rule['decimals']} "
        "decimals.",
        "",
        "## The choice",
        "",
        f"The leader is **{chosen['leader']}**, with an F1 of {_figure(chosen['leader_f1'])}. "
        f"Within {rule['band']} of it: {', '.join(chosen['band'])}. The fewest switches win, "
        f"then ADR-021's order. **The system chosen is {chosen['system']}.**",
        "",
        "## The signals, on the chosen system's out-of-fold clusterings",
        "",
        markdown_table(pd.DataFrame(signal_rows)),
        "",
        "## Pairs labelled one site that each veto keeps apart",
        "",
    ]
    for veto, listed in record["vetoes"].items():
        lines += [f"### {veto.upper()}", "", _pairs_table(listed), ""]
    lines += [
        "## Pairs the chosen system reads differently from the recipe",
        "",
        "### Wrong now, right under the recipe",
        "",
        _pairs_table(record["changes"]["worse"]),
        "",
        "### Right now, wrong under the recipe",
        "",
        _pairs_table(record["changes"]["better"]),
        "",
        "## Point 5's analyses, on development data",
        "",
        "Version 2 as registered never saw the names of its own test side. On the pairs of "
        "those names that a fold reads, it is read beside the recipe and the chosen system.",
        "",
        markdown_table(analyses),
        "",
        "## The chosen system with each campus dictionary",
        "",
        markdown_table(dictionaries),
        "",
    ]
    return "\n".join(lines)


# The files version 3's training reads, whose digests the model keeps (phase 320, T320.3).
FROZEN_V3: Final[tuple[str, ...]] = (
    "data/annotations/site_gold_standard.csv",
    "data/annotations/site_split.csv",
    "data/annotations/label_corrections_v3.csv",
    "data/curation/campus_rules_v3.csv",
    "data/curation/shared_names.csv",
    "data/reference/token_document_frequency_v3.csv",
)


@dataclass(frozen=True)
class TrainedV3:
    """The chosen system's classifier, trained on the pairs of every development name.

    Attributes:
        classifier: The classifier, its threshold chosen out of fold by version 2's rule.
        counts: The development ``names``, ``sites``, ``positive_pairs`` and
            ``negative_pairs`` it was trained on.
    """

    classifier: PairClassifier
    counts: dict[str, int]


def train_version_3(root: Path, chosen: System) -> TrainedV3:
    """Train the chosen system's classifier on every development name, from committed files.

    It reads only committed files: the annotation, its split and corrections, the shared
    names and the token table. So an image can train it as the registration did, and
    compare it with registry version 3.

    Args:
        root: The repository's root.
        chosen: The system phase 320 chose.

    Returns:
        The classifier and what it was trained on.

    Raises:
        ValueError: if an input is malformed.
    """
    annotations = root / "data" / "annotations"
    rarity = read_token_table(root / "data" / "reference" / "token_document_frequency_v3.csv")[
        chosen.normalization_label
    ]
    shared = read_shared_names(root / "data" / "curation" / "shared_names.csv")
    development = development_names(
        load_gold_standard(annotations / "site_gold_standard.csv"),
        read_split(annotations / "site_split.csv"),
        read_corrections(annotations / "label_corrections_v3.csv"),
        is_shared_name(shared),
    )
    folds = development_folds(
        dict(zip(development["site_id"], development["site_stratum"], strict=True))
    )
    pairs = development_pairs(development, folds, NORMALIZATIONS[chosen.normalization_label])
    model = train_features(
        add_features_v3(pairs, "name_a_normalized", "name_b_normalized", rarity),
        chosen.feature_names,
        SEED,
    )
    frozen = {
        Path(path).name: file_sha256(root / path) if (root / path).exists() else "absent"
        for path in FROZEN_V3
    }
    classifier = as_pair_classifier(
        model, training_fingerprint(pairs), frozen, rarity if chosen.classifier else None
    )
    return TrainedV3(
        classifier=classifier,
        counts={
            "names": len(development),
            "sites": int(development["site_id"].nunique()),
            "positive_pairs": int(pairs["same_site"].sum()),
            "negative_pairs": int((~pairs["same_site"]).sum()),
        },
    )
