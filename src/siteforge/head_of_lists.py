"""The head of the lists, without labels: what a feasibility lead sees first (phase 325).

ADR-021, point 6, as amended on 2026-12-16. For the five indications that most trials carry
as their own under the first-screen rule, the top 15 rows of version 2 and of version 3 are
read for:

- the rows whose located occurrences come from more than one province, with 5 % or more
  outside the main one, and the municipalities they come from, as an illustration;
- the ≈ links between top rows within one province, with both canonical names and their
  number of strict links;
- the case of Vall d'Hebron: the rows that hold that development site's names, and whether,
  and in which position, ≈ links them.

It decides nothing, and no figure in it is a metric of version 3 (ADR-021, point 7). No label
is read except which development names belong to Vall d'Hebron. A canonical name that is a
name of the new test sample is not shown, and one with a person's title or that is a
person's name is withheld (ADR-006, ADR-015). The record holds no site identifier: an
identifier is the slug of a member's name.
"""

import itertools
import math
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import pandas as pd

from siteforge.entity_resolution.campus_v3 import NameRow
from siteforge.entity_resolution.cluster_v3 import main_province, unit_key
from siteforge.ingestion.quality import PERSON_NAME_PLACEHOLDER, has_person_title
from siteforge.ingestion.report import markdown_table

TOP: Final[int] = 15
INDICATIONS: Final[int] = 5
OUTSIDE: Final[float] = 0.05
VALL_D_HEBRON: Final[str] = "vall-d-hebron"
DRAWN: Final[str] = "[a name of the new test sample, not shown]"
NOTE: Final[str] = (
    "An illustration: no figure in this record is a metric of version 3, and it decides "
    "nothing (ADR-021, points 6 and 7)."
)
# How each version's ≈ lists a site's links. Version 2's lists every site a strict link
# joins, the strongest link first, as the product shows it; version 3's lists only sites of
# the same main province, the most strict links first (ADR-021, point 2).
BY_SCORE: Final[str] = "max_score"
BY_LINKS: Final[str] = "n_links"
ROW_COLUMNS: Final[tuple[str, ...]] = ("nct_id", "site", "province", "municipality")
LINK_COLUMNS: Final[tuple[str, ...]] = ("site_a", "site_b", "n_links", "max_score")


@dataclass(frozen=True)
class VersionView:
    """One version's sites over the facility rows it clusters, with what the reading needs.

    Attributes:
        label: ``v2`` or ``v3``.
        system: The version's system, in words.
        rows: The columns of :data:`ROW_COLUMNS`, one row per facility row; ``site`` is
            ``None`` when the version gives the row no site.
        names: Each site's canonical name.
        links: The pairs of sites the version's ≈ lists (:data:`LINK_COLUMNS`).
        order: How its ≈ orders them: :data:`BY_SCORE` or :data:`BY_LINKS`.
    """

    label: str
    system: str
    rows: pd.DataFrame
    names: dict[str, str]
    links: pd.DataFrame
    order: str


def row_keys(
    names: Sequence[str],
    rows: Sequence[NameRow],
    normalize: Callable[[str], str],
    units: Mapping[str, frozenset[str]],
) -> list[str | None]:
    """Return each facility row's record key, as ``cluster_v3.name_units`` keys it.

    Args:
        names: Each row's raw name.
        rows: Each row's place.
        normalize: The system's normalization.
        units: Each name two sites share with the provinces whose rows form a unit.

    Returns:
        Each row's key; ``None`` for a row whose name normalizes to nothing, or a row of a
        shared name that goes into no unit.
    """
    keys: list[str | None] = []
    for raw, row in zip(names, rows, strict=True):
        name = normalize(raw)
        if not name:
            keys.append(None)
        elif name not in units:
            keys.append(name)
        elif row.placed.province in units[name]:
            keys.append(unit_key(name, str(row.placed.province)))
        else:
            keys.append(None)
    return keys


def version_rows(
    nct_ids: Sequence[str], sites: Sequence[str | None], rows: Sequence[NameRow]
) -> pd.DataFrame:
    """Return a version's rows as the reading needs them.

    Args:
        nct_ids: Each facility row's trial.
        sites: Each row's site, ``None`` when the version gives it none.
        rows: Each row's place.

    Returns:
        The columns of :data:`ROW_COLUMNS`.
    """
    provinces = [row.placed.province for row in rows]
    return pd.DataFrame(
        {
            "nct_id": list(nct_ids),
            "site": list(sites),
            "province": provinces,
            "municipality": [
                municipality_of(row.municipalities, province)
                for row, province in zip(rows, provinces, strict=True)
            ],
        },
        columns=list(ROW_COLUMNS),
        dtype=object,
    )


def municipality_of(codes: Collection[str], province: str | None) -> str | None:
    """Return the municipality a row's city names, when it names one in the row's province.

    Args:
        codes: The INE codes of the municipalities the row's city names.
        province: The row's province, if known.

    Returns:
        The five-digit code, or ``None`` when the city names none, or several.
    """
    kept = sorted(code for code in codes if province is None or code[:2] == province)
    return kept[0] if len(kept) == 1 else None


def canonical_names(
    sites: Sequence[str | None], raw_names: Sequence[str], normalize: Callable[[str], str]
) -> dict[str, str]:
    """Return each site's canonical name, by version 2's rule.

    As :func:`siteforge.entity_resolution.cluster.build_site_table` names a site: the
    normalized name most of the site's raw names reduce to, ties alphabetical.

    Args:
        sites: Each facility row's site, ``None`` when it has none.
        raw_names: Each row's name as written.
        normalize: The version's normalization.

    Returns:
        Each site to its canonical name.
    """
    raws: dict[str, set[str]] = {}
    for site, raw in zip(sites, raw_names, strict=True):
        if site is not None:
            raws.setdefault(site, set()).add(raw)
    names = {}
    for site, written in raws.items():
        counts = Counter(normalize(raw) for raw in written)
        names[site] = min(counts, key=lambda name: (-counts[name], name))
    return names


def shown_name(site: str, canonical: str, withheld: Collection[str], drawn: Collection[str]) -> str:
    """Return a site's canonical name as the record may show it.

    Args:
        site: The site's identifier; a titled identifier withholds the row, as the product
            withholds it.
        canonical: Its canonical name.
        withheld: Normalized forms of the names that are only a person's name.
        drawn: Normalized forms of the new test sample's names.

    Returns:
        The canonical name; :data:`DRAWN` for a name of the new test sample; or the
        placeholder of a withheld name.
    """
    if canonical in drawn:
        return DRAWN
    titled = has_person_title(canonical) or has_person_title(site.replace("-", " "))
    return PERSON_NAME_PLACEHOLDER if titled or canonical in withheld else canonical


def indication_trials(
    terms: Mapping[str, Collection[str]], mesh_id: str, withdrawn: Collection[str]
) -> frozenset[str]:
    """Return the trials of an indication, as the product counts them.

    Args:
        terms: Each product trial's terms (:func:`siteforge.datasets.cohort_v3.load_trial_terms`).
        mesh_id: The indication's MeSH identifier.
        withdrawn: The withdrawn trials, which the product's experience leaves out.

    Returns:
        The trials that carry the term and are not withdrawn.
    """
    gone = set(withdrawn)
    return frozenset(
        trial for trial, carried in terms.items() if mesh_id in carried and trial not in gone
    )


def top_rows(rows: pd.DataFrame, trials: Collection[str], top: int = TOP) -> list[tuple[str, int]]:
    """Return the sites with most trials in an indication, in the product's order.

    As :func:`siteforge.datasets.experience.experience_profile` orders them: by trials,
    descending, then by site identifier.

    Args:
        rows: A version's rows (:data:`ROW_COLUMNS`).
        trials: The indication's trials.
        top: How many sites.

    Returns:
        The first sites, each with its number of trials.
    """
    inside = rows.loc[rows["nct_id"].isin(set(trials)) & rows["site"].notna()]
    counts = inside.groupby("site")["nct_id"].nunique()
    ordered = sorted(counts.items(), key=lambda item: (-int(item[1]), str(item[0])))
    return [(str(site), int(n)) for site, n in ordered[:top]]


def spread(rows: pd.DataFrame, site: str) -> dict[str, Any]:
    """Return where a site's located rows come from, every row of the site counted.

    Args:
        rows: A version's rows (:data:`ROW_COLUMNS`).
        site: The site.

    Returns:
        ``located`` rows; ``provinces`` and ``municipalities``, each code with its rows, the
        most first; ``main_province`` (``None`` when two tie); ``outside``, the located rows
        outside the province that holds most; their ``outside_share``; and ``several``,
        whether 5 % or more are outside it.
    """
    mine = rows.loc[rows["site"] == site]
    provinces = Counter(str(value) for value in mine["province"] if isinstance(value, str))
    located = sum(provinces.values())
    outside = located - max(provinces.values(), default=0)
    share = outside / located if located else math.nan
    municipalities = Counter(str(value) for value in mine["municipality"] if isinstance(value, str))
    return {
        "located": located,
        "provinces": dict(sorted(provinces.items(), key=lambda item: (-item[1], item[0]))),
        "main_province": main_province(provinces),
        "outside": outside,
        "outside_share": share,
        "several": bool(located and share >= OUTSIDE),
        "municipalities": dict(
            sorted(municipalities.items(), key=lambda item: (-item[1], item[0]))
        ),
    }


def main_provinces(rows: pd.DataFrame) -> dict[str, str | None]:
    """Return each site's main province: the one that holds most of its located rows.

    Args:
        rows: A version's rows (:data:`ROW_COLUMNS`).

    Returns:
        Each site to its main province, ``None`` when two tie or none is known.
    """
    counted: dict[str, Counter[str]] = {}
    for site, province in zip(rows["site"], rows["province"], strict=True):
        if isinstance(site, str):
            by = counted.setdefault(site, Counter())
            if isinstance(province, str):
                by[province] += 1
    return {site: main_province(by) for site, by in counted.items()}


def variant_list(links: pd.DataFrame, site: str, order: str) -> list[tuple[str, int, float]]:
    """Return the sites a version's ≈ lists for a site, in that version's order.

    Args:
        links: The pairs of sites the version's ≈ lists (:data:`LINK_COLUMNS`).
        site: The site.
        order: :data:`BY_SCORE`, the strongest link first, as the product shows version 2's;
            or :data:`BY_LINKS`, the most strict links first, as version 3's (ADR-021).

    Returns:
        Each other site with its strict links and its strongest score, in order.

    Raises:
        ValueError: if the order is unknown.
    """
    if order not in (BY_SCORE, BY_LINKS):
        raise ValueError(f"unknown order {order!r}")
    joined = links.loc[(links["site_a"] == site) | (links["site_b"] == site)]
    entries = [
        (str(b if a == site else a), int(n), float(score))
        for a, b, n, score in zip(
            joined["site_a"], joined["site_b"], joined["n_links"], joined["max_score"], strict=True
        )
    ]
    if order == BY_LINKS:
        return sorted(entries, key=lambda entry: (-entry[1], -entry[2], entry[0]))
    return sorted(entries, key=lambda entry: (-entry[2], entry[0]))


def top_links(
    links: pd.DataFrame, top: Collection[str], provinces: Mapping[str, str | None]
) -> list[dict[str, Any]]:
    """Return the ≈ links between top rows of one province, the most strict links first.

    Args:
        links: The pairs of sites the version's ≈ lists (:data:`LINK_COLUMNS`).
        top: The indication's top sites.
        provinces: Each site's main province.

    Returns:
        ``site_a``, ``site_b``, ``province``, ``n_links`` and ``max_score`` for each link
        whose two sites are top rows with one known main province.
    """
    chosen = set(top)
    found = []
    for a, b, n, score in zip(
        links["site_a"], links["site_b"], links["n_links"], links["max_score"], strict=True
    ):
        first, second = provinces.get(str(a)), provinces.get(str(b))
        if str(a) in chosen and str(b) in chosen and first is not None and first == second:
            found.append(
                {
                    "site_a": str(a),
                    "site_b": str(b),
                    "province": first,
                    "n_links": int(n),
                    "max_score": float(score),
                }
            )
    return sorted(found, key=lambda link: (-link["n_links"], -link["max_score"], link["site_a"]))


def _position(entries: Sequence[tuple[str, int, float]], site: str) -> int | None:
    for index, entry in enumerate(entries, start=1):
        if entry[0] == site:
            return index
    return None


def vall_d_hebron_case(
    holders: Mapping[str, int],
    tops: Mapping[str, Sequence[str]],
    links: pd.DataFrame,
    order: str,
) -> dict[str, Any]:
    """Return the case of Vall d'Hebron in one version (ADR-021, point 6).

    Args:
        holders: Each site that holds names of the development site, with how many.
        tops: Each indication's name to its top sites, in order.
        links: The pairs of sites the version's ≈ lists.
        order: The version's ≈ order.

    Returns:
        ``rows``: each holding site with its ``names`` and its ``positions``, the indication
        to its position among the top rows (``None`` when not among them); and ``links``:
        each pair of holding sites with ``linked``, ``n_links``, and each one's position in
        the other's ≈ list (``None`` when not listed).
    """
    rows = [
        {
            "site": site,
            "names": int(count),
            "positions": {
                indication: (list(order_of).index(site) + 1 if site in order_of else None)
                for indication, order_of in tops.items()
            },
        }
        for site, count in sorted(holders.items(), key=lambda item: (-item[1], item[0]))
    ]
    pairs = []
    for a, b in itertools.combinations(sorted(holders), 2):
        listed_a, listed_b = variant_list(links, a, order), variant_list(links, b, order)
        strict = next((entry[1] for entry in listed_a if entry[0] == b), 0)
        pairs.append(
            {
                "site_a": a,
                "site_b": b,
                "linked": _position(listed_a, b) is not None,
                "n_links": strict,
                "position_in_a": _position(listed_a, b),
                "position_in_b": _position(listed_b, a),
            }
        )
    return {"rows": rows, "links": pairs}


@dataclass(frozen=True)
class Shown:
    """How the record names places and sites.

    Attributes:
        withheld: Normalized forms of the names that are only a person's name.
        drawn: Normalized forms of the new test sample's names.
        provinces: Province code to its INE name.
        municipalities: Municipality code to its INE name.
    """

    withheld: frozenset[str]
    drawn: frozenset[str]
    provinces: dict[str, str]
    municipalities: dict[str, str]


def _named(view: VersionView, site: str, shown: Shown) -> str:
    return shown_name(site, view.names[site], shown.withheld, shown.drawn)


def _places(codes: Mapping[str, int], names: Mapping[str, str]) -> dict[str, int]:
    return {names.get(code, code): int(count) for code, count in codes.items()}


def version_reading(
    view: VersionView,
    indications: Sequence[Mapping[str, Any]],
    trials: Mapping[str, frozenset[str]],
    holders: Mapping[str, int],
    shown: Shown,
    top: int = TOP,
) -> dict[str, Any]:
    """Read one version's head of the lists, as the record holds it, without identifiers.

    Args:
        view: The version.
        indications: The five indications, each with ``mesh_id`` and ``name``.
        trials: Each indication's MeSH identifier to its trials.
        holders: The sites holding names of Vall d'Hebron, with how many.
        shown: How names and places are shown.
        top: How many rows per indication.

    Returns:
        ``system``; ``indications``, each with its ``rows`` and the ≈ ``links`` between them
        within one province; ``vall_d_hebron``; and ``counts`` of the rows read, those from
        several provinces, and the names not shown.
    """
    provinces = main_provinces(view.rows)
    tops: dict[str, list[str]] = {}
    read: list[dict[str, Any]] = []
    drawn = withheld = several = 0
    for indication in indications:
        ranked = top_rows(view.rows, trials[str(indication["mesh_id"])], top)
        tops[str(indication["name"])] = [site for site, _ in ranked]
        rows = []
        for position, (site, n_trials) in enumerate(ranked, start=1):
            name = _named(view, site, shown)
            drawn += name == DRAWN
            withheld += name == PERSON_NAME_PLACEHOLDER
            where = spread(view.rows, site)
            several += where["several"]
            main = where["main_province"]
            rows.append(
                {
                    "position": position,
                    "site": name,
                    "trials": n_trials,
                    "located": where["located"],
                    "main_province": None if main is None else shown.provinces.get(main, main),
                    "outside": where["outside"],
                    "outside_share": where["outside_share"],
                    "several_provinces": where["several"],
                    "provinces": _places(where["provinces"], shown.provinces),
                    "municipalities": _places(where["municipalities"], shown.municipalities),
                }
            )
        links = [
            {
                "site_a": _named(view, link["site_a"], shown),
                "site_b": _named(view, link["site_b"], shown),
                "province": shown.provinces.get(link["province"], link["province"]),
                "n_links": link["n_links"],
                "max_score": link["max_score"],
            }
            for link in top_links(view.links, tops[str(indication["name"])], provinces)
        ]
        read.append(
            {
                "mesh_id": str(indication["mesh_id"]),
                "name": str(indication["name"]),
                "trials": len(trials[str(indication["mesh_id"])]),
                "rows": rows,
                "links": links,
            }
        )
    case = vall_d_hebron_case(holders, tops, view.links, view.order)
    for row in case["rows"]:
        row["site"] = _named(view, row["site"], shown)
    for pair in case["links"]:
        pair["site_a"] = _named(view, pair["site_a"], shown)
        pair["site_b"] = _named(view, pair["site_b"], shown)
    return {
        "system": view.system,
        "variants_order": view.order,
        "indications": read,
        "vall_d_hebron": case,
        "counts": {
            "rows": sum(len(item["rows"]) for item in read),
            "several_provinces": several,
            "drawn_names_not_shown": drawn,
            "withheld": withheld,
        },
    }


def head_record(
    indications: Sequence[Mapping[str, Any]],
    versions: Mapping[str, Mapping[str, Any]],
    counts: Mapping[str, Any],
    inputs: Mapping[str, str],
    snapshot_id: str,
) -> dict[str, Any]:
    """Return phase 325's record.

    Args:
        indications: The five indications, each with ``mesh_id``, ``name`` and
            ``own_trials``.
        versions: ``v2`` and ``v3`` to their output of :func:`version_reading`.
        counts: Sizes of the cohort.
        inputs: SHA-256 of every input read.
        snapshot_id: The data timestamp of version 3's extract.

    Returns:
        The record; its ``note`` says that it is an illustration. It holds no clock time.
    """
    return {
        "note": NOTE,
        "indications": [dict(indication) for indication in indications],
        "versions": {label: dict(value) for label, value in versions.items()},
        "counts": dict(counts),
        "inputs": dict(inputs),
        "snapshot_id": snapshot_id,
    }


def _share(value: Any) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "–"
    return f"{float(value):.1%}"


def _listed(counts: Mapping[str, int]) -> str:
    return ", ".join(f"{name} {count:,}" for name, count in counts.items()) or "–"


def _version_section(label: str, reading: Mapping[str, Any]) -> list[str]:
    lines = [f"## Version {label[1:]}", "", f"{reading['system']}.", ""]
    for indication in reading["indications"]:
        lines += [f"### {indication['name']} ({indication['trials']:,} trials)", ""]
        table = pd.DataFrame(
            [
                {
                    "#": row["position"],
                    "Site": row["site"],
                    "Trials": row["trials"],
                    "Located rows": row["located"],
                    "Main province": row["main_province"] or "–",
                    "Outside it": _share(row["outside_share"]),
                    "Several provinces": "yes" if row["several_provinces"] else "",
                    "Provinces": _listed(row["provinces"]),
                    "Municipalities": _listed(row["municipalities"]),
                }
                for row in indication["rows"]
            ]
        )
        lines += [markdown_table(table), ""]
        if indication["links"]:
            links = pd.DataFrame(
                [
                    {
                        "Site": link["site_a"],
                        "Site linked": link["site_b"],
                        "Province": link["province"],
                        "Strict links": link["n_links"],
                        "Strongest": f"{link['max_score']:.3f}",
                    }
                    for link in indication["links"]
                ]
            )
            lines += ["≈ links between these rows within one province:", "", markdown_table(links)]
        else:
            lines += ["No ≈ link between these rows within one province."]
        lines.append("")
    return lines


def _case_section(label: str, case: Mapping[str, Any]) -> list[str]:
    lines = [f"### Version {label[1:]}", ""]
    if not case["rows"]:
        return [*lines, "No row holds a name of that development site.", ""]
    rows = pd.DataFrame(
        [
            {
                "Site": row["site"],
                "Names held": row["names"],
                **{
                    indication: "–" if position is None else position
                    for indication, position in row["positions"].items()
                },
            }
            for row in case["rows"]
        ]
    )
    lines += [markdown_table(rows), ""]
    if case["links"]:
        links = pd.DataFrame(
            [
                {
                    "Site": pair["site_a"],
                    "Other site": pair["site_b"],
                    "≈ links them": "yes" if pair["linked"] else "no",
                    "Strict links": pair["n_links"],
                    "Position in the first's ≈": pair["position_in_a"] or "–",
                    "Position in the other's ≈": pair["position_in_b"] or "–",
                }
                for pair in case["links"]
            ]
        )
        lines += [markdown_table(links), ""]
    return lines


def render_head(record: Mapping[str, Any]) -> str:
    """Render phase 325's record as Markdown; its first line says that it is an illustration.

    Args:
        record: Output of :func:`head_record`.

    Returns:
        The report.
    """
    indications = ", ".join(
        f"{item['name']} ({item['own_trials']:,} trials as their own)"
        for item in record["indications"]
    )
    counts = record["counts"]
    lines = [
        record["note"],
        "",
        "# The head of the lists: version 2 and version 3, without labels",
        "",
        "Generated by `scripts/head_of_lists.py`. Do not edit by hand.",
        "",
        "## What this is",
        "",
        f"- The five indications that most trials carry as their own, under the first "
        f"screen's rule: {indications}. All phases.",
        f"- An indication's trials are those of the product, {counts['product_trials']:,} in "
        f"version 3's extract, that carry it as their own term or an ancestor, or that the "
        f"condition-text table assigns it; the {counts['withdrawn']:,} withdrawn trials are "
        "left out, as the product's experience leaves them out. Each version clusters its own "
        "facility rows; the rows are ordered by trials, as the product orders them.",
        "- A row comes from several provinces when 5 % or more of its located rows are outside "
        "the province that holds most of them. The municipalities are an illustration: the "
        "province cannot separate the hospitals of one province.",
        "- A canonical name that is a name of the new test sample is not shown, and a name with "
        "a personal title or that is a person's name is withheld. No site identifier is shown.",
        "",
    ]
    for label, reading in record["versions"].items():
        lines += _version_section(label, reading)
    lines += [
        "## The case of Vall d'Hebron",
        "",
        "The rows that hold the names of the development site `vall-d-hebron`, their positions "
        "among each indication's top rows, and whether ≈ links them, with each one's position "
        "in the other's ≈ list.",
        "",
    ]
    for label, reading in record["versions"].items():
        lines += _case_section(label, reading["vall_d_hebron"])
    lines += ["## Counts", ""]
    table = pd.DataFrame(
        [
            {
                "Version": label[1:],
                "Rows read": reading["counts"]["rows"],
                "From several provinces": reading["counts"]["several_provinces"],
                "Names of the new test sample, not shown": reading["counts"][
                    "drawn_names_not_shown"
                ],
                "Withheld": reading["counts"]["withheld"],
            }
            for label, reading in record["versions"].items()
        ]
    )
    lines += [markdown_table(table), ""]
    return "\n".join(lines)
