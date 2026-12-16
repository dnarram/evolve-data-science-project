"""Version 3's new test sample: the frame, the pool, the names seen, the draw (phase 315).

ADR-006, amended 2026-12-15 and 2026-12-16.

- **The frame** is the product's cohort on version 3's extract, without withdrawn trials.
- **Strata.** A raw name's occurrences are its facility rows in the frame, and they set its
  stratum: head (10 or more), middle (2 to 9) or tail (1).
- **The pool** leaves out the 476 development names, placeholders, the names that two sites
  share, the names that are only a person's name, and every name seen during design.
- **The draw** takes every head name of the pool and seeded samples of the middle and the
  tail, once, then shuffles the rows with the same seed.
- **The template** proposes nothing: it holds what the registry gives, and an empty
  ``site_id`` and ``note``.
"""

import hashlib
import random
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3, restore_elided_articles
from siteforge.ingestion.quality import has_person_title

THRESHOLD: Final[int] = 10
MID_SIZE: Final[int] = 138
TAIL_SIZE: Final[int] = 232
SEED: Final[int] = 42
STRATA: Final[tuple[str, ...]] = ("head", "mid", "tail")
TEMPLATE_COLUMNS: Final[tuple[str, ...]] = (
    "name",
    "occurrences",
    "stratum",
    "cities",
    "trials",
    "site_id",
    "note",
)
SEEN_COLUMNS: Final[tuple[str, ...]] = ("name", "shown_in")
# Why a frame name is not in the pool, in the order the reasons are checked.
DEVELOPMENT: Final[str] = "development"
PLACEHOLDER: Final[str] = "placeholder"
SHARED: Final[str] = "shared"
PERSON: Final[str] = "person"
SEEN: Final[str] = "seen"
REASONS: Final[tuple[str, ...]] = (DEVELOPMENT, PLACEHOLDER, SHARED, PERSON, SEEN)
# A name the seen list may not show as written appears as its digest (ADR-015).
DIGEST_PREFIX: Final[str] = "sha256:"
SEPARATOR: Final[str] = "; "
_WORD: Final[re.Pattern[str]] = re.compile(r"[a-z0-9]+")


def stratum(occurrences: int) -> str:
    """Return the stratum of a name from its occurrences (ADR-006).

    Args:
        occurrences: The name's facility rows in the frame.

    Returns:
        ``head``, ``mid`` or ``tail``.
    """
    if occurrences >= THRESHOLD:
        return "head"
    return "mid" if occurrences >= 2 else "tail"


def frame_names(rows: pd.DataFrame) -> pd.DataFrame:
    """Return each raw name of the frame with its occurrences, stratum, cities and trials.

    Args:
        rows: The frame's facility rows, with ``nct_id``, ``name`` and ``city``.

    Returns:
        Columns ``name``, ``occurrences``, ``stratum``, ``cities`` (most frequent first) and
        ``trials`` (sorted), one row per name as written, sorted by name. Blank names are
        left out.
    """
    named = rows[rows["name"].map(lambda n: isinstance(n, str) and bool(n.strip()))]
    entries = []
    for name, group in named.groupby("name", sort=True):
        cities = Counter(c.strip() for c in group["city"] if isinstance(c, str) and c.strip())
        ordered = sorted(cities, key=lambda city: (-cities[city], city))
        occurrences = len(group)
        entries.append(
            {
                "name": str(name),
                "occurrences": occurrences,
                "stratum": stratum(occurrences),
                "cities": SEPARATOR.join(ordered),
                "trials": SEPARATOR.join(sorted(set(group["nct_id"]))),
            }
        )
    columns = ["name", "occurrences", "stratum", "cities", "trials"]
    return pd.DataFrame(entries, columns=columns)


def fold_words(text: str) -> list[str]:
    """Return a text's words: runs of letters or digits, case and accents folded.

    Args:
        text: Any text.

    Returns:
        The words, in order.
    """
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return _WORD.findall(plain)


def name_digest(name: str) -> str:
    """Return the digest by which a name that may not be shown is listed (ADR-015).

    Args:
        name: A facility name as written.

    Returns:
        The SHA-256 of the name's folded words, joined by single spaces.
    """
    return hashlib.sha256(" ".join(fold_words(name)).encode("utf-8")).hexdigest()


def name_forms(name: str) -> set[tuple[str, ...]]:
    """Return the forms in which a text may show a name: as written, and normalized.

    Args:
        name: A facility name as written.

    Returns:
        The folded words of the name as written, of the name with its elided articles
        restored, and of its version 2 and version 3 normalizations: each form that has words.
    """
    forms = {
        tuple(fold_words(name)),
        tuple(fold_words(restore_elided_articles(name))),
        tuple(fold_words(normalize_name(name))),
        tuple(fold_words(normalize_name_v3(name))),
    }
    return {form for form in forms if form}


class TextIndex:
    """The texts read for names seen during design, indexed by their words."""

    def __init__(self, documents: Mapping[str, str]) -> None:
        """Index the documents.

        Args:
            documents: Each document's label, such as its path, with its text.
        """
        self._joined: dict[str, str] = {}
        self._postings: dict[str, set[str]] = {}
        for label, text in documents.items():
            words = fold_words(text)
            self._joined[label] = " " + " ".join(words) + " "
            for word in set(words):
                self._postings.setdefault(word, set()).add(label)

    def where(self, form: Sequence[str]) -> str | None:
        """Return the first document, by label, whose words hold a form in order.

        Args:
            form: Folded words.

        Returns:
            The label, or ``None`` when no document holds the form.
        """
        postings = sorted((self._postings.get(word, set()) for word in form), key=len)
        if not postings or not postings[0]:
            return None
        candidates = set.intersection(*postings)
        phrase = " " + " ".join(form) + " "
        for label in sorted(candidates):
            if phrase in self._joined[label]:
                return label
        return None


def seen_names(names: Iterable[str], index: TextIndex) -> dict[str, str]:
    """Return the names that a text shows, with the first text that shows each.

    A name is seen when one of its forms (:func:`name_forms`) occurs in a text as whole
    consecutive words: as written, once normalized, or as a site's identifier, whose hyphens
    fold to spaces.

    Args:
        names: Facility names as written.
        index: The texts read.

    Returns:
        Name to the label of the first text, sorted by label, that shows it.
    """
    found: dict[str, str] = {}
    for name in names:
        labels = sorted(label for form in name_forms(name) if (label := index.where(form)))
        if labels:
            found[name] = labels[0]
    return found


def seen_table(seen: Mapping[str, str], withheld: Callable[[str], bool]) -> pd.DataFrame:
    """Return the seen list as it is committed: a name that may not be shown, as its digest.

    Args:
        seen: Output of :func:`seen_names`.
        withheld: Whether a name may not be shown as written (ADR-015).

    Returns:
        The columns of :data:`SEEN_COLUMNS`, sorted by name.
    """
    rows = [
        (DIGEST_PREFIX + name_digest(name) if withheld(name) else name, label)
        for name, label in seen.items()
    ]
    return pd.DataFrame(sorted(rows), columns=list(SEEN_COLUMNS))


def is_withheld(name: str, persons: Iterable[str] = ()) -> bool:
    """Return whether a name may not be shown as written: a title, or a person's name.

    Args:
        name: A facility name as written.
        persons: Digests of the names that are only a person's name.

    Returns:
        Whether the name carries a person's title, or its digest is a person's.
    """
    titled = has_person_title(name) or has_person_title(normalize_name(name))
    return titled or name_digest(name) in set(persons)


def pool_reasons(
    frame: pd.DataFrame,
    development: Iterable[str],
    is_placeholder: Callable[[str], bool],
    shared: Iterable[str],
    persons: Iterable[str],
    seen: pd.DataFrame,
) -> pd.Series:
    """Return why each frame name is not in the pool, or an empty string when it is.

    Args:
        frame: Output of :func:`frame_names`.
        development: The 476 development names, as written.
        is_placeholder: Whether a name is a placeholder by version 3's list (ADR-016).
        shared: The names two sites share, as version 2 and version 3 normalize them.
        persons: Digests of the names that are only a person's name.
        seen: The committed seen list (:func:`seen_table`).

    Returns:
        One of :data:`REASONS`, the first that applies, or ``""``; indexed as ``frame``.
    """
    developed, split, digests = set(development), set(shared), set(persons)
    shown = set(seen["name"])

    def reason(name: str) -> str:
        if name in developed:
            return DEVELOPMENT
        if is_placeholder(name):
            return PLACEHOLDER
        if normalize_name(name) in split or normalize_name_v3(name) in split:
            return SHARED
        digest = name_digest(name)
        if digest in digests:
            return PERSON
        if name in shown or DIGEST_PREFIX + digest in shown:
            return SEEN
        return ""

    return frame["name"].map(reason)


def draw(pool: pd.DataFrame, mid_size: int, tail_size: int, seed: int) -> pd.DataFrame:
    """Draw the new test sample once: every head name, and seeded middle and tail samples.

    The middle is drawn first, then the tail, both from one ``random.Random(seed)``, without
    replacement, over the names sorted as written. The rows are then shuffled with a second
    ``random.Random(seed)``, so that the first names are a random part of every stratum.

    Args:
        pool: The pool: :func:`frame_names` rows whose reason is empty.
        mid_size: Names drawn from the middle stratum.
        tail_size: Names drawn from the tail.
        seed: The seed of the draw and of the shuffle.

    Returns:
        The template (:data:`TEMPLATE_COLUMNS`), shuffled, with ``site_id`` and ``note``
        empty.

    Raises:
        ValueError: if a name repeats, or a stratum has fewer names than are to be drawn.
    """
    if pool["name"].duplicated().any():
        raise ValueError("the pool lists a name twice")
    by_stratum = {s: sorted(pool.loc[pool["stratum"] == s, "name"]) for s in STRATA}
    for name, size in (("mid", mid_size), ("tail", tail_size)):
        if size > len(by_stratum[name]):
            raise ValueError(f"cannot draw {size} {name} names from {len(by_stratum[name])}")
    rng = random.Random(seed)
    drawn = [
        *by_stratum["head"],
        *rng.sample(by_stratum["mid"], mid_size),
        *rng.sample(by_stratum["tail"], tail_size),
    ]
    random.Random(seed).shuffle(drawn)
    rows = pool.set_index("name").loc[drawn].reset_index()
    rows["occurrences"] = rows["occurrences"].astype(int)
    return rows.assign(site_id="", note="")[list(TEMPLATE_COLUMNS)]


def draw_record(
    frame: pd.DataFrame,
    reasons: pd.Series,
    template: pd.DataFrame,
    digests: Mapping[str, str],
    snapshot: str,
) -> dict[str, Any]:
    """Return the record of the draw: counts by stratum and the digests of its inputs.

    Args:
        frame: Output of :func:`frame_names`.
        reasons: Output of :func:`pool_reasons`.
        template: Output of :func:`draw`.
        digests: Each input's path with its SHA-256 (ADR-006, amended 2026-12-16).
        snapshot: The extract's snapshot.

    Returns:
        The record, holding counts and digests, never a name.
    """

    def count(selected: pd.Series) -> dict[str, int]:
        found = frame.loc[selected, "stratum"].value_counts()
        return {s: int(found.get(s, 0)) for s in STRATA}

    drawn = template["stratum"].value_counts()
    return {
        "snapshot": snapshot,
        "seed": SEED,
        "frame_names": count(frame["name"].notna()),
        "left_out": {reason: count(reasons == reason) for reason in REASONS},
        "pool": count(reasons == ""),
        "drawn": {s: int(drawn.get(s, 0)) for s in STRATA},
        "inputs": dict(sorted(digests.items())),
    }


def read_names(path: Path, column: str = "name") -> list[str]:
    """Read one column of names from a CSV file, every cell as written.

    Args:
        path: A CSV file.
        column: The column of names.

    Returns:
        The names, in file order.
    """
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    return list(table[column])


def read_digests(path: Path) -> frozenset[str]:
    """Read the digests of the facility names that are only a person's name (ADR-015).

    Args:
        path: ``data/curation/person_names_v3.csv``.

    Returns:
        The digests.

    Raises:
        ValueError: if a column is missing or a digest is not 64 hexadecimal characters.
    """
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    for column in ("sha256", "read_by", "read_on"):
        if column not in table.columns:
            raise ValueError(f"{path}: missing column {column!r}")
    bad = [d for d in table["sha256"] if not re.fullmatch(r"[0-9a-f]{64}", d)]
    if bad:
        raise ValueError(f"{path}: {len(bad)} digests are not SHA-256")
    return frozenset(table["sha256"])


def read_texts(root: Path, tracked: Iterable[str], folders: Iterable[Path]) -> dict[str, str]:
    """Read the texts in which a name counts as seen: tracked text files and local folders.

    Args:
        root: The repository's root.
        tracked: Paths of the tracked files, relative to ``root``.
        folders: Local folders read whole, such as the reviews and HUMAN-01's notes.

    Returns:
        Each text's label, its path relative to ``root``, with its content. A file that is
        not UTF-8 text is left out.
    """
    texts: dict[str, str] = {}
    paths = [root / relative for relative in tracked if relative]
    for folder in folders:
        paths.extend(sorted(p for p in folder.rglob("*") if p.is_file()))
    for path in paths:
        if not path.is_file():
            continue
        try:
            texts[str(path.relative_to(root))] = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, ValueError):
            continue
    return texts


WITHDRAWN: Final[str] = "WITHDRAWN"


def build_frame(root: Path, records: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """Return the frame's names: the product's trials of version 3, without withdrawn ones.

    Args:
        root: The repository's root.
        records: Version 3's extract, already checked against its manifest.

    Returns:
        Output of :func:`frame_names` on the facility rows in Spain of the frame's trials.
    """
    from siteforge.datasets.cohort_v3 import load_product_trials, nct
    from siteforge.datasets.province import facility_rows

    product = set(load_product_trials(root, records))
    withdrawn = {
        nct(r)
        for r in records
        if (r["protocolSection"].get("statusModule") or {}).get("overallStatus") == WITHDRAWN
    }
    kept = [r for r in records if nct(r) in product - withdrawn]
    return frame_names(facility_rows(kept, "Spain"))


_RANK: Final[dict[str, int]] = {"tail": 0, "mid": 1, "head": 2}


def simulated_pairs(
    development: pd.DataFrame, stand_ins: Sequence[int], predicted: Sequence[str | None]
) -> pd.DataFrame:
    """Return the pairs of the new design when some development names stand in for test ones.

    Each stand-in pairs with every other labelled development name; two other names never
    form a pair (ADR-006, amended 2026-12-15). A pair's stratum is its rarer name's.

    Args:
        development: Labelled development names, with ``site_id`` and ``stratum``.
        stand_ins: Row positions of the names standing in for test names.
        predicted: Each name's predicted site, or ``None`` when it was not resolved.

    Returns:
        Columns ``site_a``, ``site_b``, ``same_site``, ``end_to_end`` and ``pair_stratum``.
    """
    sites = development["site_id"].to_numpy()
    ranks = development["stratum"].map(_RANK).to_numpy()
    chosen = sorted(set(stand_ins))
    first, second = [], []
    for position, i in enumerate(chosen):
        others = [j for j in range(len(development)) if j != i and j not in chosen[:position]]
        first.extend([i] * len(others))
        second.extend(others)
    a, b = pd.Series(first, dtype=int), pd.Series(second, dtype=int)
    predicted_a = a.map(lambda i: predicted[i])
    predicted_b = b.map(lambda i: predicted[i])
    rarer = [min(ranks[i], ranks[j]) for i, j in zip(first, second, strict=True)]
    names = {rank: name for name, rank in _RANK.items()}
    return pd.DataFrame(
        {
            "site_a": sites[first],
            "site_b": sites[second],
            "same_site": sites[first] == sites[second],
            "end_to_end": predicted_a.notna().to_numpy() & (predicted_a == predicted_b).to_numpy(),
            "pair_stratum": [names[r] for r in rarer],
        }
    )


def simulate_widths(
    development: pd.DataFrame,
    predicted: Sequence[str | None],
    sizes: Sequence[int],
    replicates: int,
    resamples: int,
    seed: int,
) -> pd.DataFrame:
    """Return the widths of the end-to-end F1 interval the new design gives, by stratum.

    For each size and replicate, that many middle and that many tail development names stand
    in for test names, drawn without replacement; their pairs (:func:`simulated_pairs`) are
    resampled by site, as the evaluation does, and the 95 % interval's width is kept.

    Args:
        development: Labelled development names, with ``site_id`` and ``stratum``.
        predicted: Each name's predicted site, or ``None``.
        sizes: Stand-in names per stratum.
        replicates: Draws of stand-ins per size.
        resamples: Site resamples per draw.
        seed: The seed of the stand-in draws and of the resampling.

    Returns:
        Columns ``size``, ``replicate``, ``stratum``, ``width``, ``n_pairs`` and
        ``n_positive``.
    """
    from siteforge.entity_resolution.evaluate import site_bootstrap

    rng = random.Random(seed)
    development = development.reset_index(drop=True)
    by_stratum = {
        s: [int(i) for i in development.index[development["stratum"] == s]] for s in ("mid", "tail")
    }
    rows = []
    for size in sizes:
        for replicate in range(replicates):
            chosen = [*rng.sample(by_stratum["mid"], size), *rng.sample(by_stratum["tail"], size)]
            pairs = simulated_pairs(development, chosen, predicted)
            bounds = site_bootstrap(pairs, ["end_to_end"], resamples, seed + replicate)
            for stratum in ("mid", "tail"):
                found = bounds[
                    (bounds["stratum"] == stratum) & (bounds["quantity"] == "end_to_end_f1")
                ]
                part = pairs[pairs["pair_stratum"] == stratum]
                rows.append(
                    {
                        "size": size,
                        "replicate": replicate,
                        "stratum": stratum,
                        "width": float(found["high"].iloc[0] - found["low"].iloc[0]),
                        "n_pairs": len(part),
                        "n_positive": int(part["same_site"].sum()),
                    }
                )
    return pd.DataFrame(rows)


def expected_widths(widths: pd.DataFrame, targets: Mapping[str, int]) -> dict[str, dict[str, Any]]:
    """Summarise the simulated widths, and carry them to the sizes the test will label.

    The median width at each simulated size is fitted, on a log-log scale, by a line; the
    line gives the width at the target size, an estimate beyond the sizes simulated.

    Args:
        widths: Output of :func:`simulate_widths`.
        targets: Each stratum's expected number of labelled test names.

    Returns:
        For each stratum: the median width by size, the fitted exponent, and the width the
        line gives at the target size.
    """
    import numpy as np

    summary: dict[str, dict[str, Any]] = {}
    for stratum, target in targets.items():
        medians = widths[widths["stratum"] == stratum].groupby("size")["width"].median()
        slope, intercept = np.polyfit(
            np.log(medians.index.to_numpy(dtype=float)), np.log(medians.to_numpy()), 1
        )
        summary[stratum] = {
            "median_width_by_size": {
                str(size): round(float(width), 3)
                for size, width in zip(medians.index.astype(int), medians.to_numpy(), strict=True)
            },
            "exponent": round(float(slope), 3),
            "target_labelled": int(target),
            "width_at_target": round(float(np.exp(intercept + slope * np.log(target))), 3),
        }
    return summary


RESERVED: Final[tuple[str, ...]] = ("MASKED", "AMBIGUOUS")
_SLUG: Final[re.Pattern[str]] = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


def annotation_problems(annotated: pd.DataFrame, template: pd.DataFrame) -> list[str]:
    """Return what is wrong with the author's copy of the template, line by line (HUMAN-03).

    Args:
        annotated: ``test_v3_annotated.csv``, every cell as text.
        template: ``test_v3_template.csv``, every cell as text.

    Returns:
        One message per problem; empty when the copy is sound. An empty ``site_id`` is a name
        not annotated yet, not a problem.
    """
    if list(annotated.columns) != list(TEMPLATE_COLUMNS):
        return [f"the columns must be {list(TEMPLATE_COLUMNS)}"]
    aligned = align_to_template(annotated, template)
    if aligned is None:
        return ["rows were added, deleted or renamed: start again from a copy"]
    annotated = aligned
    problems = []
    fixed = [c for c in TEMPLATE_COLUMNS if c not in ("name", "site_id", "note")]
    left = annotated[fixed].apply(lambda column: column.str.strip())
    right = template[fixed].reset_index(drop=True).apply(lambda column: column.str.strip())
    changed = (left != right).any(axis=1)
    problems += [
        f"line {i + 2}: a column other than site_id or note was edited"
        for i in changed[changed].index
    ]
    for i, site in enumerate(annotated["site_id"]):
        if site and site not in RESERVED and not _SLUG.fullmatch(site):
            problems.append(f"line {i + 2}: {site!r} is neither a slug nor MASKED or AMBIGUOUS")
    return problems


def label_kind(label: str, development: Collection[str]) -> str:
    """Return a label's kind: a reserved value, a development site, or a new site.

    Args:
        label: A ``site_id`` or a reserved value.
        development: The development's site identifiers.

    Returns:
        ``MASKED``, ``AMBIGUOUS``, ``development`` or ``new``.
    """
    if label in RESERVED:
        return label
    return DEVELOPMENT if label in development else "new"


def _groups(labels: Sequence[str]) -> list[frozenset[int]]:
    """Return, for each name, the positions of the names that share its site."""
    members: dict[str, set[int]] = {}
    for position, label in enumerate(labels):
        if label not in RESERVED:
            members.setdefault(label, set()).add(position)
    return [
        frozenset(members[label]) if label not in RESERVED else frozenset({position})
        for position, label in enumerate(labels)
    ]


def disagreements(first: Sequence[str], second: Sequence[str]) -> list[int]:
    """Return the positions where two annotations disagree about a name.

    They agree on a name when both give it the same reserved value, or both give it a site
    and put the same names in that site, whatever they call it.

    Args:
        first: One annotator's labels, in template order.
        second: The other's, in the same order.

    Returns:
        The positions of the names they disagree about.
    """
    groups_a, groups_b = _groups(first), _groups(second)
    found = []
    for position, (a, b) in enumerate(zip(first, second, strict=True)):
        reserved = a in RESERVED or b in RESERVED
        if (reserved and a != b) or (not reserved and groups_a[position] != groups_b[position]):
            found.append(position)
    return found


def label_agreement(
    first: Sequence[str], second: Sequence[str], development: Collection[str]
) -> dict[str, Any]:
    """Return how far two annotations agree: on labels, on their kinds, and on sites.

    Args:
        first: One annotator's labels, in template order.
        second: The other's, in the same order.
        development: The development's site identifiers.

    Returns:
        ``names``; ``exact`` (same label); ``kind_kappa`` (Cohen's kappa over the kinds of
        :func:`label_kind`); ``same_site_pairs`` (pairs of names both annotators put in one
        site, against pairs either does) with ``pair_agreement``, their ratio; and
        ``name_agreement``, the share of names :func:`disagreements` leaves out.
    """
    import itertools

    n = len(first)
    kinds_a = [label_kind(a, development) for a in first]
    kinds_b = [label_kind(b, development) for b in second]
    observed = sum(a == b for a, b in zip(kinds_a, kinds_b, strict=True)) / n
    counts_a, counts_b = Counter(kinds_a), Counter(kinds_b)
    expected = sum(counts_a[k] * counts_b[k] for k in set(counts_a) | set(counts_b)) / n**2
    kappa = (observed - expected) / (1 - expected) if expected < 1 else 1.0

    def pairs(labels: Sequence[str]) -> set[tuple[int, int]]:
        return {
            (i, j)
            for i, j in itertools.combinations(range(n), 2)
            if labels[i] == labels[j] and labels[i] not in RESERVED
        }

    pairs_a, pairs_b = pairs(first), pairs(second)
    union = pairs_a | pairs_b
    return {
        "names": n,
        "exact": round(sum(a == b for a, b in zip(first, second, strict=True)) / n, 4),
        "kind_kappa": round(kappa, 4),
        "same_site_pairs": {"both": len(pairs_a & pairs_b), "either": len(union)},
        "pair_agreement": round(len(pairs_a & pairs_b) / len(union), 4) if union else 1.0,
        "name_agreement": round(1 - len(disagreements(first, second)) / n, 4),
    }


def read_annotation(path: Path) -> pd.DataFrame:
    """Read a copy of the template as a spreadsheet application saves it, every cell as text.

    A spreadsheet set to Spanish saves with semicolons; both separators are read.

    Args:
        path: ``test_v3_annotated.csv``, or the template or the proposal.

    Returns:
        The table.

    Raises:
        ValueError: if the file is not UTF-8, with the way to save it.
    """
    try:
        header = path.read_text(encoding="utf-8-sig").split("\n", 1)[0]
    except UnicodeDecodeError as error:
        raise ValueError(
            f"{path} is not UTF-8: save it again as 'CSV UTF-8' (Excel) or with the encoding "
            "'Unicode (UTF-8)' (Numbers)"
        ) from error
    separator = ";" if header.count(";") > header.count(",") else ","
    return pd.read_csv(path, sep=separator, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def align_to_template(annotated: pd.DataFrame, template: pd.DataFrame) -> pd.DataFrame | None:
    """Return the copy with its rows in the template's order, or ``None`` if rows differ.

    Sorting the rows in a spreadsheet is harmless; adding, deleting or renaming one is not.
    Names are compared without surrounding spaces, which some spreadsheets drop.

    Args:
        annotated: The author's copy.
        template: The template.

    Returns:
        The copy, one row per template row and in its order, or ``None``.
    """
    if "name" not in annotated.columns or len(annotated) != len(template):
        return None
    keys = annotated["name"].str.strip()
    wanted = template["name"].str.strip()
    if keys.duplicated().any() or set(keys) != set(wanted):
        return None
    position = {key: i for i, key in enumerate(keys)}
    return annotated.iloc[[position[key] for key in wanted]].reset_index(drop=True)
