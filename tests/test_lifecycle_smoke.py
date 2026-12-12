"""The model's whole cycle on synthetic pairs: train, register, promote, predict (phase 85).

CI runs this file as a named step. It drives the three scripts a person would run, in a
temporary directory with a temporary store, and uses nothing under ``data/annotations/``.
"""

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from siteforge.datasets.io import write_table
from siteforge.datasets.pairs import pairs_from_annotation
from siteforge.entity_resolution.inference import PAIR_PREDICTION, STATUSES
from siteforge.entity_resolution.records import read_record
from tests.entity_resolution.workspace import synthetic_sites, write_annotations

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "tests" / "fixtures" / "pair_requests.csv"


def _script(name: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / name), *arguments],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )  # fmt: skip


def test_train_register_promote_predict(tmp_path: Path) -> None:
    names, site_ids, sides = synthetic_sites()
    annotations = write_annotations(tmp_path / "annotations", site_ids, sides, names=names)
    pairs = write_table(pairs_from_annotation(annotations, set()), tmp_path / "name_pairs.parquet")
    fixture = tmp_path / "er_cases.json"
    fixture.write_text(json.dumps({"rows": []}), encoding="utf-8")
    store = f"sqlite:///{tmp_path / 'mlflow.db'}"
    registry = tmp_path / "models" / "registry.json"

    trained = _script(
        "train_pair_classifier.py", "--annotation-final", "--record",
        "--pairs", str(pairs), "--annotations", str(annotations), "--fixture", str(fixture),
        "--reports", str(tmp_path / "reports"), "--out", str(tmp_path / "model.joblib"),
        "--tracking-uri", store,
    )  # fmt: skip
    assert trained.returncode == 0, trained.stderr
    assert "version 1 is baseline B3; version 2 is the challenger" in trained.stdout

    promoted = _script(
        "promote_model.py", "--promote", "--record",
        "--tracking-uri", store, "--registry", str(registry),
    )  # fmt: skip
    assert promoted.returncode == 0, promoted.stderr
    snapshot = read_record(registry)
    assert snapshot["aliases"]["champion"] == 2 and snapshot["versions"][0]["role"] == "baseline"

    out = tmp_path / "predictions.csv"
    predicted = _script(
        "predict_pairs.py", "--input", str(EXAMPLE), "--out", str(out), "--tracking-uri", store
    )
    assert predicted.returncode == 0, predicted.stderr
    written = pd.read_csv(out, dtype="string", keep_default_na=False)
    assert list(written.columns) == list(PAIR_PREDICTION.columns)
    assert len(written) == 10 and set(written["status"]) <= set(STATUSES)
    assert set(written["model_version"]) == {"2"}
    scored = written[written["status"] == "scored"]
    assert scored["probability"].astype(float).between(0.0, 1.0).all()
