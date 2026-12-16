"""The condition-text table: route T's trials, admitted by their text.

ADR-002, amended 2026-12-16. A trial the registry indexes with no MeSH term is admitted to
version 3's cohort only through this table: one row per phrase of text, mapped to one
descriptor, validated on the indexed trials before the draw. It reads what route T reads:
the title, the conditions and the keywords.

A phrase is kept when, of at least :data:`MIN_TRIALS` indexed trials whose text holds it, at
least :data:`MIN_PRECISION` carry its descriptor, or a descendant of it, among their own
terms. A basket phrase maps to Neoplasms only; it is right on any oncology trial. A phrase
that is not kept falls back to its broader phrase, and finally to the root.
"""

import csv
import re
import unicodedata
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from siteforge.datasets.oncology import Reference, oncology_trial

MIN_TRIALS: Final[int] = 20
MIN_PRECISION: Final[float] = 0.95
ROOT: Final[str] = "D009369"  # Neoplasms
TABLE_COLUMNS: Final[tuple[str, ...]] = (
    "phrase",
    "mesh_id",
    "basket",
    "broader",
    "approved_by",
    "approved_on",
    "note",
)
# A closed list of plurals, so that a phrase in the singular finds them; nothing is guessed.
PLURALS: Final[dict[str, str]] = {
    "cancers": "cancer",
    "tumors": "tumor",
    "neoplasms": "neoplasm",
    "carcinomas": "carcinoma",
    "lymphomas": "lymphoma",
    "leukemias": "leukemia",
    "sarcomas": "sarcoma",
    "melanomas": "melanoma",
    "gliomas": "glioma",
    "myelomas": "myeloma",
    "metastases": "metastasis",
    "malignancies": "malignancy",
    "neoplasias": "neoplasia",
}


def fold(text: str) -> tuple[str, ...]:
    """Return a text's tokens, folded.

    Case, accents and ligatures are folded, tumour is written tumor, and the closed list of
    plurals becomes singular.

    Args:
        text: Any text.

    Returns:
        Its tokens, in order.
    """
    # NFKD keeps no letter of the ligatures, so "œsophageal" would lose its "o" (phase 305).
    joined = text.replace("œ", "oe").replace("Œ", "Oe").replace("æ", "ae").replace("Æ", "Ae")
    plain = unicodedata.normalize("NFKD", joined).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"tumour", "tumor", plain)
    return tuple(PLURALS.get(token, token) for token in re.findall(r"[a-z0-9]+", plain))


@dataclass(frozen=True)
class Phrase:
    """One row of the table.

    Attributes:
        tokens: The phrase, folded.
        mesh_id: The descriptor it maps to.
        basket: Whether it is basket wording, mapped to Neoplasms only.
        broader: The folded phrase it falls back to, if any.
    """

    tokens: tuple[str, ...]
    mesh_id: str
    basket: bool
    broader: tuple[str, ...]


def read_table(path: Path) -> list[Phrase]:
    """Read the condition-text table.

    Args:
        path: ``data/curation/condition_text.csv``.

    Returns:
        Its phrases, in file order.

    Raises:
        ValueError: if a column is missing, a phrase repeats or is empty, a basket phrase
            maps elsewhere than Neoplasms, a broader phrase is not in the table, or a row
            lacks who approved it and when.
    """
    rows = list(csv.DictReader(path.read_text(encoding="utf-8").splitlines()))
    missing = [column for column in TABLE_COLUMNS if rows and column not in rows[0]]
    if missing or not rows:
        raise ValueError(f"{path}: missing columns {missing or list(TABLE_COLUMNS)}")
    phrases = []
    for row in rows:
        tokens = fold(row["phrase"])
        basket = row["basket"].strip().lower() == "yes"
        if not tokens:
            raise ValueError(f"{path}: an empty phrase")
        if basket and row["mesh_id"] != ROOT:
            raise ValueError(f"{path}: basket phrase {row['phrase']!r} maps elsewhere than {ROOT}")
        if not row["approved_by"].strip() or not row["approved_on"].strip():
            raise ValueError(f"{path}: {row['phrase']!r} lacks who approved it or when")
        phrases.append(Phrase(tokens, row["mesh_id"].strip(), basket, fold(row["broader"])))
    folded = [phrase.tokens for phrase in phrases]
    repeated = sorted({" ".join(t) for t in folded if folded.count(t) > 1})
    if repeated:
        raise ValueError(f"{path}: repeated phrases: {repeated}")
    orphans = sorted(
        {" ".join(p.broader) for p in phrases if p.broader and p.broader not in folded}
    )
    if orphans:
        raise ValueError(f"{path}: broader phrases not in the table: {orphans}")
    return phrases


def trial_texts(record: Mapping[str, Any]) -> list[str]:
    """Return the texts route T reads: the title, then each condition, then each keyword.

    Args:
        record: A study record.

    Returns:
        The texts, in that order.
    """
    protocol = record.get("protocolSection") or {}
    module = protocol.get("conditionsModule") or {}
    return [
        str((protocol.get("identificationModule") or {}).get("briefTitle") or ""),
        *(str(value) for value in module.get("conditions") or []),
        *(str(value) for value in module.get("keywords") or []),
    ]


def find(phrases: Sequence[Phrase], texts: Iterable[str]) -> list[Phrase]:
    """Return the phrases a trial's texts hold, the longest winning where two overlap.

    Args:
        phrases: The table.
        texts: Output of :func:`trial_texts`.

    Returns:
        The phrases found, each once, in table order.
    """
    found: set[tuple[str, ...]] = set()
    by_length = sorted(phrases, key=lambda phrase: -len(phrase.tokens))
    for text in texts:
        tokens = fold(text)
        covered = [False] * len(tokens)
        for phrase in by_length:
            size = len(phrase.tokens)
            for start in range(len(tokens) - size + 1):
                if tokens[start : start + size] == phrase.tokens and not all(
                    covered[start : start + size]
                ):
                    found.add(phrase.tokens)
                    covered[start : start + size] = [True] * size
    return [phrase for phrase in phrases if phrase.tokens in found]


def _descends(own: str, descriptor: str, reference: Reference) -> bool:
    if own == descriptor:
        return True
    roots = reference.trees.get(descriptor, ())
    return any(
        number == root or number.startswith(root + ".")
        for number in reference.trees.get(own, ())
        for root in roots
    )


@dataclass(frozen=True)
class PhraseCheck:
    """How one phrase did on the indexed trials.

    Attributes:
        trials: Indexed trials whose texts hold the phrase.
        right: Of those, the ones whose own terms carry its descriptor or a descendant (for
            a basket phrase: the ones that are oncology).
        kept: Whether it passes :data:`MIN_TRIALS` and :data:`MIN_PRECISION`.
    """

    trials: int
    right: int
    kept: bool

    @property
    def precision(self) -> float:
        """Return the share of right trials, or 0 when the phrase found none."""
        return self.right / self.trials if self.trials else 0.0


def validate(
    phrases: Sequence[Phrase],
    indexed: Iterable[tuple[Sequence[str], Sequence[str]]],
    reference: Reference,
    extra: Collection[str],
) -> dict[tuple[str, ...], PhraseCheck]:
    """Check every phrase on the indexed trials, with the thresholds of ADR-002.

    Args:
        phrases: The table.
        indexed: For each indexed trial, its own term identifiers and its texts.
        reference: The MeSH reference.
        extra: Route E's descriptors.

    Returns:
        Each phrase's check, by its folded tokens.
    """
    counts = {phrase.tokens: [0, 0] for phrase in phrases}
    for own, texts in indexed:
        for phrase in find(phrases, texts):
            counts[phrase.tokens][0] += 1
            if phrase.basket:
                right = oncology_trial(own, reference, extra)
            else:
                right = any(_descends(ui, phrase.mesh_id, reference) for ui in own)
            counts[phrase.tokens][1] += right
    return {
        tokens: PhraseCheck(n, right, n >= MIN_TRIALS and right >= MIN_PRECISION * n)
        for tokens, (n, right) in counts.items()
    }


def assign(
    phrases: Sequence[Phrase], checks: Mapping[tuple[str, ...], PhraseCheck], texts: Iterable[str]
) -> set[str]:
    """Return the descriptors a no-MeSH trial receives from its texts.

    Each phrase found gives its descriptor when it was kept; otherwise its broader phrase's,
    up the chain; otherwise Neoplasms, the root.

    Args:
        phrases: The table.
        checks: Output of :func:`validate`.
        texts: The trial's texts, from :func:`trial_texts`.

    Returns:
        The descriptors; empty when no phrase is found, and the trial is not admitted.
    """
    by_tokens = {phrase.tokens: phrase for phrase in phrases}
    assigned = set()
    for phrase in find(phrases, texts):
        current: Phrase | None = phrase
        seen: set[tuple[str, ...]] = set()
        while current is not None and not checks[current.tokens].kept:
            seen.add(current.tokens)
            nxt = by_tokens.get(current.broader) if current.broader else None
            current = None if nxt is None or nxt.tokens in seen else nxt
        assigned.add(current.mesh_id if current is not None else ROOT)
    return assigned
