"""Facility names that identify no site: blank names and sponsor placeholders (ADR-016).

A sponsor placeholder such as "Research Site" stands in for a site the registry does not
name. It is flagged, never matched and never paired, and it counts against coverage
(ADR-013). A real hospital name with a sponsor code attached, such as
"Hospital del Mar ( Site 0333)", is not a placeholder: removing the code is the job of
name normalization (phase 40).
"""

import re
from collections.abc import Sequence
from typing import Final

# Closed in ADR-016, before the annotation sample was drawn. Do not edit without amending
# that ADR. Each pattern is matched case-insensitively against the stripped name.
MASKED_NAME_PATTERNS: Final[tuple[str, ...]] = (
    # "Research Site", "Novartis Investigative Site", "GSK Investigational Site",
    # "TG Therapeutics Investigational Trial Site", "Exelixis Clinical Site #28",
    # "Clinical Trial Site", "Investigator Site - Madrid"
    r"\b(research|investigative|investigational( trial)?|clinical|study|trial|investigator)"
    r" site\b",
    # "Local Institution", "Local Institution - 0045"
    r"^local institution\b",
    # "Site 75", "Site # 539", "Site ES34010", "Site Reference ID/Investigator# 23466"
    r"^site\b[\s#:.-]*(number|no\.?|ref(erence)?( id)?\S*)?[\s#:.-]*[a-z]{0,2}\d+\s*$",
    # A bare code: "1201", "ES012", "ES-15", "A25"
    r"^[a-z]{0,2}[\s-]?\d+$",
    # A generic word that names no institution
    r"^(investigators?|research facility|clinical research unit)$",
    # "There are 5 sites in different cities in Spain"
    r"^there are \d+ sites\b",
    # Contact text in place of a name: "For additional information regarding ..."
    r"for additional information",
)

NAME_STATUSES: Final[tuple[str, ...]] = ("blank", "masked", "named")


def is_masked(name: str, patterns: Sequence[str] = MASKED_NAME_PATTERNS) -> bool:
    """Return whether a facility name is a sponsor placeholder rather than a site name.

    Args:
        name: A raw facility name.
        patterns: Regular expressions, matched case-insensitively.

    Returns:
        ``True`` when any pattern matches.
    """
    stripped = name.strip()
    return any(re.search(pattern, stripped, re.IGNORECASE) for pattern in patterns)


def name_status(name: str | None) -> str:
    """Classify a raw facility name by whether an identity can be assigned to it.

    Args:
        name: A raw facility name, or ``None``.

    Returns:
        ``"blank"`` for ``None``, an empty or a whitespace-only name; ``"masked"`` for a
        sponsor placeholder; ``"named"`` otherwise. The share of ``"named"`` rows is the
        coverage of ADR-013.
    """
    if name is None or not name.strip():
        return "blank"
    return "masked" if is_masked(name) else "named"
