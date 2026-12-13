"""Score pairs of facility names with the registered model, in batch (phase 85).

Usage:
    uv run python scripts/predict_pairs.py --input pairs.csv --out predictions.csv

An example input is ``tests/fixtures/pair_requests.csv``. The input is a CSV with exactly two
columns, ``name_a`` and ``name_b``: names as the registry gives them. The output adds, for
each pair, what the model compared, a ``status``, the score ``probability`` that the two
names are one site, the decision ``same_site`` at the model's threshold, and the
``model_version`` that answered. The model is the registry's champion unless
``--model-uri`` names another version (ADR-017).

Read the score with care. It is a probability under the class balance of the annotated train
pairs, not of arbitrary pairs. A link between two names is not yet a site: links are not
transitive, and clustering decides. A sponsor placeholder such as "Research Site" states no
institution and gets no prediction (``status`` is ``masked``).

Exit codes: 0 on success; 2 when the input breaks its contract, and nothing is written; 1
when the model cannot be loaded. All logic lives in ``siteforge.entity_resolution.inference``.
"""

import argparse
import sys
from pathlib import Path

from siteforge.entity_resolution.inference import (
    DEFAULT_MODEL_URI,
    SCORED,
    InvalidRequestError,
    load_model,
    read_requests,
    score_pairs,
    validate_requests,
)

INVALID_INPUT = 2


def main() -> None:
    """Validate the input, load the model, score the pairs and write the predictions."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", type=Path, required=True, help="CSV with name_a and name_b")
    parser.add_argument("--out", type=Path, required=True, help="CSV of predictions to write")
    parser.add_argument("--model-uri", default=DEFAULT_MODEL_URI)
    parser.add_argument("--tracking-uri", default="sqlite:///mlflow.db")
    args = parser.parse_args()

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
        model, version = load_model(args.model_uri, args.tracking_uri)
    except LookupError as error:
        sys.exit(
            f"Blocked: {error}. Train and register a model first: "
            "`uv run python scripts/train_pair_classifier.py --annotation-final`."
        )
    predictions = score_pairs(requests, model, version)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(args.out, index=False, lineterminator="\n")
    counts = predictions["status"].value_counts()
    linked = int(predictions["same_site"].fillna(False).sum())
    print(
        f"Model version {version}: {len(predictions)} pairs, {int(counts[SCORED])} scored, "
        f"{linked} linked as the same site; {len(predictions) - int(counts[SCORED])} not scored."
    )
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
