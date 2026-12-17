"""Measure version 3's 36 candidate systems out of fold, choose one, and record it once.

Usage:
    uv run python scripts/select_version_3.py --record   # measure and record, once, on the order
    uv run python scripts/select_version_3.py            # measure again and compare with it

The first measurement is the recorded one: without the record, the script measures nothing,
so that no figure is seen before it is written.

ADR-021 (point 4) and phase 320. Every system is measured on development data only: the 476
annotated names, in five folds by site. The new test sample is not read, and no drawn name is
shown. The record, ``reports/version_3_selection.{json,md}``, holds every system's figures by
pair stratum, the choice and why, the signals, the pairs each veto keeps apart, the pairs the
chosen system reads differently from version 2's recipe, point 5's two analyses on
development data, and the chosen system under each campus dictionary.

It needs version 3's extract (phase 302), the token table, and version 2's classifier,
``models/pair_classifier.joblib``, trained by ``scripts/prepare_cohort.py``. All logic lives
in ``siteforge.version_3`` and the modules it names.
"""

import argparse
import sys
import time
from pathlib import Path
from typing import Any

from siteforge.datasets.province import read_shared_names
from siteforge.entity_resolution.annotation import load_gold_standard, read_split
from siteforge.entity_resolution.campus_aliases import load_campus_dictionary
from siteforge.entity_resolution.campus_v3 import read_campus_rules
from siteforge.entity_resolution.cluster_v3 import name_units
from siteforge.entity_resolution.clustering_selection import champion_scorer
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.entity_resolution.similarity_v3 import add_features_v3, read_token_table
from siteforge.ingestion.manifest import file_sha256
from siteforge.version_3 import (
    DICTIONARIES,
    NORMALIZATIONS,
    SYSTEMS,
    SelectionInputs,
    changed_pairs,
    choose_system,
    chosen_readings,
    cohort_view,
    development_folds,
    development_names,
    development_pairs,
    figures,
    is_shared_name,
    load_cohort,
    measure_systems,
    old_test_side,
    read_corrections,
    read_pairs,
    render_selection,
    selection_record,
    shared_units,
    version_2_records,
    version_2_sites,
    veto_pairs,
)

ROOT = Path(__file__).resolve().parents[1]
ANNOTATIONS = ROOT / "data" / "annotations"
CURATION = ROOT / "data" / "curation"
TOKENS = ROOT / "data" / "reference" / "token_document_frequency_v3.csv"
RECORD = ROOT / "reports" / "version_3_selection.json"
MODEL = ROOT / "models" / "pair_classifier.joblib"
# The inputs whose digests the record holds.
PINNED = (
    "data/v3/bronze/studies.jsonl",
    "data/reference/token_document_frequency_v3.csv",
    "data/curation/campus_rules_v3.csv",
    "data/curation/shared_names.csv",
    "data/curation/placeholder_patterns_v3.csv",
    "data/curation/placeholder_patterns_v3_draw.csv",
    "data/curation/person_names_v3.csv",
    "data/curation/registry_error_units.csv",
    "data/annotations/site_gold_standard.csv",
    "data/annotations/site_split.csv",
    "data/annotations/campus_dictionary.csv",
    "models/registry.json",
)
CORRECTIONS = "data/annotations/label_corrections_v3.csv"


def _progress(started: float) -> Any:
    """Return a printer of progress lines, with the minutes elapsed; they show no name."""

    def show(line: str) -> None:
        print(f"[{(time.time() - started) / 60:5.1f} min] {line}", flush=True)

    return show


def main() -> None:
    """Measure, choose, and record once or compare."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", action="store_true", help="write the record; only once")
    args = parser.parse_args()
    if args.record and RECORD.exists():
        sys.exit(f"Refused: {RECORD} exists; the choice is recorded once (ADR-017)")
    if not args.record and not RECORD.exists():
        # The first measurement is the recorded one: no figure is seen before it is written.
        sys.exit(f"Not recorded: {RECORD} does not exist; the author orders the run (--record)")
    if not TOKENS.exists():
        sys.exit(f"Blocked: {TOKENS} not found; run scripts/build_token_table.py --record")
    if not MODEL.exists():
        sys.exit(f"Blocked: {MODEL} not found; scripts/prepare_cohort.py trains version 2")
    show = _progress(time.time())
    try:
        cohort = load_cohort(ROOT)
        rarity = read_token_table(TOKENS)
        rules = read_campus_rules(CURATION / "campus_rules_v3.csv")
        shared = read_shared_names(CURATION / "shared_names.csv")
        gold = load_gold_standard(ANNOTATIONS / "site_gold_standard.csv")
        split = read_split(ANNOTATIONS / "site_split.csv")
        corrections = read_corrections(ROOT / CORRECTIONS)
        registry = read_record(ROOT / "models" / "registry.json")
        _, version_2 = champion_scorer(registry, MODEL)
        aliases = load_campus_dictionary(ANNOTATIONS / "campus_dictionary.csv")
    except FileNotFoundError as error:
        sys.exit(f"Blocked: {error}")
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    show(f"cohort read: {cohort.product_trials:,} trials, {len(cohort.named):,} named rows")

    names, cities = list(cohort.named["name"]), list(cohort.named["city"])
    views = {}
    for label, normalize in NORMALIZATIONS.items():
        units = name_units(names, cities, cohort.placed, normalize, shared_units(shared, label))
        views[label] = cohort_view(units, rarity[label], rules)
        show(
            f"normalization {label}: {len(units.records):,} names, "
            f"{len(views[label].candidates):,} candidate pairs, "
            f"{len(views[label].moved):,} moved by the campus rules"
        )

    development = development_names(gold, split, corrections, is_shared_name(shared))
    folds = development_folds(
        dict(zip(development["site_id"], development["site_stratum"], strict=True))
    )
    base = development_pairs(development, folds, normalize_name)
    training = {
        label: add_features_v3(
            development_pairs(development, folds, normalize),
            "name_a_normalized",
            "name_b_normalized",
            rarity[label],
        )
        for label, normalize in NORMALIZATIONS.items()
    }

    def readable(raw: str) -> bool:
        return all(raw in view.units.raw_keys for view in views.values())

    pairs = read_pairs(base, readable)
    show(f"development: {len(development):,} names, {len(pairs):,} pairs read")

    measurement = measure_systems(SYSTEMS, views, training, pairs, rules, progress=show)
    rows = {system: figures(measurement.predictions[system], pairs) for system in SYSTEMS}
    chosen, _ = choose_system(rows)
    show(f"chosen: {chosen.label}")

    group = (chosen.normalization_label, chosen.classifier)
    view, models = views[chosen.normalization_label], measurement.models[group]
    signals, by_dictionary = chosen_readings(
        chosen, view, models, pairs, development, folds, rules, aliases
    )
    show("chosen system: signals and dictionaries read")
    vetoes = veto_pairs(measurement, chosen, pairs, cohort.persons)
    changes = changed_pairs(measurement, chosen, pairs, cohort.persons)
    clusters = version_2_sites(
        version_2_records(list(cohort.rows["name"]), list(cohort.rows["city"])), version_2, aliases
    )
    test_sites = set(split.loc[split["split"] == "test", "site_id"])
    analyses = {
        "old_test_side": old_test_side(measurement, chosen, pairs, test_sites, clusters),
        "without_campus_rules": figures(by_dictionary["none"], pairs),
    }
    show("version 2 read on its old test side")

    labelled = gold.loc[gold["site_id"].notna() & ~gold["site_id"].isin(["MASKED", "AMBIGUOUS"])]
    read = development["name"].map(readable)
    counts = {
        "product_trials": cohort.product_trials,
        "named_rows": len(cohort.named),
        "development_names": len(gold),
        "labelled_names": len(labelled),
        "labelled_sites": int(labelled["site_id"].nunique()),
        "left_out_shared": int(labelled["name"].map(is_shared_name(shared)).sum()),
        "training_names": len(development),
        "training_pairs": len(base),
        "absent_from_cohort": int((~read).sum()),
        "read_names": int(read.sum()),
        "read_sites": int(development.loc[read, "site_id"].nunique()),
        "read_pairs": len(pairs),
        "read_positive": int(pairs["same_site"].sum()),
        **{f"names_{label}": len(view.units.records) for label, view in views.items()},
        **{f"candidate_pairs_{label}": len(view.candidates) for label, view in views.items()},
        **{f"campus_moved_{label}": len(view.moved) for label, view in views.items()},
        **{f"rows_in_no_unit_{label}": view.units.no_unit for label, view in views.items()},
    }
    fold_rows = [
        {
            "fold": fold,
            "sites": int(sum(value == fold for value in folds.values())),
            "pairs": int((pairs["fold"] == fold).sum()),
            "positive": int(pairs.loc[pairs["fold"] == fold, "same_site"].sum()),
        }
        for fold in range(len(models))
    ]
    thresholds = {
        f"normalization {label} / classifier {'v3' if classifier else 'v2'}": [
            {"threshold": model.threshold, "strict_threshold": model.strict_threshold}
            for model in group_models
        ]
        for (label, classifier), group_models in sorted(measurement.models.items())
    }
    digests = {path: file_sha256(ROOT / path) for path in PINNED}
    digests[CORRECTIONS] = (
        file_sha256(ROOT / CORRECTIONS) if (ROOT / CORRECTIONS).exists() else "absent"
    )
    context = SelectionInputs(counts, fold_rows, digests, cohort.snapshot_id, thresholds)
    dictionaries = {name: figures(by_dictionary[name], pairs) for name in DICTIONARIES}
    record = canonical(
        selection_record(rows, signals, vetoes, changes, analyses, dictionaries, context)
    )
    report = render_selection(record)
    print(report)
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
