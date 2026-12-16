"""Version 3's oncology rules, read from the MeSH reference table.

The rules are those of ADR-002 and ADR-018, amended 2026-12-16.

- **A descriptor qualifies as oncology** when it has a tree number in the Neoplasms branch
  outside eight subtrees that hold no tumour a sponsor treats, and no tree number under the
  paraneoplastic syndromes; or when it is one of the neoplasms MeSH files outside that branch
  (route E's list). Three descriptors qualify all the same, and seven benign tumours never do.
- **For the cohort**, the neoplastic processes (C04.697: metastasis, residual neoplasm,
  circulating tumour cells) count too: a trial the registry indexes only as Neoplasm
  Metastasis is a cancer trial. They are no indication, so the first screen and the catalogue
  leave them out (ADR-002, amended 2026-12-16 at phase 305).
- **A supplementary concept** qualifies through a descriptor it is mapped to.
- **A trial is oncology** when one of its own terms qualifies for the cohort.
- **The first screen** offers qualifying descriptors that are not organising headings and not
  on the curated list of terms it leaves out.
- **The catalogue** offers qualifying terms that are not on the list of terms it leaves out.
"""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from typing import Final

import pandas as pd

from siteforge.datasets.mesh import DESCRIPTOR, SEPARATOR, SUPPLEMENTARY

NEOPLASMS_BRANCH: Final[str] = "C04"
# Cysts; Hamartoma; Neoplasms, Multiple Primary; Neoplasms, Second Primary; Neoplastic
# Processes; Neoplastic Syndromes, Hereditary; Precancerous Conditions; Pregnancy
# Complications, Neoplastic.
NON_TUMOUR_SUBTREES: Final[tuple[str, ...]] = (
    "C04.182",
    "C04.445",
    "C04.651",
    "C04.692",
    "C04.697",
    "C04.700",
    "C04.834",
    "C04.850",
)
# The subtree the cohort counts and the first screen and the catalogue do not.
NEOPLASTIC_PROCESSES: Final[str] = "C04.697"
COHORT_EXCLUDED_SUBTREES: Final[tuple[str, ...]] = tuple(
    subtree for subtree in NON_TUMOUR_SUBTREES if subtree != NEOPLASTIC_PROCESSES
)
PARANEOPLASTIC: Final[str] = "C04.730"
# Neoplasms, Unknown Primary; Smoldering Multiple Myeloma; Preleukemia.
QUALIFY_ALL_THE_SAME: Final[frozenset[str]] = frozenset({"D009382", "D000075122", "D011289"})
# Leiomyoma; Hemangioma; Hemangioma, Capillary; Dupuytren Contracture; Fibroma;
# Osteochondroma; Exostoses, Multiple Hereditary.
BENIGN_NOT_TREATED: Final[frozenset[str]] = frozenset(
    {"D007889", "D006391", "D018324", "D004387", "D005350", "D015831", "D005097"}
)
# The branch's organising headings that the first screen names by tree number; the other
# organising headings come from a curated list.
ROOT_HEADINGS: Final[frozenset[str]] = frozenset({"C04", "C04.588", "C04.557"})


def _under(number: str, root: str) -> bool:
    return number == root or number.startswith(root + ".")


@dataclass(frozen=True)
class Reference:
    """The MeSH reference table, indexed for the rules.

    Attributes:
        kind: Each identifier's kind, descriptor or supplementary concept.
        trees: Each descriptor's tree numbers.
        mapped: Each supplementary concept's mapped descriptors.
    """

    kind: dict[str, str]
    trees: dict[str, tuple[str, ...]]
    mapped: dict[str, tuple[str, ...]]

    @classmethod
    def from_table(cls, table: pd.DataFrame) -> "Reference":
        """Index a reference table read by :func:`siteforge.datasets.mesh.read_reference`.

        Args:
            table: The reference table.

        Returns:
            The index.
        """

        def cells(value: str) -> tuple[str, ...]:
            return tuple(value.split(SEPARATOR)) if value else ()

        return cls(
            kind=dict(zip(table["mesh_id"], table["kind"], strict=True)),
            trees={
                ui: cells(n) for ui, n in zip(table["mesh_id"], table["tree_numbers"], strict=True)
            },
            mapped={
                ui: cells(m) for ui, m in zip(table["mesh_id"], table["mapped_to"], strict=True)
            },
        )


def _qualifies(
    ui: str, reference: Reference, extra: Collection[str], excluded: Sequence[str]
) -> bool:
    numbers = reference.trees[ui]
    if ui in BENIGN_NOT_TREATED:
        return False
    if ui in QUALIFY_ALL_THE_SAME or ui in extra:
        return True
    if any(_under(number, PARANEOPLASTIC) for number in numbers):
        return False
    return any(
        _under(number, NEOPLASMS_BRANCH) and not any(_under(number, s) for s in excluded)
        for number in numbers
    )


def descriptor_qualifies(ui: str, reference: Reference, extra: Collection[str]) -> bool:
    """Return whether a descriptor qualifies as an indication (ADR-002, amended 2026-12-16).

    This is the rule the first screen and the catalogue read: the neoplastic processes do not
    qualify, because none of them is an indication.

    Args:
        ui: A descriptor's identifier.
        reference: The MeSH reference.
        extra: Route E's descriptors: neoplasms MeSH files outside the Neoplasms branch.

    Returns:
        Whether it qualifies.

    Raises:
        KeyError: if the reference does not hold the descriptor.
    """
    return _qualifies(ui, reference, extra, NON_TUMOUR_SUBTREES)


def cohort_descriptor_qualifies(ui: str, reference: Reference, extra: Collection[str]) -> bool:
    """Return whether a descriptor makes a trial oncology: the cohort's rule.

    As :func:`descriptor_qualifies`, but the neoplastic processes count: a trial the
    registry indexes only as Neoplasm Metastasis is a cancer trial.

    Args:
        ui: A descriptor's identifier.
        reference: The MeSH reference.
        extra: As in :func:`descriptor_qualifies`.

    Returns:
        Whether it qualifies for the cohort.
    """
    return _qualifies(ui, reference, extra, COHORT_EXCLUDED_SUBTREES)


def term_qualifies(ui: str, reference: Reference, extra: Collection[str]) -> bool:
    """Return whether a term qualifies as an indication.

    A descriptor qualifies by itself; a supplementary concept, through a descriptor it is
    mapped to.

    Args:
        ui: A MeSH identifier the reference holds.
        reference: The MeSH reference.
        extra: As in :func:`descriptor_qualifies`.

    Returns:
        Whether it qualifies.
    """
    if reference.kind[ui] == SUPPLEMENTARY:
        return any(descriptor_qualifies(m, reference, extra) for m in reference.mapped[ui])
    return descriptor_qualifies(ui, reference, extra)


def cohort_term_qualifies(ui: str, reference: Reference, extra: Collection[str]) -> bool:
    """Return whether a term makes a trial oncology, by the cohort's rule.

    Args:
        ui: A MeSH identifier the reference holds.
        reference: The MeSH reference.
        extra: As in :func:`descriptor_qualifies`.

    Returns:
        Whether it qualifies for the cohort.
    """
    if reference.kind[ui] == SUPPLEMENTARY:
        return any(cohort_descriptor_qualifies(m, reference, extra) for m in reference.mapped[ui])
    return cohort_descriptor_qualifies(ui, reference, extra)


def oncology_trial(own: Iterable[str], reference: Reference, extra: Collection[str]) -> bool:
    """Return whether a trial is oncology: one of its own terms qualifies for the cohort.

    Args:
        own: The identifiers of the trial's own MeSH terms.
        reference: The MeSH reference.
        extra: As in :func:`descriptor_qualifies`.

    Returns:
        Whether the trial is oncology.
    """
    return any(cohort_term_qualifies(ui, reference, extra) for ui in own)


def in_catalogue(
    ui: str, reference: Reference, extra: Collection[str], left_out: Collection[str]
) -> bool:
    """Return whether the catalogue offers a term (ADR-018, amended 2026-12-16).

    Args:
        ui: A MeSH identifier the reference holds.
        reference: The MeSH reference.
        extra: As in :func:`descriptor_qualifies`.
        left_out: The curated terms the catalogue never offers.

    Returns:
        Whether it is a qualifying term that the catalogue does not leave out.
    """
    return ui not in left_out and term_qualifies(ui, reference, extra)


def offered_first(
    ui: str,
    reference: Reference,
    extra: Collection[str],
    organising: Collection[str],
    left_out: Collection[str] = (),
) -> bool:
    """Return whether the first screen may offer a term (ADR-018, amended 2026-12-16).

    Args:
        ui: A MeSH identifier the reference holds.
        reference: The MeSH reference.
        extra: As in :func:`descriptor_qualifies`.
        organising: The curated organising headings, besides the branch's three roots.
        left_out: The curated terms the first screen never offers.

    Returns:
        Whether it is a qualifying descriptor that is neither an organising heading nor left
        out.
    """
    if reference.kind[ui] != DESCRIPTOR or ui in organising or ui in left_out:
        return False
    if any(number in ROOT_HEADINGS for number in reference.trees[ui]):
        return False
    return descriptor_qualifies(ui, reference, extra)
