"""Evaluate once on the test side of the annotation (phases 90 and 92).

Usage:
    uv run python scripts/run_er_evaluation.py                     # the single evaluation
    uv run python scripts/run_er_evaluation.py --verify            # reproduce it; write nothing
    uv run python scripts/run_er_evaluation.py --rerun "<reason>"  # a second evaluation
    uv run python scripts/run_er_evaluation.py --analysis          # the product's site key

The first run writes ``reports/er_evaluation.json``, the record, and its Markdown rendering.
It needs the trained classifier, the registry snapshot that says which version is champion
(the promotion is decided before the evaluation, ADR-017), and the cohort's tables. It
refuses a stale model, a changed frozen input and stale pairs (ADR-006).

The test side is evaluated once: with a record in place the script refuses to run again,
whatever ``--reports`` says and wherever it runs from, unless ``--rerun`` gives the reason,
which the record keeps.

``--verify`` is a reproduction, not a second evaluation: it recomputes with the frozen
inputs, compares with the last entry of the record — fingerprints, counts and threshold
exactly, metrics within 0.01 — and writes nothing. Without the cohort's tables it checks the
pairwise part only and says what it skipped.

``--analysis`` is not an evaluation either (ADR-017, amended 2026-12-14). It computes the
test-side figures of the product's site key, the one ``scripts/select_clustering.py`` chose
on the train side, and writes them once to ``reports/er_post_evaluation.json`` and its
rendering, labelled as a post-evaluation analysis on a test side already seen. The
evaluation's record is not touched. It stops if its pairwise figures are not the
evaluation's; with the analysis in place, it compares and writes nothing. All logic lives in
``siteforge.entity_resolution.evaluate``.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from siteforge.config import get_settings
from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.pairs import check_pairs_current, pairs_from_annotation
from siteforge.entity_resolution.annotation import (
    ANNOTATED_FILE,
    SPLIT_FILE,
    TEMPLATE_FILE,
    frozen_inputs,
    load_gold_standard,
    read_development_names,
    read_split,
)
from siteforge.entity_resolution.blocking import candidate_pairs, name_records
from siteforge.entity_resolution.campus_aliases import load_campus_dictionary
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.cluster import Scorer, resolve_sites
from siteforge.entity_resolution.evaluate import (
    ANALYSIS_LABEL,
    RESAMPLES,
    blocking_kept,
    check_fingerprint,
    check_frozen,
    comparable,
    evaluation_record,
    held_out_pairs,
    pairwise_changes,
    post_evaluation_record,
    render_post_evaluation,
    render_report,
)
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.entity_resolution.similarity import BaselineScorer

# The committed record: "evaluated once" is keyed to it, whatever --reports says and
# whichever directory the script runs from (phase 74).
ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "reports" / "er_evaluation.json"
# The record of the site key's choice, and the analysis of that key on the test side.
SELECTION = "clustering_selection.json"
ANALYSIS = "er_post_evaluation.json"
BASELINE = "baseline"


def _champion(registry: dict[str, Any], classifier: PairClassifier) -> dict[str, Any]:
    """Return the champion's version, role and family, and the classifier's own version."""
    held = {entry["version"]: entry for entry in registry["versions"]}
    mine = [
        entry["version"]
        for entry in registry["versions"]
        if entry["training_fingerprint"] == classifier.training_fingerprint
        and entry["family"] == classifier.family
        and entry["threshold"] == classifier.threshold
    ]
    if not mine or "champion" not in registry["aliases"]:
        raise ValueError(
            "the registry snapshot does not describe this model: train, then decide the "
            "promotion with `scripts/promote_model.py --promote --record`"
        )
    champion = held[registry["aliases"]["champion"]]
    return {
        "version": champion["version"],
        "role": champion["role"],
        "family": champion["family"],
        "strict_threshold": champion["strict_threshold"],
        "model_version": mine[0],
    }


def _write_or_compare(
    analysis: dict[str, Any], evaluated: dict[str, Any], analysis_path: Path
) -> None:
    """Write the post-evaluation analysis once; with one in place, compare and write nothing."""
    changed = pairwise_changes(evaluated, analysis)
    if changed:
        lines = "\n".join(f"  {line}" for line in changed)
        sys.exit(
            f"Stopped: the pairwise figures are not the evaluation's; nothing written:\n{lines}"
        )
    if analysis_path.exists():
        found = differences(read_record(analysis_path), analysis)
        if found:
            lines = "\n".join(f"  {line}" for line in found)
            sys.exit(f"Not reproduced; nothing written:\n{lines}")
        print(f"Reproduced {analysis_path}; nothing written.")
        return
    print(f"Wrote {write_record(analysis, analysis_path)}")
    report = analysis_path.with_suffix(".md")
    report.write_text(render_post_evaluation(analysis), encoding="utf-8")
    print(f"Wrote {report}")
    print(f"Site key {analysis['key'].upper()}: {ANALYSIS_LABEL}; the evaluation is untouched.")


def main() -> None:
    """Check the inputs, evaluate, and write the record or compare with it."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--model", type=Path, default=Path("models/pair_classifier.joblib"))
    parser.add_argument("--registry", type=Path, default=Path("models/registry.json"))
    parser.add_argument(
        "--manifest", type=Path, default=Path("data/manifests/pipeline_bronze.json")
    )
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    parser.add_argument("--fixture", type=Path, default=Path("tests/fixtures/er_cases.json"))
    parser.add_argument("--rerun", help="why the test side is evaluated again")
    parser.add_argument("--verify", action="store_true", help="compare with the record only")
    parser.add_argument(
        "--analysis", action="store_true", help="post-evaluation analysis of the chosen site key"
    )
    args = parser.parse_args()

    record_path = args.reports / RECORD.name
    selection_path = record_path.with_name(SELECTION)
    if args.analysis:
        if args.rerun or args.verify:
            sys.exit("Refused: --analysis is neither an evaluation nor its verification")
        if not record_path.exists():
            sys.exit(f"Blocked: {record_path} not found; the analysis comes after the evaluation")
        if not selection_path.exists():
            sys.exit(
                f"Blocked: {selection_path} not found; choose the site key first: "
                "`scripts/select_clustering.py --record`"
            )
    elif args.verify:
        if args.rerun:
            sys.exit("Refused: --verify compares and writes nothing; it takes no --rerun")
        if not record_path.exists():
            sys.exit(f"Blocked: {record_path} not found; there is no evaluation to verify")
    else:
        done = next((path for path in (RECORD, record_path) if path.exists()), None)
        if done and not args.rerun:
            sys.exit(f"Refused: {done} exists and the test side is evaluated once; give --rerun")
        if args.rerun and not record_path.exists():
            sys.exit(f"Refused: --rerun is for a second evaluation; {record_path} does not exist")

    annotations = args.data / "annotations"
    cohort = {
        "site_names": args.data / "gold" / "site_names.parquet",
        "facility_rows": args.data / "silver" / "facility_rows.parquet",
    }
    pairs_path = args.data / "gold" / "name_pairs.parquet"
    with_cohort = all(path.exists() for path in cohort.values())
    needed = [
        (args.manifest, "run `uv run siteforge pipeline --source bronze`"),
        (annotations / ANNOTATED_FILE, "the annotation is HUMAN-02"),
        (args.fixture, "the fixture is committed: `git restore tests/fixtures/er_cases.json`"),
    ]
    if not args.verify:
        # The evaluation itself needs the cohort; a reproduction may check the pairwise part.
        rebuild = "run `uv run siteforge pipeline --source bronze`"
        needed = [(pairs_path, rebuild), *((path, rebuild) for path in cohort.values()), *needed]
    for path, remedy in needed:
        if not path.exists():
            sys.exit(f"Blocked: {path} not found; {remedy}")
    development_names = read_development_names(args.fixture)
    try:
        if args.verify and not pairs_path.exists():
            name_pairs = pairs_from_annotation(annotations, development_names)
        else:
            name_pairs = read_valid_table("name_pairs", pairs_path)
        held_out_pairs(name_pairs)
        gold = load_gold_standard(annotations / ANNOTATED_FILE, annotations / TEMPLATE_FILE)
    except ValueError as error:
        sys.exit(f"Blocked: {error}")
    for path, remedy in (
        (args.model, "train it first: `scripts/train_pair_classifier.py --annotation-final`"),
        (
            args.registry,
            "decide the promotion first: `scripts/promote_model.py --promote --record`",
        ),
    ):
        if not path.exists():
            sys.exit(f"Blocked: {path} not found; {remedy}")
    classifier = PairClassifier.load(args.model)
    try:
        check_fingerprint(classifier, name_pairs)
        check_frozen(classifier, frozen_inputs(annotations))
        check_pairs_current(name_pairs, annotations, development_names)
        champion = _champion(read_record(args.registry), classifier)
    except ValueError as error:
        sys.exit(f"Refused: {error}")

    if args.analysis:
        records = name_records(
            read_valid_table("site_names", cohort["site_names"]),
            read_valid_table("facility_rows", cohort["facility_rows"]),
        )
        scorer: Scorer = classifier
        if champion["role"] == BASELINE:
            scorer = BaselineScorer(strict_threshold=champion["strict_threshold"])
        selection = read_record(selection_path)
        aliases = load_campus_dictionary(annotations / "campus_dictionary.csv")
        evaluated = read_record(record_path)["runs"][-1]
        try:
            analysis = canonical(
                post_evaluation_record(
                    name_pairs,
                    classifier,
                    resolve_sites(records, scorer, aliases, linkage=selection["chosen"]),
                    selection,
                    champion,
                    evaluated["n_resamples"],
                    evaluated["seed"],
                )
            )
        except ValueError as error:
            sys.exit(f"Refused: {error}")
        _write_or_compare(analysis, evaluated, record_path.with_name(ANALYSIS))
        return

    blocking, end_to_end = None, None
    if with_cohort:
        records = name_records(
            read_valid_table("site_names", cohort["site_names"]),
            read_valid_table("facility_rows", cohort["facility_rows"]),
        )
        aliases = load_campus_dictionary(annotations / "campus_dictionary.csv")
        end_to_end = {
            "end_to_end": resolve_sites(records, classifier, aliases),
            "end_to_end_no_dictionary": resolve_sites(records, classifier, {}),
            "end_to_end_no_guard": resolve_sites(records, classifier, aliases, guard=False),
        }
        if champion["role"] == BASELINE:
            # The classifier was not promoted: the product uses B3, so its figures are due.
            b3 = BaselineScorer(strict_threshold=champion["strict_threshold"])
            end_to_end["end_to_end_champion"] = resolve_sites(records, b3, aliases)
        blocking = blocking_kept(held_out_pairs(name_pairs), records, candidate_pairs(records))
    entry = canonical(
        evaluation_record(
            name_pairs,
            classifier,
            gold,
            read_split(annotations / SPLIT_FILE),
            development_names,
            json.loads(args.manifest.read_text(encoding="utf-8")),
            champion,
            RESAMPLES,
            get_settings().random_seed,
            blocking,
            end_to_end,
            args.rerun,
        )
    )

    runs = read_record(record_path)["runs"] if record_path.exists() else []
    if args.verify:
        partial = not with_cohort
        found = differences(comparable(runs[-1], partial), comparable(entry, partial))
        if partial:
            print(f"Without the cohort's tables, not checked: {', '.join(entry['skipped'])}.")
        if found:
            lines = "\n".join(f"  {line}" for line in found)
            sys.exit(f"Not reproduced; nothing written:\n{lines}")
        print(f"Reproduced {record_path}; nothing written.")
        return
    runs = [*runs, entry]
    print(f"Wrote {write_record({'runs': runs}, record_path)}")
    report = record_path.with_suffix(".md")
    report.write_text(render_report(runs), encoding="utf-8")
    print(f"Wrote {report}")
    verdict = entry["verdict"]
    for stratum, cells in verdict["strata"].items():
        print(f"  {stratum}: " + ", ".join(f"{b} {cell['verdict']}" for b, cell in cells.items()))
    print(f"Success criterion of ADR-013: {'met' if verdict['met'] else 'not met'}.")


if __name__ == "__main__":
    main()
