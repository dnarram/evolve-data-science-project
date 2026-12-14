"""Deterministic normalization of facility names (phase 40). This is baseline B2 (ADR-006).

Normalization removes noise that has one right answer — HTML entities, broken apostrophes,
sponsor codes, a trailing department, accents, spellings of a legal form, spacing and case
— and nothing else. It never matches, guesses or corrects a typo: two names it maps to the
same string are "the same site by normalization only", which is what baseline B2 measures.
It takes a name and returns a name; nothing geographic enters (ADR-004).
"""

import html
import re
import unicodedata
from typing import Final

# A `?` after an elided `d` or `l` is a mojibake apostrophe (`d?Hebron`, `l?Hospitalet`).
# Elsewhere a `?` usually stood for a dash; it is left as it is rather than guessed.
_APOSTROPHES: Final[tuple[tuple[str, str], ...]] = (
    (r"(?<=\b[dlDL])\?(?=\w)", "'"),
    (r"[´`’‘ʼ′]", "'"),
    (r"'{2,}", "'"),
)

# Sponsor-assigned site codes, matched case-insensitively wherever they appear.
SPONSOR_CODE_PATTERNS: Final[tuple[str, ...]] = (
    r"\(\s*site\s*#?\s*\d+\s*\)",  # ( Site 3716), (Site # 194)
    r"/\s*id\s*#\s*\d+(-\d+)?",  # /ID# 265290, /ID# 1116-0534
    r"^\s*\d{3}-\d{2}\s*-",  # 724-01 - Hospital ...
    r"-\s*ppds\b",  # ... - PPDS
    r"-\s*epon\b",  # ... - EPON
    r",?\s*\bsite\s*#\s*\d+\s*$",  # ..., Site #536 / ... Site#243
    r"^\s*site\s*\d+\s*:",  # Site 133: Hospital ...
)

_DEPARTMENT: Final[str] = (
    r"\b(servicios?|servico|servei|service|departments?|departamento|departament|dept|"
    r"unidad|unitat|unit|pharmacy|farmacia)\b"
)
_INSTITUTION: Final[str] = (
    r"\b(hospital\w*|hosp|h|cl[ií]nic\w*|instit\w*|inst|fundaci\w*|foundation|centr[eo]|"
    r"center|complejo|complexo|consorci\w*|corporaci\w*)\b"
)
_SEPARATOR: Final[str] = r"[;,(/\-–]"
_MAX_QUALIFIER_WORDS: Final[int] = 3

# Spellings of one legal or institutional form, applied to accent-folded text.
# Each replacement ends with a space, so that "Hosp.Univ" cannot glue two words together.
_LEGAL_FORMS: Final[tuple[tuple[str, str], ...]] = (
    # C.H.U. goes first: the H.U. rule would otherwise take its last two letters.
    (r"\bc\s*\.\s*h\s*\.\s*u\b\.?", "complejo hospitalario universitario "),
    (r"\bh\s*\.\s*u\b\.?", "hospital universitario "),  # H.U., H. U.
    (r"\bc\s*\.\s*h\b\.?", "complejo hospitalario "),  # C.H.
    (r"\bhosp\b\.?", "hospital "),
    (r"\bh\b(\.|(?=\s))", "hospital "),  # H Vall d'Hebron, H. Clinico, H.Vall
    (r"\b(universitari[oa]?|univ|uni)\b\.?", "universitario "),
    (r"\bgral\b\.?", "general "),
    (r"\bcomplexo\b", "complejo "),
    (r"\bfundacio\b", "fundacion "),
    (r"\binstitut\b", "instituto "),
    (r"\bpolitecnic\b", "politecnico "),
)


def unescape_html(name: str) -> str:
    """Decode HTML entities, e.g. 'd&#39;Hebron' becomes "d'Hebron".

    Args:
        name: A facility name.

    Returns:
        The name with every HTML entity decoded.
    """
    return html.unescape(name)


def unify_apostrophes(name: str) -> str:
    """Map ?, '', ` and the typographic apostrophes to a single ASCII apostrophe.

    A ``?`` is taken for an apostrophe only after an elided ``d`` or ``l``, as in
    ``d?Hebron``; anywhere else it is left unchanged.

    Args:
        name: A facility name.

    Returns:
        The name with one kind of apostrophe.
    """
    for pattern, replacement in _APOSTROPHES:
        name = re.sub(pattern, replacement, name)
    return name


def strip_sponsor_codes(name: str) -> str:
    """Remove sponsor-assigned site codes appended to a facility name.

    Handles patterns such as '( Site 3716)', '/ID# 265290', '724-01 -', '- PPDS'
    and '- EPON', wherever they appear in the string, and the trailing ', Site #536' and
    leading 'Site 133:' also seen in the registry.

    Args:
        name: A facility name.

    Returns:
        The name without the codes; spacing is tidied later.
    """
    for pattern in SPONSOR_CODE_PATTERNS:
        name = re.sub(pattern, " ", name, flags=re.IGNORECASE)
    return name


def _qualifier_start(name: str, department: re.Match[str]) -> int:
    before = name[: department.start()]
    separators = list(re.finditer(_SEPARATOR, before))
    if separators:
        between = before[separators[-1].end() :]
        words = between.split()
        if len(words) <= _MAX_QUALIFIER_WORDS and not re.search(
            _INSTITUTION, between, re.IGNORECASE
        ):
            return separators[-1].start()
    return department.start()


def strip_department_suffix(name: str) -> str:
    """Remove a trailing service or department qualifier from a hospital name.

    The qualifier starts at a department word (Servicio, Servei, Department, Unidad,
    Unit, Pharmacy...), or at the separator up to three words before it, and runs to the
    end. It is removed only when no institution word (Hospital, Clínica, Instituto,
    Fundación, Centro...) follows it and some name precedes it, so a department written
    before the hospital's name is kept.

    Args:
        name: A facility name.

    Returns:
        The name without its trailing department.
    """
    for department in re.finditer(_DEPARTMENT, name, re.IGNORECASE):
        if re.search(_INSTITUTION, name[department.start() :], re.IGNORECASE):
            continue
        start = _qualifier_start(name, department)
        if re.search(r"\w", name[:start]):
            return name[:start]
    return name


def fold_unicode(name: str) -> str:
    """Strip accents and diacritics via NFKD decomposition, preserving letters.

    Args:
        name: A facility name.

    Returns:
        The name with every combining mark removed.
    """
    decomposed = unicodedata.normalize("NFKD", name)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def canonicalize_legal_forms(name: str) -> str:
    """Normalize legal and institutional forms to a single spelling.

    For example 'Hospital Universitario', 'Hospital Universitari' and 'H. U.'
    all reduce to a common token. Expects accent-folded text; returns lower case.

    Args:
        name: An accent-folded facility name.

    Returns:
        The lower-cased name with one spelling per form.
    """
    name = name.lower()
    for pattern, replacement in _LEGAL_FORMS:
        name = re.sub(pattern, replacement, name)
    return name


def collapse_whitespace(name: str) -> str:
    """Trim, collapse runs of whitespace, and drop leading or trailing punctuation.

    Args:
        name: A facility name.

    Returns:
        The name with single spaces and no punctuation at either end, brackets apart.
    """
    name = " ".join(name.split())
    return re.sub(r"^[^\w(\[]+|[^\w)\]]+$", "", name)


def normalize_name(raw: str) -> str:
    """Return the canonical form of a raw registry facility name.

    Applies unescaping, apostrophe unification, sponsor-code and department-suffix
    stripping, accent folding, legal-form canonicalization, whitespace collapsing
    and case folding, in that order.

    Args:
        raw: A facility name as registered.

    Returns:
        The canonical form; an empty string for empty or whitespace-only input.
    """
    # Composed form first: a decomposed accent would hide a letter from the patterns below.
    name = unify_apostrophes(unescape_html(unicodedata.normalize("NFC", raw)))
    name = strip_department_suffix(strip_sponsor_codes(name))
    name = canonicalize_legal_forms(fold_unicode(name))
    return collapse_whitespace(name).casefold()
