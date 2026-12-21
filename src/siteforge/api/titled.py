"""Which titled names the application shows (ADR-015, amended 2026-12-21).

A facility name that carries a physician's title is withheld. That hid whole hospitals whose
official name is a physician's, such as Hospital Universitario Dr. Peset Aleixandre. So the
application shows a titled name when it is the name of a hospital that the Ministry of
Health's Catálogo Nacional de Hospitales lists under a title, and keeps withholding every
other one.

The rule is the application's alone. The records, the reports, the test sample and the logs
withhold every titled name, as :func:`siteforge.ingestion.quality.has_person_title` reads it.
"""

from collections.abc import Collection
from pathlib import Path
from typing import Final

from siteforge.datasets.province import fold
from siteforge.ingestion.curation import read_list
from siteforge.ingestion.quality import has_person_title

# The list, by file name under the curation folder: one row per hospital of the catalogue
# whose official name carries a title.
TITLED_HOSPITALS: Final[str] = "titled_hospital_names.csv"
# A name is an institution's only if it says so: in Spanish, Catalan or English.
INSTITUTION_WORDS: Final[frozenset[str]] = frozenset(
    {
        "hospital",
        "hospitalario",
        "clinica",
        "complejo",
        "complex",
        "institut",
        "instituto",
        "fundacion",
        "centro",
        "consorci",
        "consorcio",
    }
)
# A title is read in full, so that «Dr. Peset» and «Doctor Peset» are one phrase.
_TITLES: Final[dict[str, str]] = {"dr": "doctor", "dra": "doctora"}
_PHRASE: Final[str] = r"[a-z0-9]+( [a-z0-9]+)*"

# A phrase is the words of a listed hospital's distinctive run, in order.
Phrases = Collection[tuple[str, ...]]


def _words(text: str) -> list[str]:
    """Return a name's folded words, with an abbreviated title written in full."""
    return [_TITLES.get(word, word) for word in fold(text).split()]


def read_titled_hospitals(path: Path) -> frozenset[tuple[str, ...]]:
    """Read the phrases of the hospitals whose official name carries a title.

    Args:
        path: ``data/curation/titled_hospital_names.csv``.

    Returns:
        Each row's ``name_phrase``, as its words.

    Raises:
        ValueError: if the column is missing, or a phrase is empty, repeated, not folded
            words, or without a title: a phrase must bind the title to the hospital's name.
    """
    phrases = frozenset(
        tuple(phrase.split()) for phrase in read_list(path, "name_phrase", _PHRASE).values
    )
    in_full = set(_TITLES.values())
    untitled = sorted(" ".join(phrase) for phrase in phrases if not in_full.intersection(phrase))
    if untitled:
        raise ValueError(f"{path}: 'name_phrase' without a title in full: {untitled}")
    return phrases


def is_listed_hospital(name: str, phrases: Phrases) -> bool:
    """Return whether a titled name is a listed hospital's, and carries no other title.

    Args:
        name: A facility name, as written or normalized.
        phrases: Output of :func:`read_titled_hospitals`.

    Returns:
        ``True`` when the name holds an institution word and every title in it belongs to
        an occurrence of a listed phrase, as whole consecutive words. A second title, which
        no phrase covers, is somebody's, and keeps the name withheld.
    """
    words = _words(name)
    if not INSTITUTION_WORDS.intersection(words):
        return False
    covered: set[int] = set()
    for phrase in phrases:
        for start in range(len(words) - len(phrase) + 1):
            if tuple(words[start : start + len(phrase)]) == phrase:
                covered.update(range(start, start + len(phrase)))
    titles = {index for index, word in enumerate(words) if word in _TITLES.values()}
    return bool(titles) and titles <= covered


def is_withheld(name: str, phrases: Phrases) -> bool:
    """Return whether the application withholds a name (ADR-015, amended 2026-12-21).

    Args:
        name: A facility name, as written or normalized.
        phrases: Output of :func:`read_titled_hospitals`; empty withholds every titled name.

    Returns:
        ``True`` when the name carries a personal title and is not a listed hospital's.
    """
    return has_person_title(name) and not is_listed_hospital(name, phrases)
