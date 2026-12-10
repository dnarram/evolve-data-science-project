"""Build the frozen test fixture of site-name pathologies, tests/fixtures/er_cases.json.

Usage:
    uv run python scripts/build_fixtures.py [--refreeze]

Reads only the local Bronze extract and its manifest (ADR-014). The fixture is frozen: an
existing file is replaced only with ``--refreeze`` (ADR-007). Its ``_entity`` labels serve
unit tests only; they are not the gold standard (ADR-006).
"""

import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.datasets.masked import is_masked
from siteforge.ingestion.manifest import verify_pinned
from siteforge.ingestion.quality import cohort_frame, has_person_title, load_bronze

FAMILY: Final[str] = "vall-d-hebron"
CLEAN_NAME: Final[str] = "Hospital Universitari Vall d'Hebron"
HOME_CITY: Final[str] = "Barcelona"

VOCABULARY: Final[tuple[str, ...]] = (
    "clean",
    "html entity",
    "apostrophe variant",
    "accent variant",
    "misspelling",
    "sponsor code",
    "department suffix",
    "campus institute",
    "other variant",
    "wrong city",
    "shared centroid",
    "negative - must not merge",
)

# Matched on the accent-folded, lower-cased name.
SPONSOR_CODES: Final[dict[str, str]] = {
    "( Site 3716)": r"\(\s*site\s*#?\s*\d+\s*\)",
    "/ID# 265290": r"/\s*id\s*#\s*\d+(-\d+)?",
    "724-01 -": r"^\s*\d{3}-\d{2}\s*-",
    "- PPDS": r"-\s*ppds\b",
    "- EPON": r"-\s*epon\b",
    ", Site #536": r",?\s*\bsite\s*#\s*\d+\s*$",
    "Site 133:": r"^\s*site\s*\d+\s*:",
}
DEPARTMENT: Final[str] = (
    r"\s*[;,(-]?\s*\b(servicio|servico|servei|service|department|departamento|departament|"
    r"dept|unidad|unitat|unit|pharmacy|farmacia)\b.*$"
)
HTML_ENTITY: Final[str] = r"&#?\w+;"
# Matched on the raw name: a mojibake or typographic character in place of the apostrophe.
APOSTROPHE: Final[str] = r"(?<=\bd)[?´`’‘](?=\s*hebr)"
MISSPELLING: Final[str] = r"universitarsi|univesitari"
CAMPUS_INSTITUTE: Final[str] = r"\bvhi[or]\b"

# Chosen by hand, and confirmed by the author, as different sites.
SHARED_CENTROID: Final[dict[str, str]] = {
    "Hospital de la Santa Creu i Sant Pau": "sant-pau",
    "Hospital del Mar": "hospital-del-mar",
}
NEGATIVE_PAIR: Final[dict[str, str]] = {
    "Hospital Universitario Virgen del Rocio": "virgen-del-rocio",
    "Hospital Universitario Virgen Macarena": "virgen-macarena",
}
OTHERS_PER_SPONSOR_CODE: Final[int] = 3

MODIFICATIONS: Final[str] = (
    "facility name, city and coordinates of selected locations; no value changed"
)


def fold(text: str) -> str:
    """Return the text without accents, lower-cased."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def _has_accent(name: str) -> bool:
    return any(c.isalpha() and unicodedata.normalize("NFKD", c) != c for c in name)


def _department_after_name(folded: str) -> bool:
    match = re.search(DEPARTMENT, folded)
    return match is not None and match.start() > folded.find("hebron")


def _sponsor_codes(name: str) -> list[str]:
    folded = fold(name)
    return [label for label, pattern in SPONSOR_CODES.items() if re.search(pattern, folded)]


def cases_of(name: str) -> list[str]:
    """Return the name-level cases of a Vall d'Hebron family name, in vocabulary order."""
    folded = fold(name)
    found = {
        "clean": name == CLEAN_NAME,
        "html entity": bool(re.search(HTML_ENTITY, name)),
        "apostrophe variant": bool(re.search(APOSTROPHE, name, re.IGNORECASE)),
        "accent variant": _has_accent(name),
        "misspelling": bool(re.search(MISSPELLING, folded)),
        "sponsor code": bool(_sponsor_codes(name)),
        "department suffix": _department_after_name(folded),
        "campus institute": bool(re.search(CAMPUS_INSTITUTE, folded)) and "hebron" not in folded,
    }
    cases = [case for case in VOCABULARY if found.get(case)]
    return cases or ["other variant"]


def expect_clean(name: str) -> bool:
    """Return whether the name is the clean name once its deterministic noise is removed.

    Entities are decoded, apostrophe variants replaced by ``'``, sponsor codes and a trailing
    department removed; the rest must equal the clean name, ignoring case, accents and
    whitespace. Typos are not noise, so a misspelt name is never expected to be clean.
    """
    text = re.sub(APOSTROPHE, "'", html.unescape(name), flags=re.IGNORECASE)
    text = fold(text)
    for pattern in SPONSOR_CODES.values():
        text = re.sub(pattern, " ", text)
    text = re.sub(DEPARTMENT, "", text)
    return " ".join(text.split()) == " ".join(fold(CLEAN_NAME).split())


def _with_wrong_city(cases: list[str]) -> list[str]:
    return [c for c in cases if c != "other variant"] + ["wrong city"]


def _location(frame: pd.DataFrame, name: str, city: str) -> tuple[float | None, float | None]:
    rows = frame[(frame["name"] == name) & (frame["city"] == city)]
    located = rows.dropna(subset=["latitude", "longitude"])
    if located.empty:
        return None, None
    counts = located.groupby(["latitude", "longitude"]).size().reset_index(name="n")
    best = counts.sort_values(["n", "latitude", "longitude"], ascending=[False, True, True])
    return float(best.iloc[0]["latitude"]), float(best.iloc[0]["longitude"])


def _cities(frame: pd.DataFrame, name: str) -> list[str]:
    counts = frame[frame["name"] == name].groupby("city").size().reset_index(name="n")
    return counts.sort_values(["n", "city"], ascending=[False, True])["city"].tolist()


def _row(
    frame: pd.DataFrame, name: str, city: str, cases: list[str], entity: str | None
) -> dict[str, Any]:
    latitude, longitude = _location(frame, name, city)
    return {
        "_cases": cases,
        "_entity": entity,
        "_expect_clean": expect_clean(name) if entity == FAMILY else False,
        "name": name,
        "city": city,
        "latitude": latitude,
        "longitude": longitude,
    }


def select_cases(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Return the fixture rows chosen from the cohort frame, each tagged with its cases.

    Every Vall d'Hebron family name yields one row with its most frequent city, plus one
    ``wrong city`` row for each other city that is not Barcelona; only the reference row of
    the clean name is tagged ``clean``. Each sponsor-code pattern adds the three most
    frequent other names carrying it, with no asserted site. The shared-centroid and
    negative cases are the hand-chosen hospitals above. Names carrying a physician's title
    are never written (ADR-015).

    Args:
        frame: Output of :func:`siteforge.ingestion.quality.cohort_frame`.

    Returns:
        The rows, ordered by entity (unasserted last), then name, then city.
    """
    named = frame[frame["name"].notna() & (frame["name"].str.strip() != "")]
    named = named[~named["name"].map(has_person_title)]
    folded = named["name"].map(fold)
    family = named[folded.str.contains("hebron") | folded.str.contains(CAMPUS_INSTITUTE)]
    rows: list[dict[str, Any]] = []
    for name in sorted(family["name"].unique()):
        cases = cases_of(name)
        cities = _cities(family, name)
        main = cases if cities[0] == HOME_CITY else _with_wrong_city(cases)
        rows.append(_row(family, name, cities[0], main, FAMILY))
        for city in cities[1:]:
            if city != HOME_CITY:
                extra = _with_wrong_city([c for c in cases if c != "clean"])
                rows.append(_row(family, name, city, extra, FAMILY))
    others = named[~named["name"].isin(family["name"]) & ~named["name"].map(is_masked)]
    counts = others.groupby("name").size().reset_index(name="n")
    counts = counts.sort_values(["n", "name"], ascending=[False, True])
    for pattern in SPONSOR_CODES.values():
        carriers = counts[counts["name"].map(lambda n, p=pattern: bool(re.search(p, fold(n))))]
        for name in carriers["name"].head(OTHERS_PER_SPONSOR_CODE):
            rows.append(_row(others, name, _cities(others, name)[0], ["sponsor code"], None))
    for case, chosen in (
        ("shared centroid", SHARED_CENTROID),
        ("negative - must not merge", NEGATIVE_PAIR),
    ):
        for name, entity in chosen.items():
            rows.append(_row(named, name, _cities(named, name)[0], [case], entity))
    return sorted(
        rows, key=lambda r: (r["_entity"] is None, r["_entity"] or "", r["name"], r["city"])
    )


def write_fixture(
    rows: list[dict[str, Any]], dest: Path, snapshot_id: str, extracted_at: str
) -> int:
    """Write the fixture file with its freeze metadata and return the row count.

    One row per line, keys sorted, so that a refreeze shows as a readable diff.
    """
    meta = {
        "extracted_at": extracted_at,
        "frozen": True,
        "modifications": MODIFICATIONS,
        "snapshot_id": snapshot_id,
        "source": "ClinicalTrials.gov",
    }
    lines = [json.dumps(row, ensure_ascii=False, sort_keys=True) for row in rows]
    body = ",\n  ".join(lines)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(
        f'{{\n"_meta": {json.dumps(meta, ensure_ascii=False, sort_keys=True)},\n'
        f'"rows": [\n  {body}\n]\n}}\n',
        encoding="utf-8",
    )
    return len(rows)


def main() -> None:
    """Build the fixture and print the number of rows per case."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bronze", type=Path, default=Path("data/bronze/studies.jsonl"))
    parser.add_argument("--manifest", type=Path, default=Path("data/manifests/bronze.json"))
    parser.add_argument("--out", type=Path, default=Path("tests/fixtures/er_cases.json"))
    parser.add_argument("--refreeze", action="store_true", help="replace an existing fixture")
    args = parser.parse_args()
    if args.out.exists() and not args.refreeze:
        sys.exit(f"Refused: {args.out} is frozen (ADR-007); pass --refreeze to rebuild it")

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    records = load_bronze(args.bronze)
    verify_pinned(records, manifest)
    frame = cohort_frame(records, manifest["filters"]["country"])
    rows = select_cases(frame)
    count = write_fixture(rows, args.out, manifest["snapshot_id"], manifest["extracted_at"])
    print(f"Wrote {count} rows to {args.out}")
    for case in VOCABULARY:
        n = sum(case in row["_cases"] for row in rows)
        print(f"  {case}: {n}")
    print(f"  _expect_clean: {sum(row['_expect_clean'] for row in rows)}")


if __name__ == "__main__":
    main()
