"""Evaluate version 3 once, on the new names, and record it (phase 330).

Usage:
    uv run python scripts/run_er_evaluation_v3.py --record            # once, on the author's order
    uv run python scripts/run_er_evaluation_v3.py --verify            # reproduce it; write nothing
    uv run python scripts/run_er_evaluation_v3.py --rerun "<reason>"  # a corrected label (ADR-006)

ADR-006 and ADR-021 (point 5). Three systems are read end to end on the same pairs: version
2, on every part of its own; version 3, as chosen in phase 320 and registered as version 3;
and key C2 fed by baseline B3. Classifiers v2 and v3 are read pairwise beside them, and two
analyses are reported: version 2's recipe trained on all development names, and version 3
without its campus rules. The reading comes from the interval of the difference in
end-to-end F1, version 3 minus version 2, with the sentence ADR-021 fixed for its outcome.

Before it computes anything, it checks, and on any mismatch it writes nothing:

- every input the draw record pins has its digest;
- the annotation is complete and valid against the template;
- phase 320's record and version 3's registry name the same system, and the classifier on
  disk is registry version 3;
- the draw, repeated, gives the template's names in their order;
- version 2's own path reproduces its resolution of the extract of 2026-12-09.

The record is ``reports/er_evaluation_v3.{json,md}``: figures and counts, never a name. The
evaluation runs once; ``--verify`` recomputes and compares with the last run; ``--rerun``
appends a run with its reason. All logic lives in ``siteforge.version_3_evaluation`` and the
modules it names.
"""

import argparse
import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd

from siteforge.datasets.masked import is_masked
from siteforge.datasets.province import read_shared_names
from siteforge.entity_resolution.annotation import load_gold_standard, read_split
from siteforge.entity_resolution.campus_aliases import load_campus_dictionary
from siteforge.entity_resolution.campus_v3 import read_campus_rules
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.classifier_v3 import FeatureModel, train_features
from siteforge.entity_resolution.cluster import C2, resolve, score_candidates
from siteforge.entity_resolution.cluster_v3 import name_units
from siteforge.entity_resolution.clustering_selection import champion_scorer
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.entity_resolution.registry import BASELINE
from siteforge.entity_resolution.similarity import FEATURE_NAMES, BaselineScorer
from siteforge.entity_resolution.similarity_v3 import add_features_v3, read_token_table
from siteforge.ingestion.bronze import read_jsonl
from siteforge.ingestion.manifest import file_sha256, verify_pinned
from siteforge.test_sample import align_to_template, annotation_problems, read_annotation
from siteforge.version_3 import (
    NORMALIZATIONS,
    RECIPE,
    SYSTEMS,
    CohortView,
    cohort_view,
    development_folds,
    development_names,
    development_pairs,
    is_shared_name,
    load_cohort,
    read_corrections,
    resolve_system,
    shared_units,
    version_2_records,
)
from siteforge.version_3_evaluation import (
    B3_C2,
    CLASSIFIER_V2,
    CLASSIFIER_V3,
    LABEL,
    RECIPE_ALL,
    SEED,
    VERSION_2,
    VERSION_3,
    WITHOUT_RULES,
    declared_bias,
    development_sides,
    draw_input_changes,
    evaluation_pairs,
    evaluation_run,
    labelled_test_names,
    labels_made,
    name_counts,
    pairwise,
    redrawn_names,
    render_evaluation,
    same_site,
    version_2_path_changes,
)

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
ANNOTATIONS = ROOT / "data" / "annotations"
CURATION = ROOT / "data" / "curation"
RECORD = REPORTS / "er_evaluation_v3.json"
ANNOTATED = ANNOTATIONS / "test_v3_annotated.csv"
TEMPLATE = ANNOTATIONS / "test_v3_template.csv"
SNAPSHOT = ROOT / "models" / "v3" / "registry.json"
MODEL_V3 = ROOT / "models" / "v3" / "pair_classifier.joblib"
MODEL_V2 = ROOT / "models" / "pair_classifier.joblib"
SILVER_ROWS = ROOT / "data" / "silver" / "facility_rows.parquet"
EXTRACT = ROOT / "data" / "v3" / "bronze" / "studies.jsonl"
CORRECTIONS = "data/annotations/label_corrections_v3.csv"
# The inputs whose digests each run holds. The joblib files are not pinned: git ignores
# them, and the registry snapshots' training fingerprints say which model they are.
PINNED = (
    "data/v3/bronze/studies.jsonl",
    "data/annotations/test_v3_template.csv",
    "data/annotations/test_v3_annotated.csv",
    "data/annotations/site_gold_standard.csv",
    "data/annotations/site_split.csv",
    "data/annotations/campus_dictionary.csv",
    "data/curation/campus_rules_v3.csv",
    "data/curation/shared_names.csv",
    "data/curation/placeholder_patterns_v3.csv",
    "data/curation/placeholder_patterns_v3_draw.csv",
    "data/curation/person_names_v3.csv",
    "data/reference/token_document_frequency_v3.csv",
    "data/manifests/resolution_bronze.json",
    "reports/test_v3_draw.json",
    "reports/test_v3_labels.json",
    "reports/test_v3_review.json",
    "reports/version_3_selection.json",
    "models/v3/registry.json",
    "models/registry.json",
)


def _progress(started: float) -> Any:
    """Return a printer of progress lines, with the minutes elapsed; they show no name."""

    def show(line: str) -> None:
        print(f"[{(time.time() - started) / 60:5.1f} min] {line}", flush=True)

    return show


def _refuse(message: str) -> None:
    sys.exit(f"Refused; nothing written: {message}")


def _sites_of(view: CohortView, sites: list[str]) -> Any:
    """Return a version 3 system's site of a raw name, from its view's keys."""
    position = {key: index for index, key in enumerate(view.units.records["key"])}

    def site_of(raw: str) -> str | None:
        key = view.units.raw_keys.get(raw)
        return None if key is None or key not in position else sites[position[key]]

    return site_of


def main() -> None:  # noqa: PLR0912, PLR0915 - one straight evaluation, step by step
    """Check, evaluate, and record once, reproduce or rerun."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--record", action="store_true", help="the single evaluation; once")
    mode.add_argument("--verify", action="store_true", help="recompute and compare; no write")
    mode.add_argument("--rerun", metavar="REASON", help="a further run, with its reason")
    args = parser.parse_args()
    if args.record and RECORD.exists():
        sys.exit(f"Refused: {RECORD} exists; the evaluation runs once (ADR-006)")
    if not args.record and not RECORD.exists():
        sys.exit(f"Not recorded: {RECORD} does not exist; the author orders the run (--record)")
    if args.rerun is not None and not args.rerun.strip():
        sys.exit("Refused: a rerun needs its reason (ADR-006)")
    for needed in (ANNOTATED, SNAPSHOT, MODEL_V3, MODEL_V2, SILVER_ROWS, EXTRACT):
        if not needed.exists():
            sys.exit(f"Blocked: {needed} not found")
    show = _progress(time.time())
    checks = []

    draw = read_record(REPORTS / "test_v3_draw.json")
    changed = draw_input_changes(draw, ROOT)
    if changed:
        _refuse("inputs pinned by the draw record changed: " + ", ".join(changed))
    checks.append(f"Every input the draw record pins has its digest ({len(draw['inputs'])}).")

    template = read_annotation(TEMPLATE)
    try:
        copy = read_annotation(ANNOTATED)
    except ValueError as error:
        _refuse(str(error))
    problems = annotation_problems(copy, template)
    if problems:
        _refuse(f"the annotation has {len(problems)} problems; check it with review_test_labels.py")
    aligned = align_to_template(copy, template)
    if aligned is None:
        _refuse("the annotation's rows are not the template's")
        return
    aligned = aligned.assign(site_id=aligned["site_id"].str.strip())
    if (aligned["site_id"] == "").any():
        _refuse(f"{int((aligned['site_id'] == '').sum())} names are not annotated")
    checks.append(f"The annotation is complete and valid against the template ({len(aligned)}).")

    selection, snapshot = read_record(REPORTS / "version_3_selection.json"), read_record(SNAPSHOT)
    chosen_label = selection["chosen"]["system"]
    if snapshot["version_3"]["system"] != chosen_label:
        _refuse("version 3's registry does not name the system phase 320 chose")
    chosen = next(system for system in SYSTEMS if system.label == chosen_label)
    entry = next(item for item in snapshot["versions"] if int(item["version"]) == 3)
    classifier_v3 = PairClassifier.load(MODEL_V3)
    if classifier_v3.training_fingerprint != entry["training_fingerprint"]:
        _refuse(f"{MODEL_V3} is not registry version 3")
    checks.append("Phase 320's record and version 3's registry name the same system.")

    records = read_jsonl(EXTRACT)
    verify_pinned(records, read_record(ROOT / "data" / "manifests" / "v3" / "bronze.json"))
    if redrawn_names(ROOT, records) != list(template["name"]):
        _refuse("the draw, repeated, does not give the template's names")
    checks.append("The draw, repeated, gives the template's names in their order.")
    show("the draw repeated")

    registry_v2 = read_record(ROOT / "models" / "registry.json")
    _, classifier_v2 = champion_scorer(registry_v2, MODEL_V2)
    if not isinstance(classifier_v2, PairClassifier):
        _refuse("registry version 2's champion is not its trained classifier")
        return
    aliases = load_campus_dictionary(ANNOTATIONS / "campus_dictionary.csv")
    manifest = read_record(ROOT / "data" / "manifests" / "resolution_bronze.json")
    if version_2_path_changes(pd.read_parquet(SILVER_ROWS), classifier_v2, aliases, manifest):
        _refuse("version 2's own path does not reproduce its resolution of 2026-12-09")
    checks.append(
        "Version 2's own path reproduces `data/manifests/resolution_bronze.json` on the extract "
        "of 2026-12-09: its site resolution and its links."
    )
    show("version 2's path checked on the extract of 2026-12-09")

    # The pairs.
    shared = read_shared_names(CURATION / "shared_names.csv")
    gold = load_gold_standard(ANNOTATIONS / "site_gold_standard.csv")
    split = read_split(ANNOTATIONS / "site_split.csv")
    development = development_names(
        gold, split, read_corrections(ROOT / CORRECTIONS), is_shared_name(shared)
    )
    sides = development_sides(development, split)
    test = labelled_test_names(aligned)
    pairs = evaluation_pairs(test, development, sides)
    show(f"{len(pairs):,} pairs, {int(pairs['same_site'].sum()):,} positive")

    # Version 2 on every part of its own, and C2 fed by B3, on version 3's extract.
    cohort = load_cohort(ROOT)
    raw_all = [name if isinstance(name, str) else "" for name in cohort.rows["name"]]
    records_2 = version_2_records(raw_all, list(cohort.rows["city"]))
    baseline = next(item for item in registry_v2["versions"] if item["role"] == BASELINE)
    b3 = BaselineScorer(strict_threshold=baseline["strict_threshold"])
    clusters = {
        VERSION_2: resolve(
            records_2,
            score_candidates(records_2, classifier_v2),
            classifier_v2,
            aliases,
            linkage=C2,
        ).clusters,
        B3_C2: resolve(
            records_2, score_candidates(records_2, b3), b3, aliases, linkage=C2
        ).clusters,
    }
    for system, found in clusters.items():

        def site_2(raw: str, found: dict[str, str] = found) -> str | None:
            if not raw.strip() or is_masked(raw):
                return None
            key = normalize_name(raw)
            return found.get(key) if key else None

        pairs[system] = same_site(pairs, site_2)
    show("version 2 and C2 fed by B3 resolved")

    # Version 3, and the two analyses.
    rules = read_campus_rules(CURATION / "campus_rules_v3.csv")
    rarity = read_token_table(ROOT / "data" / "reference" / "token_document_frequency_v3.csv")
    named = [str(name) for name in cohort.named["name"]]
    views: dict[str, CohortView] = {}
    for label in sorted({chosen.normalization_label, RECIPE.normalization_label}):
        units = name_units(
            named,
            list(cohort.named["city"]),
            cohort.placed,
            NORMALIZATIONS[label],
            shared_units(shared, label),
        )
        views[label] = cohort_view(units, rarity[label], rules)
    model_3 = FeatureModel(
        model=classifier_v3.model,
        feature_names=tuple(classifier_v3.feature_names),
        threshold=classifier_v3.threshold,
        strict_threshold=classifier_v3.strict_threshold,
    )
    view_3 = views[chosen.normalization_label]
    for system, dictionary in ((VERSION_3, "v3_rules"), (WITHOUT_RULES, "none")):
        resolution = resolve_system(chosen, view_3, model_3, rules, dictionary)
        pairs[system] = same_site(pairs, _sites_of(view_3, resolution.sites))
    show("version 3 resolved, with and without its campus rules")

    folds = development_folds(
        dict(zip(development["site_id"], development["site_stratum"], strict=True))
    )
    label = RECIPE.normalization_label
    training = add_features_v3(
        development_pairs(development, folds, NORMALIZATIONS[label]),
        "name_a_normalized",
        "name_b_normalized",
        rarity[label],
    )
    recipe = train_features(training, FEATURE_NAMES, SEED)
    resolution = resolve_system(RECIPE, views[label], recipe, rules)
    pairs[RECIPE_ALL] = same_site(pairs, _sites_of(views[label], resolution.sites))
    show("version 2's recipe, trained on all development names, resolved")

    pairs[CLASSIFIER_V2] = pairwise(pairs, classifier_v2, normalize_name)
    pairs[CLASSIFIER_V3] = pairwise(
        pairs, classifier_v3, NORMALIZATIONS[chosen.normalization_label]
    )
    show("classifiers v2 and v3 read pairwise")

    inputs = {path: file_sha256(ROOT / path) for path in PINNED}
    inputs[CORRECTIONS] = (
        file_sha256(ROOT / CORRECTIONS) if (ROOT / CORRECTIONS).exists() else "absent"
    )
    version_2 = next(item for item in registry_v2["versions"] if item["role"] != BASELINE)
    context = {
        "rerun_reason": args.rerun,
        "labels": labels_made(
            read_record(REPORTS / "test_v3_labels.json"),
            read_record(REPORTS / "test_v3_review.json"),
        ),
        "names": name_counts(aligned, test, development, sides),
        "bias": declared_bias(draw),
        "checks": checks,
        "chosen": chosen_label,
        "registry": {
            "version_3": {
                key: entry[key]
                for key in ("version", "training_fingerprint", "threshold", "strict_threshold")
            },
            "version_2": {
                key: version_2[key]
                for key in ("version", "training_fingerprint", "threshold", "strict_threshold")
            },
        },
        "recipe": {"threshold": recipe.threshold, "strict_threshold": recipe.strict_threshold},
        "inputs": inputs,
        "snapshot_id": cohort.snapshot_id,
    }
    if args.verify:
        context["rerun_reason"] = read_record(RECORD)["runs"][-1]["rerun_reason"]
    run = canonical(evaluation_run(pairs, context))
    show("figures and intervals computed")

    if args.verify:
        found = differences(read_record(RECORD)["runs"][-1], run)
        if found:
            sys.exit("Not reproduced; nothing written:\n" + "\n".join(f"  {x}" for x in found))
        print(f"Reproduced {RECORD}; nothing written.")
        return
    record = {"label": LABEL, "runs": [run]}
    if args.rerun is not None:
        record = read_record(RECORD)
        record["runs"].append(run)
    report = render_evaluation(record)
    print(report)
    print(f"Wrote {write_record(record, RECORD)}")
    RECORD.with_suffix(".md").write_text(report, encoding="utf-8")
    print(f"Wrote {RECORD.with_suffix('.md')}")


if __name__ == "__main__":
    main()
