"""Score pairs of facility names with the registered model, in batch (phase 85).

Usage:
    uv run python scripts/predict_pairs.py --input pairs.csv --out predictions.csv
    uv run python scripts/predict_pairs.py --version 3 --input pairs.csv --out predictions.csv

An example input is ``tests/fixtures/pair_requests.csv``. The input is a CSV with exactly two
columns, ``name_a`` and ``name_b``: names as the registry gives them. The output adds, for
each pair, what the model compared, a ``status``, the score ``probability`` that the two
names are one site, the decision ``same_site`` at the model's threshold, and the
``model_version`` that answered. The model is the registry's champion unless
``--model-uri`` names another version (ADR-017).

Read the score with care. It is a probability under the class balance of the annotated train
pairs, not of arbitrary pairs. A link between two names is not yet a site: links are not
transitive, and clustering decides. A sponsor placeholder such as "Research Site" states no
institution and gets no prediction (``status`` is ``masked``). A name that starts as a
spreadsheet formula does is written with a leading apostrophe, as the web download writes it.

With ``--version 3`` the model is version 3's champion, from version 3's own store,
``mlflow_v3.db`` (ADR-017, amended 2026-12-17); the names are normalized and masked with version
3's rules and lists. The default stays version 2's store and rules (phase 335).

Exit codes: 0 on success; 2 when the input breaks its contract, and nothing is written; 1
when the model cannot be loaded. All logic lives in ``siteforge.entity_resolution.inference``.
"""

import argparse
import sys
from pathlib import Path

from siteforge.api.pages import formula_guard
from siteforge.datasets.masked_v3 import name_status_v3, patterns_v3, read_pattern_files
from siteforge.entity_resolution.inference import (
    DEFAULT_MODEL_URI,
    SCORED,
    InvalidRequestError,
    load_model,
    read_requests,
    score_pairs,
    validate_requests,
)
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3
from siteforge.test_sample import name_digest, read_digests

INVALID_INPUT = 2
ROOT = Path(__file__).resolve().parents[1]
CURATION = ROOT / "data" / "curation"
# Each version's store, when --tracking-uri does not name one.
STORES = {2: "sqlite:///mlflow.db", 3: "sqlite:///mlflow_v3.db"}
# The columns of the output that hold text typed by others.
TEXT_COLUMNS = ("name_a", "name_b", "name_a_normalized", "name_b_normalized")


def main() -> None:
    """Validate the input, load the model, score the pairs and write the predictions."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", type=Path, required=True, help="CSV with name_a and name_b")
    parser.add_argument("--out", type=Path, required=True, help="CSV of predictions to write")
    parser.add_argument("--model-uri", default=DEFAULT_MODEL_URI)
    parser.add_argument("--tracking-uri", help="default: the version's own store")
    parser.add_argument("--version", type=int, choices=(2, 3), default=2, help="the version")
    args = parser.parse_args()
    tracking_uri = args.tracking_uri or STORES[args.version]

    try:
        # The input is checked before the model is loaded: a bad file costs nothing.
        requests = validate_requests(read_requests(args.input))
    except InvalidRequestError as error:
        print(f"Invalid input, nothing written: {error}", file=sys.stderr)
        sys.exit(INVALID_INPUT)
    except UnicodeDecodeError:
        print("Invalid input, nothing written: the file is not UTF-8 text", file=sys.stderr)
        sys.exit(INVALID_INPUT)
    try:
        model, version = load_model(args.model_uri, tracking_uri)
    except LookupError as error:
        sys.exit(
            f"Blocked: {error}. Train and register a model first: "
            "`uv run python scripts/train_pair_classifier.py --annotation-final`."
        )
    if args.version == 3:
        patterns = patterns_v3(
            read_pattern_files(
                [
                    CURATION / "placeholder_patterns_v3.csv",
                    CURATION / "placeholder_patterns_v3_draw.csv",
                ]
            )
        )
        persons = read_digests(CURATION / "person_names_v3.csv")
        predictions = score_pairs(
            requests,
            model,
            version,
            normalize_name_v3,
            lambda name: name_status_v3(name, patterns) == "masked" or name_digest(name) in persons,
        )
    else:
        predictions = score_pairs(requests, model, version)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    written = predictions.assign(
        **{column: predictions[column].map(formula_guard) for column in TEXT_COLUMNS}
    )
    written.to_csv(args.out, index=False, lineterminator="\n")
    counts = predictions["status"].value_counts()
    linked = int(predictions["same_site"].fillna(False).sum())
    print(
        f"Model version {version}: {len(predictions)} pairs, {int(counts[SCORED])} scored, "
        f"{linked} linked as the same site; {len(predictions) - int(counts[SCORED])} not scored."
    )
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
