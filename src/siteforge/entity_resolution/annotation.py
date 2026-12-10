"""The hand annotation of site names: sample, template and validation (ADR-006, phase 50).

Annotation is human work (HUMAN-02). Nothing here fills in a site identifier: it draws the
canonical sample once, writes the template the author fills in, and checks what comes back.
No function writes to the annotated file.
"""

import csv
import random
import unicodedata
from pathlib import Path
from typing import Final

import pandas as pd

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
