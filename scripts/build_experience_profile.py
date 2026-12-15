"""Resolve the cohort's names into sites and write the experience profile (phase 110).

Usage:
    uv run python scripts/build_experience_profile.py            # compare with the manifest
    uv run python scripts/build_experience_profile.py --record   # write the manifest, once
    uv run python scripts/build_experience_profile.py --source sample   # the committed sample

It runs after the single evaluation: the cohort holds the names of the test side, so a table
of resolved sites is model output on those names (ADR-006). The sites are resolved with the
champion as it stood before the evaluation (ADR-017): the trained classifier, or baseline B3
if the classifier was not promoted. The site key is the one
``scripts/select_clustering.py`` chose on the train side (ADR-013); ``--record`` refuses to
run before that choice is recorded.

It writes four tables of model output to ``<data>/resolved/``, outside Gold (ADR-009). With
``--record`` it also writes their manifest, ``data/manifests/resolution_bronze.json``, and
the example ``reports/experience_profile.md``, once. Without it, it compares what it built
with the committed manifest and writes neither.

With ``--source sample`` it resolves the tables that ``siteforge pipeline --source sample``
built from the 25 committed trials, into ``data/sample_run/resolved/``, against
``data/manifests/resolution_sample.json``. That is what an image serves by itself
(ADR-019); it writes no example report. All logic lives in
``siteforge.datasets.experience``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.config import get_settings
from siteforge.datasets.contracts import read_valid_table, validate
from siteforge.datasets.experience import (
    build_resolution,
    build_site_experience,
    example_indication,
    experience_profile,
    render_profile,
    resolution_manifest,
    withdrawn_trials,
)
from siteforge.datasets.io import table_fingerprint, write_table
from siteforge.entity_resolution.annotation import frozen_inputs
from siteforge.entity_resolution.campus_aliases import load_campus_dictionary
from siteforge.entity_resolution.cluster import C0
from siteforge.entity_resolution.clustering_selection import champion_scorer
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.pipeline import TABLE_KEYS

# The evaluation's record: nothing is resolved on the cohort before it exists.
RECORD = Path("reports/er_evaluation.json")
# Where each source's tables are, the manifest that pins them, and the manifest this script
# records: the cohort's, or those of the committed sample (ADR-007, amended 2026-12-14).
SOURCES = {
    "bronze": (
        Path("data"),
        Path("data/manifests/pipeline_bronze.json"),
        Path("data/manifests/resolution_bronze.json"),
    ),
    "sample": (
        Path("data/sample_run"),
        Path("data/manifests/pipeline_sample.json"),
        Path("data/manifests/resolution_sample.json"),
    ),
}
# The record of the choice of the product's site key (phase 117).
SELECTION = "clustering_selection.json"


def main() -> None:
    """Resolve the sites, build the tables and the example, and record or check them."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--source",
        choices=sorted(SOURCES),
        default="bronze",
        help="the cohort (default) or the committed sample, which an image is built from",
    )
    parser.add_argument("--data", type=Path, help="default: data, or data/sample_run")
    parser.add_argument("--annotations", type=Path, help="default: <data>/annotations")
    parser.add_argument("--model", type=Path, default=Path("models/pair_classifier.joblib"))
    parser.add_argument("--registry", type=Path, default=Path("models/registry.json"))
    parser.add_argument("--pipeline-manifest", type=Path, help="default: the source's")
    parser.add_argument("--manifest", type=Path, help="default: the source's")
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--record", action="store_true", help="write the manifest; only once")
    args = parser.parse_args()
    data, pipeline_manifest, manifest = SOURCES[args.source]
    args.data = args.data or data
    args.pipeline_manifest = args.pipeline_manifest or pipeline_manifest
    args.manifest = args.manifest or manifest
    # The sample's tables are built beside it; the annotation stays where it is committed.
    args.annotations = args.annotations or (
        args.data / "annotations" if args.source == "bronze" else Path("data/annotations")
    )

    if not (args.reports / RECORD.name).exists() and not RECORD.exists():
        sys.exit(
            f"Refused: {args.reports / RECORD.name} not found. The sites of the cohort are "
            "resolved after the evaluation, never before (ADR-006)."
        )
    if args.record and args.manifest.exists():
        sys.exit(f"Refused: {args.manifest} exists; a record is written once (ADR-017)")
    selection = args.reports / SELECTION
    if args.record and not selection.exists():
        sys.exit(
            f"Refused: {selection} not found. The product's site key is chosen first: "
            "`scripts/select_clustering.py --record` (ADR-013)."
        )
    tables = {
        "gold/site_names": args.data / "gold" / "site_names.parquet",
        "silver/facility_rows": args.data / "silver" / "facility_rows.parquet",
        "gold/site_trials": args.data / "gold" / "site_trials.parquet",
        "gold/trial_conditions": args.data / "gold" / "trial_conditions.parquet",
        "silver/trials": args.data / "silver" / "trials.parquet",
    }
    rebuild = f"run `uv run siteforge pipeline --source {args.source}`"
    for path, remedy in (
        *((path, rebuild) for path in tables.values()),
        (args.pipeline_manifest, rebuild),
        (
            args.registry,
            "decide the promotion first: `scripts/promote_model.py --promote --record`",
        ),
    ):
        if not path.exists():
            sys.exit(f"Blocked: {path} not found; {remedy}")
    pinned = json.loads(args.pipeline_manifest.read_text(encoding="utf-8"))
    frames = {name: read_valid_table(name.split("/")[1], path) for name, path in tables.items()}
    for name, frame in frames.items():
        # The tables on disk must be those the pinned manifest describes.
        if table_fingerprint(frame, TABLE_KEYS[name]) != pinned["tables"][name]["fingerprint"]:
            sys.exit(
                f"Refused: {tables[name]} is not the table of {args.pipeline_manifest}; {rebuild}"
            )
    evaluation = next(p for p in (args.reports / RECORD.name, RECORD) if p.exists())
    try:
        champion, scorer = champion_scorer(read_record(args.registry), args.model)
        # The system is the champion the evaluation measured, on the inputs frozen with it.
        evaluated = read_record(evaluation)["runs"][-1].get("champion", {}).get("version")
        if evaluated != champion["version"]:
            raise ValueError(
                f"the registry's champion is version {champion['version']}, but the evaluation "
                f"({evaluation}) measured version {evaluated} (ADR-017)"
            )
        now = frozen_inputs(args.annotations)
        changed = [n for n, digest in champion.get("frozen_inputs", {}).items() if now[n] != digest]
        if changed:
            raise ValueError(f"{', '.join(sorted(changed))} changed since the freeze (ADR-006)")
        aliases = load_campus_dictionary(args.annotations / "campus_dictionary.csv")
        key = C0  # version 1's, for a comparison made before any key is chosen
        if selection.exists():
            chosen = read_record(selection)
            if chosen["scorer"]["version"] != champion["version"]:
                raise ValueError(
                    f"the site key was chosen with registry version "
                    f"{chosen['scorer']['version']}, not with the champion"
                )
            key = chosen["chosen"]
    except ValueError as error:
        sys.exit(f"Refused: {error}")

    resolution, sites, links = build_resolution(
        frames["gold/site_names"], frames["silver/facility_rows"], scorer, aliases, key
    )
    site_trials, trials = frames["gold/site_trials"], frames["silver/trials"]
    experience = build_site_experience(site_trials, resolution, trials)
    built = {
        "site_resolution": resolution,
        "sites": sites,
        "site_links": links,
        "site_experience": experience,
    }
    for name, frame in built.items():
        validate(name, frame)
    conditions = frames["gold/trial_conditions"]
    mesh_term = example_indication(conditions, get_settings().mesh_term)
    profile = experience_profile(experience, conditions, sites, mesh_term)
    manifest = canonical(
        resolution_manifest(
            built,
            champion,
            pinned["source"]["snapshot_id"],
            mesh_term,
            profile,
            key,
            len(withdrawn_trials(site_trials, trials)),
        )
    )
    for name, frame in built.items():
        print(f"Wrote {write_table(frame, args.data / 'resolved' / f'{name}.parquet')}")
    print(
        f"Site key {key.upper()}: "
        f"{manifest['site_keys']:,} names resolve to {manifest['sites']:,} sites; the largest "
        f"gathers {manifest['largest_site_variants']:,} spellings; "
        f"{manifest['placeholder_shaped_sites']:,} sites are placeholder-shaped."
    )
    print(f"Example indication, by rule: {mesh_term}")

    if args.record:
        print(f"Wrote {write_record(manifest, args.manifest)}")
        if args.source != "bronze":
            # The example report is the cohort's: 25 trials are a demonstration, not a profile.
            return
        report = args.reports / "experience_profile.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(
            render_profile(profile, sites, links, manifest, args.top), encoding="utf-8"
        )
        print(f"Wrote {report}; read it by eye before committing it (ADR-015)")
        return
    if not args.manifest.exists():
        print(
            f"No manifest at {args.manifest} to compare with; neither it nor a report is written."
        )
        return
    found = differences(read_record(args.manifest), manifest)
    if found:
        lines = "\n".join(f"  {line}" for line in found)
        sys.exit(f"Not reproduced; no manifest or report written:\n{lines}")
    print(f"Reproduced {args.manifest}; no manifest or report written.")


if __name__ == "__main__":
    main()
