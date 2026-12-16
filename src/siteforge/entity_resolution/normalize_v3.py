"""Normalization v3: version 2's normalization, with apostrophes read as spaces (ADR-021).

A candidate of version 3, defined in ADR-021 (amended 2026-12-16):

- an elided article written without its apostrophe and joined to a capitalised word in the
  raw name is restored first: ``dHebron`` becomes ``d Hebron``, ``lHospitalet`` becomes
  ``l Hospitalet``;
- version 2's normalization runs unchanged;
- each apostrophe then becomes a space, so that ``vall d'hebron`` and ``vall d hebron`` are
  one name.

Nothing else: it still guesses nothing. Version 2's ``normalize_name`` is not touched.
"""

import re
from typing import Final

from siteforge.entity_resolution.normalize import normalize_name

# A lowercase d or l that starts a word and touches a capital letter: an elided article.
_ELIDED_ARTICLE: Final[re.Pattern[str]] = re.compile(r"\b([dl])(?=[A-ZÀ-ÖØ-Þ])")


def restore_elided_articles(raw: str) -> str:
    """Separate an elided article written without its apostrophe from the word it joins.

    Args:
        raw: A raw registry facility name.

    Returns:
        The name, with a space after each such article.
    """
    return _ELIDED_ARTICLE.sub(r"\1 ", raw)


def normalize_name_v3(raw: str) -> str:
    """Return the version 3 canonical form of a raw registry facility name.

    Args:
        raw: A raw registry facility name.

    Returns:
        Version 2's canonical form of the name with its elided articles restored, every
        apostrophe read as a space, and its words separated by single spaces.
    """
    return " ".join(normalize_name(restore_elided_articles(raw)).replace("'", " ").split())
