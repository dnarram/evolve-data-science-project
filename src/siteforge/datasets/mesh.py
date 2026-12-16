"""MeSH as the registry uses it: a reference table of the extract's terms (phase 305).

The registry gives each trial its own MeSH terms and their ancestors, each with its MeSH
identifier. The reference table holds, for every identifier the extract or the sample
carries, its name in MeSH 2025, whether it is a descriptor or a supplementary concept, a
descriptor's tree numbers, and the descriptors a supplementary concept is mapped to. It also
holds the descriptors those concepts map to and their ancestors, which the extract may not
carry: the registry gives a supplementary concept no ancestors, so its trials are found
through these (ADR-018, amended 2026-12-16).

MeSH 2025 is the year whose names the registry uses (ADR-002, amended 2026-12-15). The
table is built from the U.S. National Library of Medicine's files by
``scripts/build_mesh_reference.py``, and every row says so (ADR-007, amended 2026-12-15).
"""

import gzip
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Final

import pandas as pd

YEAR: Final[int] = 2025
DESCRIPTOR: Final[str] = "descriptor"
SUPPLEMENTARY: Final[str] = "supplementary"
REFERENCE_COLUMNS: Final[tuple[str, ...]] = (
    "mesh_id",
    "name",
    "kind",
    "tree_numbers",
    "mapped_to",
    "carried",
)
# Whether the extract or the sample carries the identifier, or the table holds it only for a
# supplementary concept's mapping.
CARRIED: Final[str] = "yes"
MAPPING_ONLY: Final[str] = "no"
# Several tree numbers, or several mapped descriptors, share one cell.
SEPARATOR: Final[str] = ";"
ACKNOWLEDGEMENT: Final[str] = (
    "# MeSH 2025, courtesy of the U.S. National Library of Medicine. Built from desc2025.xml "
    "and supp2025.xml by scripts/build_mesh_reference.py; see data/manifests/mesh.json."
)


def extract_terms(records: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """Return every MeSH identifier the records carry, with the name the registry gives it.

    Args:
        records: Bronze study records, as the registry's API returns them.

    Returns:
        Identifier to name, from each record's own terms and their ancestors.

    Raises:
        ValueError: if one identifier carries two names, which would mean two vocabularies.
    """
    terms: dict[str, str] = {}
    for record in records:
        browse = (record.get("derivedSection") or {}).get("conditionBrowseModule") or {}
        for entry in (browse.get("meshes") or []) + (browse.get("ancestors") or []):
            identifier, name = entry["id"], entry["term"]
            if terms.setdefault(identifier, name) != name:
                raise ValueError(f"{identifier} is called both {terms[identifier]!r} and {name!r}")
    return terms


def _records(path: Path, tag: str) -> Iterable[ET.Element]:
    """Yield each record element of an NLM MeSH XML file, plain or gzipped, one at a time."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as handle:
        for _, element in ET.iterparse(handle, events=("end",)):
            if element.tag == tag:
                yield element
                element.clear()


def read_descriptors(
    path: Path, wanted: Iterable[str] | None = None
) -> dict[str, tuple[str, list[str]]]:
    """Return the name and tree numbers of descriptors in an NLM descriptor file.

    Args:
        path: ``desc2025.xml``, or its gzipped form.
        wanted: The identifiers to keep; every descriptor when ``None``.

    Returns:
        Identifier to its name and its tree numbers, in the file's order.
    """
    keep = None if wanted is None else set(wanted)
    found: dict[str, tuple[str, list[str]]] = {}
    for element in _records(path, "DescriptorRecord"):
        identifier = element.findtext("DescriptorUI") or ""
        if keep is None or identifier in keep:
            name = element.findtext("DescriptorName/String") or ""
            numbers = [n.text for n in element.findall("TreeNumberList/TreeNumber") if n.text]
            found[identifier] = (name, numbers)
    return found


def read_supplementary(path: Path, wanted: Iterable[str]) -> dict[str, tuple[str, list[str]]]:
    """Return the name and mapped descriptors of each wanted supplementary concept.

    Args:
        path: ``supp2025.xml``, or its gzipped form.
        wanted: The identifiers to keep.

    Returns:
        Identifier to its name and the identifiers of the descriptors it is mapped to. An
        asterisk, which marks a major mapping in the file, is dropped.
    """
    keep = set(wanted)
    found: dict[str, tuple[str, list[str]]] = {}
    for element in _records(path, "SupplementalRecord"):
        identifier = element.findtext("SupplementalRecordUI") or ""
        if identifier in keep:
            name = element.findtext("SupplementalRecordName/String") or ""
            mapped = [
                (node.text or "").lstrip("*")
                for node in element.findall(
                    "HeadingMappedToList/HeadingMappedTo/DescriptorReferredTo/DescriptorUI"
                )
            ]
            found[identifier] = (name, [m for m in mapped if m])
    return found


def _ancestors(numbers: Iterable[str], by_number: Mapping[str, str]) -> set[str]:
    """Return the descriptors whose tree numbers are prefixes of the given ones."""
    found = set()
    for number in numbers:
        parts = number.split(".")
        for size in range(1, len(parts)):
            ancestor = by_number.get(".".join(parts[:size]))
            if ancestor is not None:
                found.add(ancestor)
    return found


def reference_table(
    terms: Mapping[str, str],
    descriptors: Mapping[str, tuple[str, list[str]]],
    supplementary: Mapping[str, tuple[str, list[str]]],
) -> pd.DataFrame:
    """Return the reference table: one row per identifier, sorted by identifier.

    Every identifier the records carry has a row. So does every descriptor a carried
    supplementary concept is mapped to, and every ancestor of those, marked as not carried.

    Args:
        terms: Output of :func:`extract_terms`.
        descriptors: Output of :func:`read_descriptors`, holding at least the carried
            descriptors, the mapped ones and their ancestors.
        supplementary: Output of :func:`read_supplementary`.

    Returns:
        The columns of :data:`REFERENCE_COLUMNS`.

    Raises:
        ValueError: if an identifier is in neither file, or if its name there is not the
            registry's: then the registry does not use MeSH of :data:`YEAR`.
    """
    rows: dict[str, tuple[str, str, str, str, str, str]] = {}
    for identifier in sorted(terms):
        numbers: list[str] = []
        mapped: list[str] = []
        if identifier in descriptors:
            name, numbers = descriptors[identifier]
            kind = DESCRIPTOR
        elif identifier in supplementary:
            name, mapped = supplementary[identifier]
            kind = SUPPLEMENTARY
        else:
            raise ValueError(f"{identifier} ({terms[identifier]!r}) is not in MeSH {YEAR}")
        if name != terms[identifier]:
            raise ValueError(
                f"{identifier} is {terms[identifier]!r} in the registry and {name!r} in MeSH "
                f"{YEAR}: the registry does not use MeSH {YEAR}"
            )
        rows[identifier] = (
            identifier,
            name,
            kind,
            SEPARATOR.join(numbers),
            SEPARATOR.join(mapped),
            CARRIED,
        )
    by_number = {number: ui for ui, (_, numbers) in descriptors.items() for number in numbers}
    for identifier, (_, _, kind, _, mapped_cell, _) in list(rows.items()):
        if kind != SUPPLEMENTARY or not mapped_cell:
            continue
        mapped = mapped_cell.split(SEPARATOR)
        missing = [ui for ui in mapped if ui not in descriptors]
        if missing:
            raise ValueError(f"{identifier} maps to {missing}, which are not in MeSH {YEAR}")
        wanted = set(mapped) | _ancestors(
            (number for ui in mapped for number in descriptors[ui][1]), by_number
        )
        for ui in sorted(wanted - set(rows)):
            name, numbers = descriptors[ui]
            rows[ui] = (ui, name, DESCRIPTOR, SEPARATOR.join(numbers), "", MAPPING_ONLY)
    return pd.DataFrame([rows[key] for key in sorted(rows)], columns=list(REFERENCE_COLUMNS))


def write_reference(table: pd.DataFrame, path: Path) -> Path:
    """Write the reference table as CSV, its first line acknowledging the source.

    Args:
        table: Output of :func:`reference_table`.
        path: Where to write it.

    Returns:
        The path written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    body = table.to_csv(index=False, lineterminator="\n")
    path.write_text(f"{ACKNOWLEDGEMENT}\n{body}", encoding="utf-8")
    return path


def read_reference(path: Path) -> pd.DataFrame:
    """Read a reference table written by :func:`write_reference`.

    Args:
        path: ``data/reference/mesh_2025_trees.csv``.

    Returns:
        The table, every cell a string, an empty cell an empty string.

    Raises:
        ValueError: if the acknowledgement or a column is missing.
    """
    text = path.read_text(encoding="utf-8")
    if not text.startswith(ACKNOWLEDGEMENT):
        raise ValueError(f"{path} does not begin with the acknowledgement of its source")
    table = pd.read_csv(path, comment="#", dtype=str, keep_default_na=False)
    missing = [column for column in REFERENCE_COLUMNS if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    return table[list(REFERENCE_COLUMNS)]
