"""Read the head of the lists of version 2 and version 3, without labels, and record it once.

Usage:
    uv run python scripts/head_of_lists.py --record   # read and record, once, on the order
    uv run python scripts/head_of_lists.py            # read again and compare with it

The first reading is the recorded one: without the record, the script reads nothing.

ADR-021 (point 6) and phase 325. For the five indications that most trials carry as their
own under the first screen's rule, the top 15 rows of each version: their provinces and
municipalities, the ≈ links between them within one province, and the case of Vall d'Hebron.
It decides nothing, and no figure in it is a metric of version 3. No label is read except
which development names belong to Vall d'Hebron; a name of the new test sample is shown only
as a count.

- **Version 2** runs every part of its own on version 3's extract, as phase 330 evaluates it:
  registry version 2's classifier, normalization v2, key C2 and version 2's campus
  dictionary, over the same product trials as version 3.
- **Version 3** is the system phase 320 chose, with registry version 3's classifier, read
  from ``models/v3/registry.json`` and ``models/v3/pair_classifier.joblib``
  (``scripts/register_version_3.py``).

The record is ``reports/head_of_lists.{json,md}``. All logic lives in
``siteforge.head_of_lists`` and the modules it names.
"""

import argparse
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

from siteforge.datasets.cohort_v3 import load_trial_terms, nct
from siteforge.datasets.masked import is_masked
from siteforge.datasets.province import (
    municipality_codes,
    municipality_provinces,
    read_municipalities,
    read_place_names,
    read_provinces,
    read_shared_names,
)
from siteforge.entity_resolution.annotation import load_gold_standard
from siteforge.entity_resolution.campus_aliases import load_campus_dictionary
from siteforge.entity_resolution.campus_v3 import read_campus_rules
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.classifier_v3 import FeatureModel
from siteforge.entity_resolution.cluster import C2, resolve, score_candidates
from siteforge.entity_resolution.cluster_v3 import name_units
from siteforge.entity_resolution.clustering_selection import champion_scorer
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.entity_resolution.similarity_v3 import read_token_table
from siteforge.head_of_lists import (
    BY_LINKS,
    BY_SCORE,
    INDICATIONS,
    LINK_COLUMNS,
    VALL_D_HEBRON,
    Shown,
    VersionView,
    canonical_names,
    head_record,
    indication_trials,
    render_head,
    row_keys,
    version_reading,
    version_rows,
)
from siteforge.ingestion.bronze import read_jsonl
from siteforge.ingestion.manifest import file_sha256, verify_pinned
from siteforge.test_sample import WITHDRAWN, name_digest, read_names
from siteforge.version_3 import (
    NORMALIZATIONS,
    SYSTEMS,
    cohort_view,
    load_cohort,
    place_rows,
    resolve_system,
    shared_units,
    version_2_records,
)

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "reports" / "head_of_lists.json"
SELECTION = ROOT / "reports" / "version_3_selection.json"
SNAPSHOT = ROOT / "models" / "v3" / "registry.json"
MODEL_V3 = ROOT / "models" / "v3" / "pair_classifier.joblib"
MODEL_V2 = ROOT / "models" / "pair_classifier.joblib"
COHORT = ROOT / "reports" / "v3" / "cohort.json"
TEMPLATE = ROOT / "data" / "annotations" / "test_v3_template.csv"
CURATION = ROOT / "data" / "curation"
REFERENCE = ROOT / "data" / "reference"
# The inputs whose digests the record holds. The classifiers' joblib files are not pinned:
# git ignores them, and the snapshots' training fingerprints say which model they are.
PINNED = (
    "data/v3/bronze/studies.jsonl",
    "reports/v3/cohort.json",
    "reports/version_3_selection.json",
    "models/v3/registry.json",
    "models/registry.json",
    "data/reference/token_document_frequency_v3.csv",
    "data/curation/campus_rules_v3.csv",
    "data/curation/shared_names.csv",
    "data/curation/placeholder_patterns_v3.csv",
    "data/curation/placeholder_patterns_v3_draw.csv",
    "data/curation/person_names_v3.csv",
    "data/annotations/campus_dictionary.csv",
    "data/annotations/site_gold_standard.csv",
    "data/annotations/test_v3_template.csv",
)


def _progress(started: float) -> Any:
    """Return a printer of progress lines, with the minutes elapsed; they show no name."""

    def show(line: str) -> None:
        print(f"[{(time.time() - started) / 60:5.1f} min] {line}", flush=True)

    return show


def _version_3_classifier(snapshot: dict[str, Any]) -> PairClassifier:
    """Load registry version 3's classifier and check it is the one the snapshot records."""
    entry = next(item for item in snapshot["versions"] if int(item["version"]) == 3)
    classifier = PairClassifier.load(MODEL_V3)
    if classifier.training_fingerprint != entry["training_fingerprint"]:
        raise ValueError(f"{MODEL_V3} is not registry version 3: its training fingerprint differs")
    return classifier


def main() -> None:  # noqa: PLR0915 - one straight reading, step by step
    """Read both versions' heads of the lists, and record once or compare."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", action="store_true", help="write the record; only once")
    args = parser.parse_args()
    if args.record and RECORD.exists():
        sys.exit(f"Refused: {RECORD} exists; the head of the lists is recorded once")
    if not args.record and not RECORD.exists():
        sys.exit(f"Not recorded: {RECORD} does not exist; the author orders the run (--record)")
    for needed in (SELECTION, SNAPSHOT, MODEL_V3, MODEL_V2):
        if not needed.exists():
            sys.exit(f"Blocked: {needed} not found; phase 320's choice and registration come first")
    show = _progress(time.time())
    try:
        cohort = load_cohort(ROOT)
        records = read_jsonl(ROOT / "data" / "v3" / "bronze" / "studies.jsonl")
        verify_pinned(records, read_record(ROOT / "data" / "manifests" / "v3" / "bronze.json"))
        terms = load_trial_terms(ROOT, records)
        indications = read_record(COHORT)["first_screen"][:INDICATIONS]
        selection, snapshot = read_record(SELECTION), read_record(SNAPSHOT)
        about = snapshot["version_3"]
        if about["system"] != selection["chosen"]["system"]:
            raise ValueError("the registry's version 3 is not the system phase 320 chose")
        system = next(item for item in SYSTEMS if item.label == about["system"])
        if system.normalization_label != about["normalization"]:
            raise ValueError("the registry's normalization is not the chosen system's")
        classifier = _version_3_classifier(snapshot)
        _, scorer = champion_scorer(read_record(ROOT / "models" / "registry.json"), MODEL_V2)
        aliases = load_campus_dictionary(ROOT / "data" / "annotations" / "campus_dictionary.csv")
        rules = read_campus_rules(CURATION / "campus_rules_v3.csv")
        shared = read_shared_names(CURATION / "shared_names.csv")
        rarity = read_token_table(REFERENCE / "token_document_frequency_v3.csv")
        gold = load_gold_standard(ROOT / "data" / "annotations" / "site_gold_standard.csv")
        drawn_names = read_names(TEMPLATE)
        municipalities = read_municipalities(REFERENCE / "ine_municipalities_2026.csv")
        province_table = read_provinces(REFERENCE / "ine_provinces.csv")
    except FileNotFoundError as error:
        sys.exit(f"Blocked: {error}")
    except (StopIteration, ValueError) as error:
        sys.exit(f"Refused: {error}")
    show(f"cohort read: {cohort.product_trials:,} trials, {len(cohort.rows):,} facility rows")

    register = municipality_provinces(municipalities)
    province_names = municipality_provinces(province_table)
    places = read_place_names(REFERENCE / "place_names.csv", register, province_names)
    placed_all = place_rows(
        cohort.rows, register, province_names, places, municipality_codes(municipalities)
    )
    product = set(terms)
    withdrawn = {
        nct(r)
        for r in records
        if nct(r) in product
        and (r["protocolSection"].get("statusModule") or {}).get("overallStatus") == WITHDRAWN
    }
    trials = {
        str(item["mesh_id"]): indication_trials(terms, str(item["mesh_id"]), withdrawn)
        for item in indications
    }
    vall = [str(name) for name in gold.loc[gold["site_id"] == VALL_D_HEBRON, "name"]]

    # Version 2, every part of its own, on version 3's extract.
    raw_all = [name if isinstance(name, str) else "" for name in cohort.rows["name"]]
    records_2 = version_2_records(raw_all, list(cohort.rows["city"]))
    resolved = resolve(records_2, score_candidates(records_2, scorer), scorer, aliases, linkage=C2)

    def site_2(raw: str) -> str | None:
        if not raw.strip() or is_masked(raw):
            return None
        key = normalize_name(raw)
        return resolved.clusters.get(key) if key else None

    sites_2 = [site_2(raw) for raw in raw_all]
    view_2 = VersionView(
        label="v2",
        system=(
            "Version 2 as registered: its classifier, normalization v2, key C2 and version 2's "
            "campus dictionary, on version 3's extract"
        ),
        rows=version_rows(list(cohort.rows["nct_id"]), sites_2, placed_all),
        names=canonical_names(sites_2, raw_all, normalize_name),
        links=resolved.site_links[list(LINK_COLUMNS)],
        order=BY_SCORE,
    )
    holders_2 = Counter(site for site in map(site_2, vall) if site is not None)
    show(f"version 2: {len(set(filter(None, sites_2))):,} sites")

    # Version 3, the chosen system with registry version 3's classifier.
    label = system.normalization_label
    normalize = NORMALIZATIONS[label]
    named = [str(name) for name in cohort.named["name"]]
    units_of = shared_units(shared, label)
    units = name_units(named, list(cohort.named["city"]), cohort.placed, normalize, units_of)
    view = cohort_view(units, rarity[label], rules)
    model = FeatureModel(
        model=classifier.model,
        feature_names=tuple(classifier.feature_names),
        threshold=classifier.threshold,
        strict_threshold=classifier.strict_threshold,
    )
    resolution = resolve_system(system, view, model, rules)
    position = {key: index for index, key in enumerate(units.records["key"])}
    sites_3 = [
        None if key is None or key not in position else resolution.sites[position[key]]
        for key in row_keys(named, cohort.placed, normalize, units_of)
    ]
    links_3 = resolution.site_links.loc[resolution.site_links["same_province"]]
    view_3 = VersionView(
        label="v3",
        system=(
            f"Version 3 as chosen in phase 320 ({system.label}), with registry version 3's "
            "classifier and version 3's campus rules"
        ),
        rows=version_rows(list(cohort.named["nct_id"]), sites_3, cohort.placed),
        names=canonical_names(sites_3, named, normalize),
        links=links_3[list(LINK_COLUMNS)].reset_index(drop=True),
        order=BY_LINKS,
    )
    holders_3 = Counter(
        resolution.sites[position[units.raw_keys[name]]]
        for name in vall
        if name in units.raw_keys and units.raw_keys[name] in position
    )
    show(f"version 3: {len(set(filter(None, sites_3))):,} sites")

    persons = [raw for raw in raw_all if raw and name_digest(raw) in cohort.persons]
    shown = Shown(
        withheld=frozenset(form(raw) for raw in persons for form in NORMALIZATIONS.values()),
        drawn=frozenset(
            form(name) for name in drawn_names for form in (normalize_name, normalize_name_v3)
        ),
        provinces=dict(zip(province_table["province"], province_table["name"], strict=True)),
        municipalities={
            f"{province}{code}": name
            for province, code, name in zip(
                municipalities["province"],
                municipalities["municipality"],
                municipalities["name"],
                strict=True,
            )
        },
    )
    versions = {
        "v2": version_reading(view_2, indications, trials, holders_2, shown),
        "v3": version_reading(view_3, indications, trials, holders_3, shown),
    }
    counts = {
        "product_trials": cohort.product_trials,
        "withdrawn": len(withdrawn),
        "facility_rows": len(cohort.rows),
        "named_rows_v3": len(cohort.named),
        "vall_d_hebron_names": len(vall),
    }
    inputs = {path: file_sha256(ROOT / path) for path in PINNED}
    record = canonical(head_record(indications, versions, counts, inputs, cohort.snapshot_id))
    report = render_head(record)
    if args.record:
        print(f"Wrote {write_record(record, RECORD)}")
        RECORD.with_suffix(".md").write_text(report, encoding="utf-8")
        print(f"Wrote {RECORD.with_suffix('.md')}")
        return
    found = differences(read_record(RECORD), record)
    if found:
        sys.exit("Not reproduced; nothing written:\n" + "\n".join(f"  {line}" for line in found))
    print(f"Reproduced {RECORD}; nothing written.")


if __name__ == "__main__":
    main()
