"""The province of each facility row (ADR-004, amended 2026-12-15 and 2026-12-16; phase 310).

Geography never proves identity. A province may only keep two names apart, or divide the rows
of a name that two sites share into units that are never merged; it never joins names, never
raises a score and never places a name in a site. A row's province is read from its postal
code and its city:

1. *The postal code*: its first two digits, when they are 01 to 52 (Orden de 23 de enero de
   1984, article 2).
2. *The city*, folded and matched exactly against the INE's register of municipalities of
   1 January 2026 and against the INE's names of the 52 provinces, each with its co-official
   forms and its article forms. A province's name gives that province.
3. *A short table* of English names, names of an island, and former official names of a
   province or a municipality, each with a public source. It holds no name the INE's lists
   hold.
4. *Otherwise unknown.* An unknown province vetoes nothing.

The tie-break: when the postal code and the city give different provinces, the row's
province is unknown. A city that gives two provinces, such as a municipality's name that is
also another province's name, places no row by itself; with a postal code, it only checks
it (ADR-004, amended at the domain gate of phase 310).
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.ingestion.quality import PERSON_NAME_PLACEHOLDER, has_person_title

PROVINCE_CODES: Final[frozenset[str]] = frozenset(f"{code:02d}" for code in range(1, 53))
# A province counts for a name only from this many of the name's rows (ADR-004, 2026-12-16).
MIN_ROWS: Final[int] = 2

POSTAL_CODE: Final[str] = "postal_code"
CITY: Final[str] = "city"
PROVINCE_NAME: Final[str] = "province_name"
SHORT_TABLE: Final[str] = "short_table"
DISAGREEMENT: Final[str] = "disagreement"
AMBIGUOUS_CITY: Final[str] = "ambiguous_city"
UNKNOWN: Final[str] = "unknown"
STEPS: Final[tuple[str, ...]] = (
    POSTAL_CODE,
    CITY,
    PROVINCE_NAME,
    SHORT_TABLE,
    DISAGREEMENT,
    AMBIGUOUS_CITY,
    UNKNOWN,
)

MUNICIPALITY_COLUMNS: Final[tuple[str, ...]] = ("province", "municipality", "name")
SHARED_NAME_COLUMNS: Final[tuple[str, ...]] = (
    "normalization",
    "name",
    "province",
    "rows",
    "unit",
)
PROVINCE_COLUMNS: Final[tuple[str, ...]] = ("province", "name")
REGISTRY_ERROR_COLUMNS: Final[tuple[str, ...]] = (
    "name",
    "province",
    "reason",
    "source",
    "read_by",
    "read_on",
)
# The INE's formula, the first words of both tables taken from its site.
INE_CREDIT: Final[str] = (
    "# Elaboración propia con datos extraídos del sitio web del INE: www.ine.es."
)
PLACE_NAME_COLUMNS: Final[tuple[str, ...]] = ("name", "province", "source")
# The INE's own formula for data it did not produce as they are reused (its legal notice).
ACKNOWLEDGEMENT: Final[str] = (
    "# Elaboración propia con datos extraídos del sitio web del INE: www.ine.es. Relación de "
    "municipios y sus códigos por provincias a 1 de enero de 2026, published 4 February 2026. "
    "Built from diccionario26.xlsx by scripts/build_ine_reference.py; "
    "see data/manifests/ine.json."
)
_INE_HEADERS: Final[dict[str, str]] = {"CPRO": "province", "CMUN": "municipality", "NOMBRE": "name"}
_FIVE_DIGITS: Final[re.Pattern[str]] = re.compile(r"(?<!\d)(\d{5})(?!\d)")


def fold(text: str) -> str:
    """Return a place name folded for exact matching.

    Case and accents are folded, and every character that is neither a letter nor a digit,
    such as an apostrophe, a hyphen or a comma, becomes a space.

    Args:
        text: A place name as written.

    Returns:
        The folded name, its words separated by single spaces.
    """
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


def postal_code_digits(postal_code: str | None) -> str | None:
    """Return the five digits of a postal code field, when it holds exactly one such code.

    Args:
        postal_code: The registry's postal code field, or ``None``.

    Returns:
        The five digits, or ``None``.
    """
    if not postal_code:
        return None
    found = _FIVE_DIGITS.search(postal_code)
    return found.group(1) if found else None


def postal_province(postal_code: str | None) -> str | None:
    """Return the province a postal code gives: its first two digits, when they are 01 to 52.

    Args:
        postal_code: The registry's postal code field, or ``None``.

    Returns:
        The two-digit province code, or ``None`` when the field holds no five-digit code
        whose prefix is a province.
    """
    if not postal_code:
        return None
    found = _FIVE_DIGITS.search(postal_code)
    if found is None:
        return None
    prefix = found.group(1)[:2]
    return prefix if prefix in PROVINCE_CODES else None


def name_forms(name: str) -> set[str]:
    """Return the forms of a municipality name as the INE writes it.

    The name itself; each co-official form of a name written with a slash
    (``Donostia/San Sebastián``); and each form whose article the INE writes after a comma,
    with the article moved to the front (``Hospitalet de Llobregat, L'`` gives
    ``L' Hospitalet de Llobregat``).

    Args:
        name: A name of the INE's register.

    Returns:
        Its forms, as written.
    """
    forms = {name, *name.split("/")}
    for form in list(forms):
        if "," in form:
            base, article = form.rsplit(",", 1)
            forms.add(f"{article.strip()} {base.strip()}")
    return {form.strip() for form in forms if form.strip()}


def municipality_provinces(municipalities: pd.DataFrame) -> dict[str, frozenset[str]]:
    """Return each folded form of a municipality name with the provinces that hold it.

    Args:
        municipalities: The register, with columns ``province`` and ``name``.

    Returns:
        Folded form to the provinces of the municipalities that have it; most forms have one.
    """
    by_form: dict[str, set[str]] = {}
    for province, name in zip(municipalities["province"], municipalities["name"], strict=True):
        for form in name_forms(str(name)):
            by_form.setdefault(fold(form), set()).add(str(province))
    return {form: frozenset(provinces) for form, provinces in by_form.items()}


def municipality_codes(municipalities: pd.DataFrame) -> dict[str, frozenset[str]]:
    """Return each folded form of a municipality name with the INE codes that bear it.

    Args:
        municipalities: The register, with columns ``province``, ``municipality`` and ``name``.

    Returns:
        Folded form to five-digit codes, the province's two digits then the municipality's
        three.
    """
    by_form: dict[str, set[str]] = {}
    for province, code, name in zip(
        municipalities["province"],
        municipalities["municipality"],
        municipalities["name"],
        strict=True,
    ):
        for form in name_forms(str(name)):
            by_form.setdefault(fold(form), set()).add(f"{province}{code}")
    return {form: frozenset(codes) for form, codes in by_form.items()}


def read_ine(path: Path) -> pd.DataFrame:
    """Read the INE's register of municipalities from its spreadsheet.

    Args:
        path: ``diccionario26.xlsx``, whose first row is a title and second the headers.

    Returns:
        The columns of :data:`MUNICIPALITY_COLUMNS`, one row per municipality, sorted by code.

    Raises:
        ValueError: if a header is missing, a province code is not 01 to 52, a municipality
            code is not three digits, or a name is empty.
    """
    sheet = pd.read_excel(path, header=1, dtype=str)
    missing = [header for header in _INE_HEADERS if header not in sheet.columns]
    if missing:
        raise ValueError(f"{path}: missing headers {missing}")
    table = sheet.rename(columns=_INE_HEADERS)[list(MUNICIPALITY_COLUMNS)]
    return _checked_register(table, path)


def _checked_register(table: pd.DataFrame, source: Path) -> pd.DataFrame:
    table = table.fillna("").map(lambda value: str(value).strip())
    if not table["province"].isin(PROVINCE_CODES).all():
        raise ValueError(f"{source}: a province code is not 01 to 52")
    if not table["municipality"].str.fullmatch(r"\d{3}").all():
        raise ValueError(f"{source}: a municipality code is not three digits")
    if (table["name"] == "").any():
        raise ValueError(f"{source}: a municipality has no name")
    return table.sort_values(["province", "municipality"]).reset_index(drop=True)


def write_municipalities(table: pd.DataFrame, path: Path) -> Path:
    """Write the register as CSV, its first line acknowledging the source as the INE asks.

    Args:
        table: Output of :func:`read_ine`.
        path: Where to write it.

    Returns:
        The path written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    body = table.to_csv(index=False, lineterminator="\n")
    path.write_text(f"{ACKNOWLEDGEMENT}\n{body}", encoding="utf-8")
    return path


def read_municipalities(path: Path) -> pd.DataFrame:
    """Read a register written by :func:`write_municipalities`.

    Args:
        path: ``data/reference/ine_municipalities_2026.csv``.

    Returns:
        The register, every cell a string.

    Raises:
        ValueError: if the acknowledgement or a column is missing, or a value is malformed.
    """
    text = path.read_text(encoding="utf-8")
    if not text.startswith(ACKNOWLEDGEMENT):
        raise ValueError(f"{path} does not begin with the acknowledgement of its source")
    table = pd.read_csv(path, comment="#", dtype=str, keep_default_na=False)
    missing = [column for column in MUNICIPALITY_COLUMNS if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    return _checked_register(table[list(MUNICIPALITY_COLUMNS)], path)


def read_provinces(path: Path) -> pd.DataFrame:
    """Read the INE's names of the 52 provinces, as its list of province codes writes them.

    Args:
        path: ``data/reference/ine_provinces.csv``.

    Returns:
        Columns ``province`` and ``name``, one row per province.

    Raises:
        ValueError: if the credit to the INE or a column is missing, or the codes are not
            01 to 52, each once, each with a name.
    """
    text = path.read_text(encoding="utf-8")
    if not text.startswith(INE_CREDIT):
        raise ValueError(f"{path} does not begin with the credit to its source")
    table = pd.read_csv(path, comment="#", dtype=str, keep_default_na=False)
    missing = [column for column in PROVINCE_COLUMNS if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    table = table[list(PROVINCE_COLUMNS)]
    if sorted(table["province"]) != sorted(PROVINCE_CODES) or (table["name"] == "").any():
        raise ValueError(f"{path}: the provinces are not 01 to 52, each once with a name")
    return table


def read_place_names(
    path: Path,
    register: Mapping[str, frozenset[str]],
    province_names: Mapping[str, frozenset[str]],
) -> dict[str, str]:
    """Read the short table of place names: each folded name with its province.

    Args:
        path: ``data/reference/place_names.csv``.
        register: Output of :func:`municipality_provinces` on the register.
        province_names: Output of :func:`municipality_provinces` on the INE's provinces.

    Returns:
        Folded name to province code.

    Raises:
        ValueError: if a column is missing; a province is not 01 to 52; a source is not an
            address on the web; a name repeats once folded; or one of the INE's lists holds
            the name, so that the line would add nothing or contradict them.
    """
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [column for column in PLACE_NAME_COLUMNS if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    places: dict[str, str] = {}
    for name, province, source in zip(
        table["name"], table["province"], table["source"], strict=True
    ):
        key = fold(name)
        if province not in PROVINCE_CODES:
            raise ValueError(f"{path}: {name!r} has the province {province!r}, not 01 to 52")
        if not source.startswith("https://"):
            raise ValueError(f"{path}: {name!r} has no source on the web")
        if key in places:
            raise ValueError(f"{path}: {name!r} repeats another line once folded")
        if key in register or key in province_names:
            raise ValueError(f"{path}: {name!r} is in the INE's lists, which decide it")
        places[key] = province
    return places


@dataclass(frozen=True)
class Placed:
    """A row's province and the step that decided it.

    Attributes:
        province: The two-digit province code, or ``None`` when it is unknown.
        step: One of :data:`STEPS`.
        postal: The province the postal code gives, if any.
        city: The provinces the city gives, through the register or the short table.
    """

    province: str | None
    step: str
    postal: str | None = None
    city: tuple[str, ...] = ()


def row_province(
    postal_code: str | None,
    city: str | None,
    register: Mapping[str, frozenset[str]],
    province_names: Mapping[str, frozenset[str]],
    place_names: Mapping[str, str],
) -> Placed:
    """Return a facility row's province, by ADR-004's steps and its tie-break.

    Args:
        postal_code: The row's postal code field, or ``None``.
        city: The row's city field, or ``None``.
        register: Output of :func:`municipality_provinces` on the register.
        province_names: Output of :func:`municipality_provinces` on the INE's provinces.
        place_names: Output of :func:`read_place_names`.

    Returns:
        The province and the step that decided it.
    """
    from_postal = postal_province(postal_code)
    key = fold(city) if city else ""
    from_register = register.get(key, frozenset())
    from_name = province_names.get(key, frozenset())
    from_short = frozenset({place_names[key]}) if key in place_names else frozenset()
    from_city = from_register | from_name | from_short
    city_step = CITY if from_register else PROVINCE_NAME if from_name else SHORT_TABLE
    given = tuple(sorted(from_city))
    if from_postal is not None:
        if from_city and from_postal not in from_city:
            return Placed(None, DISAGREEMENT, from_postal, given)
        return Placed(from_postal, POSTAL_CODE, from_postal, given)
    if len(from_city) == 1:
        return Placed(given[0], city_step, None, given)
    if from_city:
        return Placed(None, AMBIGUOUS_CITY, None, given)
    return Placed(None, UNKNOWN)


def facility_rows(records: Iterable[Mapping[str, Any]], country: str) -> pd.DataFrame:
    """Return one row per location of a country, with what reading its province needs.

    Args:
        records: Bronze study records, as the registry's API returns them.
        country: The registry's name of the country, such as ``Spain``.

    Returns:
        Columns ``nct_id``, ``location_index``, ``name``, ``city`` and ``zip``; a missing
        field is ``None``.
    """
    rows: list[tuple[Any, ...]] = []
    for record in records:
        protocol = record.get("protocolSection") or {}
        nct_id = (protocol.get("identificationModule") or {}).get("nctId")
        locations = (protocol.get("contactsLocationsModule") or {}).get("locations") or []
        for index, location in enumerate(locations):
            if location.get("country") == country:
                rows.append(
                    (
                        nct_id,
                        index,
                        location.get("facility"),
                        location.get("city"),
                        location.get("zip"),
                    )
                )
    # Object columns keep a missing field as None, where a string column would hold NaN.
    table = pd.DataFrame(
        rows, columns=["nct_id", "location_index", "name", "city", "zip"], dtype=object
    )
    return table.astype({"location_index": "int64"})


def counted_provinces(
    keys: Sequence[str], provinces: Sequence[str | None]
) -> dict[str, dict[str, int]]:
    """Return, for each name, the provinces that count: those of at least two of its rows.

    Args:
        keys: Each row's normalized name.
        provinces: Each row's province, ``None`` when unknown.

    Returns:
        Name to its provinces that count, each with its rows. A name with none maps to an
        empty mapping; a name whose every row is unknown is absent.
    """
    counts: dict[str, Counter[str]] = {}
    for key, province in zip(keys, provinces, strict=True):
        if province is not None:
            counts.setdefault(key, Counter())[province] += 1
    return {
        key: {province: rows for province, rows in sorted(by.items()) if rows >= MIN_ROWS}
        for key, by in counts.items()
    }


def shared_names(counted: Mapping[str, Mapping[str, int]]) -> dict[str, dict[str, int]]:
    """Return the names that two sites share: at least two provinces count for each.

    Args:
        counted: Output of :func:`counted_provinces`.

    Returns:
        Each shared name with its provinces that count, sorted by name.
    """
    return {
        key: dict(provinces) for key, provinces in sorted(counted.items()) if len(provinces) >= 2
    }


def shared_by_normalization(
    names: Sequence[str | None],
    statuses: Sequence[str],
    placed: Sequence[Placed],
    normalizations: Mapping[str, Callable[[str], str]],
) -> dict[str, dict[str, dict[str, int]]]:
    """Return the shared names under each normalization, from the named rows only.

    Args:
        names: Each row's facility name as written.
        statuses: Each row's name status; only ``named`` rows count.
        placed: Each row's output of :func:`row_province`.
        normalizations: Label (``v2``, ``v3``) to the function that normalizes a name.

    Returns:
        Label to the output of :func:`shared_names`. A name that normalizes to nothing is
        left out.
    """
    named = [index for index, status in enumerate(statuses) if status == "named"]
    shared: dict[str, dict[str, dict[str, int]]] = {}
    for label, normalize in normalizations.items():
        keyed = [(normalize(str(names[index])), placed[index].province) for index in named]
        kept = [(key, province) for key, province in keyed if key]
        shared[label] = shared_names(
            counted_provinces([key for key, _ in kept], [province for _, province in kept])
        )
    return shared


def read_registry_errors(path: Path) -> frozenset[tuple[str, str]]:
    """Read the units of a shared name that the domain review judged a registry error.

    Their rows go into no unit, as the rows of a province with fewer than two rows do
    (ADR-004, amended at the domain gate of phase 310).

    Args:
        path: ``data/curation/registry_error_units.csv``.

    Returns:
        Each unit, as its normalized name and its province.

    Raises:
        ValueError: if a column is missing, a province is not 01 to 52, or a line has no
            reason, no source on the web (several are separated by spaces), or no reader.
    """
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [column for column in REGISTRY_ERROR_COLUMNS if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    units = set()
    columns = (table[column].astype(str) for column in ("name", "province", "reason", "source"))
    for name, province, reason, source, reader in zip(*columns, table["read_by"], strict=True):
        if province not in PROVINCE_CODES:
            raise ValueError(f"{path}: {name!r} has the province {province!r}")
        sources = source.split()
        if not (reason and sources and all(url.startswith("https://") for url in sources)):
            raise ValueError(f"{path}: {name!r} lacks a reason or a source on the web")
        if not reader:
            raise ValueError(f"{path}: {name!r} does not say who read it")
        units.add((name, province))
    return frozenset(units)


def shared_names_table(
    shared: Mapping[str, Mapping[str, Mapping[str, int]]],
    registry_errors: frozenset[tuple[str, str]] = frozenset(),
) -> pd.DataFrame:
    """Return the shared names of each normalization as one row per name and province.

    Args:
        shared: Normalization (``v2`` or ``v3``) to the output of :func:`shared_names`.
        registry_errors: Output of :func:`read_registry_errors`.

    Returns:
        The columns of :data:`SHARED_NAME_COLUMNS`, sorted, every cell text as read back:
        ``unit`` is ``no`` for a registry error, whose rows go into no unit, else ``yes``.

    Raises:
        ValueError: if a shared name carries a person's title, which ADR-015 withholds from
            every generated file; or a registry error is no unit of any shared name.
    """
    lines = []
    for normalization, names in sorted(shared.items()):
        for name, provinces in sorted(names.items()):
            if has_person_title(name):
                raise ValueError("a shared name carries a person's title; read it by eye")
            for province, rows in sorted(provinces.items()):
                unit = "no" if (name, province) in registry_errors else "yes"
                lines.append((normalization, name, province, str(rows), unit))
    found = {(name, province) for _, name, province, _, _ in lines}
    unused = sorted(registry_errors - found)
    if unused:
        raise ValueError(f"registry errors that are no unit of a shared name: {unused}")
    return pd.DataFrame(lines, columns=list(SHARED_NAME_COLUMNS))


def read_shared_names(path: Path) -> pd.DataFrame:
    """Read the frozen list of shared names.

    Args:
        path: ``data/curation/shared_names.csv``.

    Returns:
        The table, every cell a string.

    Raises:
        ValueError: if a column is missing.
    """
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [column for column in SHARED_NAME_COLUMNS if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    return table[list(SHARED_NAME_COLUMNS)]


def _shown(city: object) -> str:
    """Return a city field as a record may show it (ADR-015)."""
    if not isinstance(city, str) or not city.strip():
        return ""
    return PERSON_NAME_PLACEHOLDER if has_person_title(city) else city.strip()


def province_record(
    rows: pd.DataFrame,
    statuses: Sequence[str],
    placed: Sequence[Placed],
    place_names: Mapping[str, str],
    shared: Mapping[str, Mapping[str, Mapping[str, int]]],
) -> dict[str, Any]:
    """Return phase 310's record: places and counts, never a facility name.

    Args:
        rows: Output of :func:`facility_rows`.
        statuses: Each row's name status: ``blank``, ``masked`` or ``named``.
        placed: Each row's output of :func:`row_province`.
        place_names: The short table.
        shared: Normalization to its shared names; only their number is recorded.

    Returns:
        The record, ready to write.
    """
    named = [status == "named" for status in statuses]
    cities = [_shown(city) for city in rows["city"]]
    zips = [str(value).strip() if isinstance(value, str) else "" for value in rows["zip"]]

    def by_step(selected: Sequence[bool]) -> dict[str, int]:
        found = Counter(place.step for place, keep in zip(placed, selected, strict=True) if keep)
        return {step: found.get(step, 0) for step in STEPS}

    def tally(step: str, key: Any) -> list[dict[str, Any]]:
        rows_of: Counter[Any] = Counter()
        named_of: Counter[Any] = Counter()
        for index, place in enumerate(placed):
            if place.step == step:
                rows_of[key(index, place)] += 1
                named_of[key(index, place)] += named[index]
        ordered = sorted(rows_of, key=lambda item: (-rows_of[item], str(item)))
        return [
            {"place": item, "rows": rows_of[item], "named_rows": named_of[item]} for item in ordered
        ]

    everyone = [True] * len(placed)
    disagreements = tally(
        DISAGREEMENT,
        lambda i, place: (cities[i], place.postal, ",".join(place.city)),
    )
    return {
        "facility_rows": {"all": len(placed), "named": sum(named)},
        "by_step": {"all": by_step(everyone), "named": by_step(named)},
        "placed": {
            "all": sum(place.province is not None for place in placed),
            "named": sum(
                place.province is not None
                for place, keep in zip(placed, named, strict=True)
                if keep
            ),
        },
        "postal_codes_unread": sum(
            bool(code) and place.postal is None for code, place in zip(zips, placed, strict=True)
        ),
        "disagreements": [
            {
                "city": item["place"][0],
                "postal_province": item["place"][1],
                "city_provinces": item["place"][2],
                "rows": item["rows"],
                "named_rows": item["named_rows"],
            }
            for item in disagreements
        ],
        "ambiguous_cities": [
            {"city": item["place"], "rows": item["rows"], "named_rows": item["named_rows"]}
            for item in tally(AMBIGUOUS_CITY, lambda i, place: cities[i])
        ],
        "unknown_cities": [
            {"city": item["place"], "rows": item["rows"], "named_rows": item["named_rows"]}
            for item in tally(UNKNOWN, lambda i, place: cities[i])
        ],
        "short_table_lines": len(place_names),
        "shared_names": {normalization: len(names) for normalization, names in shared.items()},
    }


def render_province_record(record: Mapping[str, Any]) -> str:
    """Render phase 310's record as Markdown.

    Args:
        record: Output of :func:`province_record`.

    Returns:
        The document.
    """
    total, named = record["facility_rows"]["all"], record["facility_rows"]["named"]
    lines = [
        "# Version 3's facility rows: the province of each",
        "",
        "Generated by `scripts/province.py`. Do not edit by hand. Places and counts only.",
        "",
        "Decided before the run: ADR-004, amended 2026-12-15 and 2026-12-16.",
        "",
        "| Step | All rows | Named rows |",
        "|---|---|---|",
        *(
            f"| {step.replace('_', ' ')} | {record['by_step']['all'][step]:,} | "
            f"{record['by_step']['named'][step]:,} |"
            for step in STEPS
        ),
        f"| **Province known** | **{record['placed']['all']:,} of {total:,}** | "
        f"**{record['placed']['named']:,} of {named:,}** |",
        "",
        f"A postal code field that gives no province: {record['postal_codes_unread']:,} rows. "
        f"The short table has {record['short_table_lines']} lines. Names that two sites "
        "share, frozen in `data/curation/shared_names.csv`: "
        + ", ".join(f"{count} under {norm}" for norm, count in record["shared_names"].items())
        + ".",
        "",
        "## The postal code and the city disagree",
        "",
        "| City as written | Postal code's province | City's provinces | Rows | Named rows |",
        "|---|---|---|---|---|",
        *(
            f"| {item['city']} | {item['postal_province']} | {item['city_provinces']} | "
            f"{item['rows']} | {item['named_rows']} |"
            for item in record["disagreements"]
        ),
        "",
        "## Cities left unknown",
        "",
        "| City as written | Rows | Named rows |",
        "|---|---|---|",
        *(
            f"| {item['city'] or '(empty)'} | {item['rows']} | {item['named_rows']} |"
            for item in [*record["ambiguous_cities"], *record["unknown_cities"]]
        ),
        "",
    ]
    return "\n".join(lines)
