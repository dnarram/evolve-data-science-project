"""The hand annotation of site names: sample, template, validation and split (ADR-006).

Annotation is human work (HUMAN-02). Nothing here fills in a site identifier: it draws the
canonical sample once, writes the template the author fills in, checks what comes back
(phase 50), and assigns annotated sites to the train or test side in append-only rounds
(phase 55). No function writes to the annotated file.
"""

import csv
import json
import math
import random
import unicodedata
from collections.abc import Collection
from pathlib import Path
from typing import Final

import pandas as pd

from siteforge.entity_resolution.normalize import normalize_name
from siteforge.ingestion.manifest import file_sha256

# ADR-006: the occurrence threshold and the sizes of the sampled strata.
THRESHOLD: Final[int] = 10
MID_SIZE: Final[int] = 100
TAIL_SIZE: Final[int] = 100

STRATA: Final[tuple[str, ...]] = ("head", "mid", "tail")
TEMPLATE_COLUMNS: Final[tuple[str, ...]] = (
    "name",
    "occurrences",
    "stratum",
    "cities",
    "site_id",
    "cnh_code",
    "note",
)
TEMPLATE_FILE: Final[str] = "site_gold_standard_template.csv"
ANNOTATED_FILE: Final[str] = "site_gold_standard.csv"

MASKED: Final[str] = "MASKED"
AMBIGUOUS: Final[str] = "AMBIGUOUS"
SITE_ID_PATTERN: Final[str] = r"^[a-z0-9]+(-[a-z0-9]+)*$"
CITY_SEPARATOR: Final[str] = "; "

# ADR-006: the split by site, in rounds.
SPLIT_FILE: Final[str] = "site_split.csv"
SPLIT_COLUMNS: Final[tuple[str, ...]] = ("site_id", "split", "round", "stratum")
SIDES: Final[tuple[str, ...]] = ("train", "test")
TRAIN_FRACTION: Final[float] = 0.4
# ADR-006: frozen from the moment a classifier is trained on real pairs.
FROZEN_FILES: Final[tuple[str, ...]] = (ANNOTATED_FILE, SPLIT_FILE, "campus_dictionary.csv")
# Strata from the rarest to the most frequent: a site takes the first one among its names.
_RAREST_FIRST: Final[tuple[str, ...]] = ("tail", "mid", "head")

_HUMAN_TASK: Final[str] = "HUMAN-02 (annotate the sample, see data/annotations/README.md)"


def draw_sample(
    distribution: pd.DataFrame, threshold: int, mid_size: int, tail_size: int, seed: int
) -> pd.DataFrame:
    """Return name, occurrences and stratum: every head name plus seeded mid and tail draws.

    Head is ``occurrences >= threshold``, mid is 2 to ``threshold - 1``, tail is 1. Mid is
    drawn first, then tail, both from one ``random.Random(seed)``, without replacement, over
    the names sorted alphabetically, so the draw depends on the names and the seed only.

    Args:
        distribution: Frame with ``name`` and ``occurrences``, as from
            :func:`siteforge.ingestion.quality.name_occurrence_distribution`.
        threshold: Minimum occurrences of a head name.
        mid_size: Names drawn from the middle stratum.
        tail_size: Names drawn from the names occurring once.
        seed: Seed of the draw.

    Returns:
        The sample, head first, then mid, then tail, each ordered by name.

    Raises:
        ValueError: if a name repeats, an occurrence count is below 1, or a stratum has
            fewer names than are to be drawn from it.
    """
    if distribution["name"].duplicated().any():
        raise ValueError("the distribution lists a name more than once")
    if (distribution["occurrences"] < 1).any():
        raise ValueError("every name must occur at least once")
    occurrences = dict(zip(distribution["name"], distribution["occurrences"], strict=True))
    head = sorted(n for n, c in occurrences.items() if c >= threshold)
    mid = sorted(n for n, c in occurrences.items() if 2 <= c < threshold)
    tail = sorted(n for n, c in occurrences.items() if c == 1)
    for stratum, population, size in (("mid", mid, mid_size), ("tail", tail, tail_size)):
        if size > len(population):
            raise ValueError(f"cannot draw {size} {stratum} names from {len(population)}")
    rng = random.Random(seed)
    drawn = {
        "head": head,
        "mid": sorted(rng.sample(mid, mid_size)),
        "tail": sorted(rng.sample(tail, tail_size)),
    }
    rows = [
        {"name": name, "occurrences": int(occurrences[name]), "stratum": stratum}
        for stratum in STRATA
        for name in drawn[stratum]
    ]
    return pd.DataFrame(rows, columns=["name", "occurrences", "stratum"])


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def name_cities(facility_rows: pd.DataFrame) -> pd.Series:
    """List, for each raw name, the cities it was registered with, most frequent first.

    The cities are a hint for the annotator, never evidence for the model (ADR-004).

    Args:
        facility_rows: Frame with ``name`` and ``city`` columns, one row per location.

    Returns:
        A series indexed by name, each value the cities joined by ``"; "``, ties in
        alphabetical order.
    """
    located = facility_rows.dropna(subset=["name", "city"])
    located = located[located["city"].astype(str).str.strip() != ""]
    counts = located.groupby(["name", "city"]).size().reset_index(name="rows")
    counts = counts.sort_values(["name", "rows", "city"], ascending=[True, False, True])
    return counts.groupby("name", sort=True)["city"].agg(CITY_SEPARATOR.join)


def build_template(sample: pd.DataFrame, cities: pd.Series) -> pd.DataFrame:
    """Turn the sample into the template the annotator fills in.

    Args:
        sample: Output of :func:`draw_sample`.
        cities: Output of :func:`name_cities`.

    Returns:
        The columns of :data:`TEMPLATE_COLUMNS`, with ``site_id``, ``cnh_code`` and ``note``
        empty. Rows are ordered by stratum, then first city, then name, accents and case
        ignored, so annotation proceeds in city-sized blocks.
    """
    template = sample.assign(
        cities=sample["name"].map(cities).fillna(""), site_id="", cnh_code="", note=""
    )
    first_city = template["cities"].str.split(CITY_SEPARATOR).str[0]
    order = template.assign(
        _stratum=template["stratum"].map(STRATA.index),
        _no_city=first_city == "",
        _city=first_city.map(_fold),
        _name=template["name"].map(_fold),
    ).sort_values(["_stratum", "_no_city", "_city", "_name", "name"], kind="mergesort")
    return template.loc[order.index, list(TEMPLATE_COLUMNS)].reset_index(drop=True)


def write_template(template: pd.DataFrame, path: Path) -> Path:
    """Write the template as CSV, refusing to replace a template or an annotation.

    Every field is quoted, and the file is UTF-8 with a byte-order mark so that spreadsheet
    applications read the accents correctly.

    Args:
        template: Output of :func:`build_template`.
        path: Destination file.

    Returns:
        The path written.

    Raises:
        FileExistsError: if ``path`` exists, or an annotated file exists beside it.
    """
    for existing in (path, path.parent / ANNOTATED_FILE):
        if existing.exists():
            raise FileExistsError(
                f"{existing} exists: the sample is drawn once and never redrawn (ADR-006)"
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    template.to_csv(
        path, index=False, quoting=csv.QUOTE_ALL, encoding="utf-8-sig", lineterminator="\n"
    )
    return path


def _read(path: Path) -> pd.DataFrame:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"{path} is not UTF-8: save it as 'CSV UTF-8'") from error
    header = text.split("\n", 1)[0]
    separator = ";" if header.count(";") > header.count(",") else ","
    return pd.read_csv(
        path,
        sep=separator,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )


def load_gold_standard(path: Path, template: Path | None = None) -> pd.DataFrame:
    """Load and validate the annotated gold standard; an empty site_id is valid.

    ``site_id`` and ``cnh_code`` are stripped of surrounding whitespace, and an empty value
    becomes null. The file may use commas or semicolons, as spreadsheet applications in a
    Spanish locale do, and may start with a byte-order mark.

    Args:
        path: The annotated file.
        template: The template it was copied from; when given, both must hold the same names.

    Returns:
        The annotation, one row per name, ``occurrences`` as integers.

    Raises:
        FileNotFoundError: if the file is absent, with a message naming HUMAN-02.
        ValueError: listing every failure found, with its line in the file: a missing
            column, a duplicated name, a stratum other than head, mid or tail, names that
            differ from the template's, a site_id that is neither empty, a reserved value nor
            a lowercase slug, two site_id values sharing a cnh_code, or one site_id carrying
            two codes.
    """
    if not path.exists():
        raise FileNotFoundError(f"{path} does not exist yet: {_HUMAN_TASK}")
    frame = _read(path)
    missing = [column for column in TEMPLATE_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    frame = frame[list(TEMPLATE_COLUMNS)].copy()
    for column in ("site_id", "cnh_code", "note"):
        stripped = frame[column].str.strip()
        frame[column] = stripped.where(stripped != "", None)
    line = frame.index + 2  # the header is line 1
    problems: list[str] = []

    duplicated = frame["name"].duplicated(keep=False)
    if duplicated.any():
        problems.append(f"duplicated names on lines {line[duplicated].tolist()}")
    bad_stratum = ~frame["stratum"].isin(STRATA)
    if bad_stratum.any():
        problems.append(f"stratum not head, mid or tail on lines {line[bad_stratum].tolist()}")
    if template is not None:
        expected = set(_read(template)["name"])
        found = set(frame["name"])
        if found != expected:
            problems.append(
                f"names differ from {template.name}: missing {sorted(expected - found)}, "
                f"unexpected {sorted(found - expected)}"
            )
    site_id = frame["site_id"]
    valid = (
        site_id.isna()
        | site_id.isin([MASKED, AMBIGUOUS])
        | site_id.fillna("").str.fullmatch(SITE_ID_PATTERN)
    )
    if not valid.all():
        offending = [
            f"line {n}: {value!r}" for n, value in zip(line[~valid], site_id[~valid], strict=True)
        ]
        problems.append(
            "site_id must be empty, MASKED, AMBIGUOUS or a lowercase slug such as "
            f"'vall-d-hebron': {offending}"
        )
    coded = frame.dropna(subset=["site_id", "cnh_code"])
    for code, ids in coded.groupby("cnh_code")["site_id"].unique().items():
        if len(ids) > 1:
            problems.append(f"cnh_code {code!r} is given to several sites: {sorted(ids)}")
    for site, codes in coded.groupby("site_id")["cnh_code"].unique().items():
        if len(codes) > 1:
            problems.append(f"site_id {site!r} carries several cnh_code values: {sorted(codes)}")
    if problems:
        raise ValueError(f"{path}:\n- " + "\n- ".join(problems))
    try:
        frame["occurrences"] = frame["occurrences"].astype("int64")
    except ValueError as error:
        raise ValueError(f"{path}: occurrences must be whole numbers") from error
    return frame


def annotation_status(gold: pd.DataFrame) -> pd.Series:
    """Classify each annotated name by its site_id.

    Args:
        gold: Output of :func:`load_gold_standard`.

    Returns:
        ``"pending"`` (no site_id yet), ``"masked"``, ``"ambiguous"`` or ``"site"``, one per
        row, with the frame's index.
    """
    site_id = gold["site_id"]
    status = pd.Series("site", index=gold.index, dtype="object")
    status[site_id == MASKED] = "masked"
    status[site_id == AMBIGUOUS] = "ambiguous"
    status[site_id.isna()] = "pending"
    return status


def empty_split() -> pd.DataFrame:
    """Return a split with no site, the state before round 1.

    Returns:
        An empty frame with the columns of :data:`SPLIT_COLUMNS`.
    """
    return pd.DataFrame({column: pd.Series(dtype="object") for column in SPLIT_COLUMNS}).astype(
        {"round": "int64"}
    )


def read_split(path: Path) -> pd.DataFrame:
    """Read the split file, or return an empty split when it does not exist yet.

    Args:
        path: ``data/annotations/site_split.csv``.

    Returns:
        One row per site, with the columns of :data:`SPLIT_COLUMNS`.

    Raises:
        ValueError: if a column is missing, a site appears twice or a side is unknown.
    """
    if not path.exists():
        return empty_split()
    split = pd.read_csv(
        path, dtype={"site_id": str, "split": str, "stratum": str}, keep_default_na=False
    )
    missing = [column for column in SPLIT_COLUMNS if column not in split.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    if split["site_id"].duplicated().any():
        raise ValueError(f"{path}: a site has more than one row")
    if not split["split"].isin(SIDES).all():
        raise ValueError(f"{path}: split must be 'train' or 'test'")
    return split[list(SPLIT_COLUMNS)].astype({"round": "int64"})


def _sites(gold: pd.DataFrame) -> pd.DataFrame:
    named = gold[annotation_status(gold) == "site"]
    rank = named["stratum"].map(_RAREST_FIRST.index)
    rarest = rank.groupby(named["site_id"]).min().map(lambda i: _RAREST_FIRST[i])
    return pd.DataFrame({"site_id": rarest.index, "stratum": rarest.to_numpy()})


def development_sites(gold: pd.DataFrame, development_names: Collection[str]) -> set[str]:
    """Return the annotated sites that have a name the system is developed against.

    A name matches when it normalizes to the same string as a development name (ADR-006):
    another spelling of a hospital the system was built on is that hospital too.

    Args:
        gold: Output of :func:`load_gold_standard`.
        development_names: The names of ``tests/fixtures/er_cases.json``.

    Returns:
        The ``site_id`` values, among sites, with at least one such name.
    """
    developed = {normalize_name(name) for name in development_names} - {""}
    named = gold[annotation_status(gold) == "site"]
    return set(named.loc[named["name"].map(normalize_name).isin(developed), "site_id"])


def assign_split(
    gold: pd.DataFrame,
    split: pd.DataFrame,
    development_names: Collection[str],
    train_fraction: float,
    seed: int,
) -> pd.DataFrame:
    """Return the split extended with one round for the sites that have no side yet.

    The round is one more than the last; with no new site the split comes back unchanged.
    Within each stratum, taken from tail to head, the development sites come first, sorted;
    the other new sites follow, sorted then shuffled with ``random.Random(seed + round -
    1)``. The first ``floor(train_fraction * n + 0.5)`` sites go to train, and every
    development site does, even beyond that share; the rest go to test.

    Args:
        gold: Output of :func:`load_gold_standard`.
        split: The current split, as from :func:`read_split`.
        development_names: Names the system is developed against; their sites go to train.
        train_fraction: Share of each stratum's new sites sent to train.
        seed: Base seed of the draws.

    Returns:
        The existing rows, unchanged and first, then the new round.

    A development site that an earlier round put on the test side keeps its side: its
    development names are left out of the pairs instead (:func:`excluded_development_names`).

    Raises:
        ValueError: naming the sites, if the split holds a site no longer annotated as a
            site (renamed or merged).
    """
    sites = _sites(gold)
    gone = sorted(set(split["site_id"]) - set(sites["site_id"]))
    if gone:
        raise ValueError(f"sites in the split are no longer in the annotation: {gone}")
    developed = development_sites(gold, development_names)
    new = sites[~sites["site_id"].isin(set(split["site_id"]))]
    if new.empty:
        return split
    round_number = int(split["round"].max()) + 1 if len(split) else 1
    rng = random.Random(seed + round_number - 1)
    rows: list[dict[str, object]] = []
    for stratum in _RAREST_FIRST:
        ids = sorted(new.loc[new["stratum"] == stratum, "site_id"])
        first = [site for site in ids if site in developed]
        others = [site for site in ids if site not in developed]
        rng.shuffle(others)
        train = max(math.floor(train_fraction * len(ids) + 0.5), len(first))
        for position, site in enumerate(first + others):
            side = "train" if position < train else "test"
            rows.append({"site_id": site, "split": side, "round": round_number, "stratum": stratum})
    added = pd.DataFrame(rows, columns=list(SPLIT_COLUMNS)).astype({"round": "int64"})
    return pd.concat([split, added], ignore_index=True) if len(split) else added


def append_split(split: pd.DataFrame, path: Path) -> int:
    """Append to the split file the rows it does not hold yet; never rewrite existing rows.

    Args:
        split: Output of :func:`assign_split`.
        path: ``data/annotations/site_split.csv``.

    Returns:
        The number of rows appended.

    Raises:
        ValueError: if the file's rows are not the first rows of ``split``, unchanged.
    """
    existing = read_split(path).reset_index(drop=True)
    head = split.iloc[: len(existing)].reset_index(drop=True)
    if not head.astype(str).equals(existing.astype(str)):
        raise ValueError(f"{path}: existing rows would change; the split is append-only")
    added = split.iloc[len(existing) :]
    if not added.empty:
        added.to_csv(path, mode="a", header=not path.exists(), index=False, lineterminator="\n")
    return len(added)


def excluded_development_names(
    gold: pd.DataFrame, split: pd.DataFrame, development_names: Collection[str]
) -> set[str]:
    """Return the annotated names that are development names of a site on the test side.

    Such a name enters no pair (ADR-006, amended 2026-12-12): the system was built on it, so
    it cannot test the system, and its site, already assigned, does not change side.

    Args:
        gold: Output of :func:`load_gold_standard`.
        split: Output of :func:`read_split` or :func:`assign_split`.
        development_names: The names of ``tests/fixtures/er_cases.json``.

    Returns:
        The raw names, among those annotated with a site.
    """
    developed = {normalize_name(name) for name in development_names} - {""}
    named = gold[annotation_status(gold) == "site"]
    on_test = set(split.loc[split["split"] == "test", "site_id"])
    hit = named["name"].map(normalize_name).isin(developed) & named["site_id"].isin(on_test)
    return set(named.loc[hit, "name"])


def names_with_side(
    gold: pd.DataFrame, split: pd.DataFrame, development_names: Collection[str]
) -> pd.DataFrame:
    """Return name, site_id, stratum and split for the annotated names that enter pairs.

    A name annotated after its site was assigned inherits the side here, with no new row in
    the split. Names whose site has no side yet are left out, and so are masked, ambiguous
    and pending names, and the development names of test-side sites
    (:func:`excluded_development_names`).

    Args:
        gold: Output of :func:`load_gold_standard`.
        split: Output of :func:`read_split` or :func:`assign_split`.
        development_names: The names of ``tests/fixtures/er_cases.json``. Required, so that
            the exclusion can never be skipped by omission.

    Returns:
        One row per name; ``stratum`` is the name's own stratum.
    """
    named = gold[annotation_status(gold) == "site"]
    sides = split.set_index("site_id")["split"]
    excluded = excluded_development_names(gold, split, development_names)
    with_side = named[named["site_id"].isin(sides.index) & ~named["name"].isin(excluded)]
    return pd.DataFrame(
        {
            "name": with_side["name"].to_numpy(),
            "site_id": with_side["site_id"].to_numpy(),
            "stratum": with_side["stratum"].to_numpy(),
            "split": with_side["site_id"].map(sides).to_numpy(),
        }
    )


def frozen_inputs(annotations: Path) -> dict[str, str]:
    """Return the SHA-256 of each file that training freezes (ADR-006).

    Args:
        annotations: The directory holding the annotation, the split and the dictionary.

    Returns:
        File name to digest, for the files of :data:`FROZEN_FILES`; ``"absent"`` for one
        that does not exist.
    """
    return {
        name: file_sha256(annotations / name) if (annotations / name).exists() else "absent"
        for name in FROZEN_FILES
    }


def read_development_names(fixture: Path) -> set[str]:
    """Return the names the system is developed against: those of the phase 30 fixture.

    Args:
        fixture: ``tests/fixtures/er_cases.json``.

    Returns:
        The raw names of its rows.

    Raises:
        FileNotFoundError: if the fixture does not exist, naming phase 30.
    """
    if not fixture.exists():
        raise FileNotFoundError(f"{fixture} not found: the fixture is built in phase 30")
    return {row["name"] for row in json.loads(fixture.read_text(encoding="utf-8"))["rows"]}


def load_annotation(annotations: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return the annotation and the split held in a directory.

    Without the author's file every sampled name is still pending, as in the template.

    Args:
        annotations: The directory holding the template, the annotation and the split.

    Returns:
        The annotation, from :func:`load_gold_standard`, and the split, from
        :func:`read_split`.
    """
    template = annotations / TEMPLATE_FILE
    annotated = annotations / ANNOTATED_FILE
    gold = load_gold_standard(annotated if annotated.exists() else template, template)
    return gold, read_split(annotations / SPLIT_FILE)


def check_ready_to_fit(annotations: Path) -> dict[str, str]:
    """Return the frozen-input digests, or say what is missing before a fit on real pairs.

    Fitting on real pairs freezes the annotation, the split and the campus dictionary
    (ADR-006), so all three must exist and every annotated site must have a side.

    Args:
        annotations: The directory holding the three files.

    Returns:
        Output of :func:`frozen_inputs`, with no file absent.

    Raises:
        ValueError: naming each absent file and the task that produces it, or the number of
            annotated sites still without a side.
    """
    frozen = frozen_inputs(annotations)
    absent = [name for name, digest in frozen.items() if digest == "absent"]
    if absent:
        tasks = {
            ANNOTATED_FILE: "it is HUMAN-02",
            SPLIT_FILE: "a split round writes it (phase 55)",
            "campus_dictionary.csv": "it is HUMAN-01",
        }
        raise ValueError(
            "; ".join(f"{annotations / name} not found: {tasks[name]}" for name in absent)
        )
    gold, split = load_annotation(annotations)
    sites = set(gold.loc[annotation_status(gold) == "site", "site_id"])
    unsided = len(sites - set(split["site_id"]))
    if unsided:
        raise ValueError(
            f"{unsided} annotated sites have no side: a split round is pending (ADR-006)"
        )
    return frozen


def split_counts(
    gold: pd.DataFrame, split: pd.DataFrame, development_names: Collection[str]
) -> pd.DataFrame:
    """Count sites and names per side and site stratum, as a round reports them.

    Args:
        gold: Output of :func:`load_gold_standard`.
        split: Output of :func:`read_split` or :func:`assign_split`.
        development_names: The names of ``tests/fixtures/er_cases.json``.

    Returns:
        Columns ``stratum``, ``split``, ``sites`` and ``names``, strata from tail to head.
        ``names`` counts the names that enter pairs.
    """
    names = names_with_side(gold, split, development_names).groupby("site_id").size()
    counted = split.assign(names=split["site_id"].map(names).fillna(0).astype("int64"))
    table = counted.groupby(["stratum", "split"], as_index=False).agg(
        sites=("site_id", "size"), names=("names", "sum")
    )
    order = table["stratum"].map(_RAREST_FIRST.index) * 2 + table["split"].map(SIDES.index)
    return table.loc[order.sort_values().index].reset_index(drop=True)
