"""The log metric, the stability index and its alert (ADR-020)."""

import json
import math
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from siteforge import monitoring as mon

ROOT = Path(__file__).resolve().parents[1]


def test_scores_fall_in_the_calibrations_ten_bins() -> None:
    assert mon.histogram([]) == [0] * 10
    # An edge belongs to the bin above it, and a score of exactly 1 to the last.
    assert mon.histogram([0.0, 0.05, 0.1, 0.35, 0.6, 0.99, 1.0]) == [2, 1, 0, 1, 0, 0, 1, 0, 0, 2]
    assert mon.BINS == 10 and len(mon.histogram([0.5])) == mon.BINS


def test_the_metric_counts_requests_pairs_and_scores() -> None:
    lines = [
        json.dumps({"event": "request", "method": "GET", "route": "/api/sites", "status": 200}),
        json.dumps({"event": "request", "method": "GET", "route": "/api/sites", "status": 422}),
        json.dumps({"event": "request", "method": "GET", "route": "/api/sites", "status": 200}),
        json.dumps({"event": "pair_scored", "status": "scored", "probability": 0.91}),
        json.dumps({"event": "pair_scored", "status": "scored", "probability": 0.12}),
        json.dumps({"event": "pair_scored", "status": "masked", "probability": None}),
        json.dumps({"event": "Started server process"}),  # another line of the process
        "not json at all",
        json.dumps(["a", "list"]),
        json.dumps({"no": "event"}),
    ]
    assert mon.log_metric(lines) == {
        "requests": {"GET /api/sites 200": 2, "GET /api/sites 422": 1},
        "pairs": {"masked": 1, "scored": 2},
        "scores": [0, 1, 0, 0, 0, 0, 0, 0, 0, 1],
        "skipped": 3,
    }


def test_the_index_is_zero_for_equal_shares_and_grows_as_they_part() -> None:
    same = [50, 30, 20]
    assert mon.stability_index(same, same) == 0.0
    assert mon.stability_index(same, [500, 300, 200]) == pytest.approx(0.0)  # shares, not counts
    # By hand: shares 0.5/0.3/0.2 against 0.2/0.3/0.5.
    by_hand = 2 * (0.5 - 0.2) * math.log(0.5 / 0.2)
    assert mon.stability_index(same, [20, 30, 50]) == pytest.approx(by_hand)
    assert mon.stability_index(same, [20, 30, 50]) == pytest.approx(
        mon.stability_index([20, 30, 50], same)
    )
    assert mon.stability_index(same, [45, 33, 22]) < mon.stability_index(same, [30, 40, 30])


def test_an_empty_bin_does_not_make_the_index_infinite() -> None:
    index = mon.stability_index([100, 0], [50, 50])
    by_hand = (0.5 - 1.0) * math.log(0.5 / 1.0) + (0.5 - mon.FLOOR) * math.log(0.5 / mon.FLOOR)
    assert math.isfinite(index) and index == pytest.approx(by_hand)
    with pytest.raises(ValueError, match="holds no score"):
        mon.stability_index([0, 0], [1, 1])
    with pytest.raises(ValueError, match="different bins"):
        mon.stability_index([1, 1], [1, 1, 1])


def test_the_alert_fires_at_the_threshold_and_above() -> None:
    assert mon.ALERT == 0.25 and mon.FLOOR == 0.0001  # fixed by ADR-020, not tuned
    assert not mon.drift_alert(0.0) and not mon.drift_alert(0.2499)
    assert mon.drift_alert(0.25) and mon.drift_alert(1.7)
    # On invented histograms: a small shift stays below, a reversal goes above.
    baseline = [400, 250, 150, 100, 100]
    assert not mon.drift_alert(mon.stability_index(baseline, [380, 260, 160, 100, 100]))
    assert mon.drift_alert(mon.stability_index(baseline, [100, 100, 150, 250, 400]))


def test_the_window_is_the_pairs_that_hold_a_new_name() -> None:
    scored = pd.DataFrame(
        {
            "left_name": ["known a", "known a", "new x", "new x"],
            "right_name": ["known b", "new x", "known b", "new y"],
            "score": [0.9, 0.2, 0.7, 0.4],
        }
    )
    window = mon.pairs_with_a_new_name(scored, {"known a", "known b"})
    assert window["score"].tolist() == [0.2, 0.7, 0.4]  # the pair of two known names is out
    assert mon.pairs_with_a_new_name(scored, {"known a", "known b", "new x", "new y"}).empty


def _sides() -> tuple[dict[str, object], dict[str, object]]:
    baseline = {
        "snapshot_id": "2026-12-09T10:00:05",
        "fingerprint": "f" * 64,
        "model_version": 2,
        "names": 2810,
        "pairs": 1000,
        "histogram": [900, 20, 10, 10, 10, 10, 10, 10, 10, 10],
    }
    current = {
        "snapshot_id": "2027-01-15T10:00:00",
        "fingerprint": "e" * 64,
        "names": 2900,
        "new_names": 120,
        "pairs": 400,
        "histogram": [100, 20, 20, 20, 20, 20, 50, 50, 50, 50],
    }
    return baseline, current


def test_the_record_says_it_is_simulated_and_holds_no_name() -> None:
    baseline, current = _sides()
    record = mon.drift_record(baseline, current)
    assert record["simulated"] is True and record["alert"] is True
    assert record["alert_threshold"] == 0.25 and record["floor"] == 0.0001 and record["bins"] == 10
    assert record["index"] == pytest.approx(
        mon.stability_index(baseline["histogram"], current["histogram"])
    )  # type: ignore[arg-type]
    assert "later extract" in record["window"]
    steady = mon.drift_record(baseline, current | {"histogram": baseline["histogram"]})
    assert steady["index"] == 0.0 and steady["alert"] is False
    report = mon.render_drift(record)
    assert "**Simulated traffic.** Nobody has used the application." in report
    assert "is not use of the service: it is a later extract of the registry" in report
    assert "120 of its 2,900 names are not in the baseline" in report
    assert "**The alert fired.**" in report and "No label is read" in report
    assert "| 0.0–0.1 | 900 | 100 |" in report and "| 0.9–1.0 | 10 | 50 |" in report
    assert "The alert did not fire." in mon.render_drift(steady)


def test_monitoring_never_opens_the_annotation() -> None:
    # ADR-006: drift compares a score with a score. Neither the module nor its script reads a label.
    for path in ("src/siteforge/monitoring.py", "scripts/check_drift.py"):
        source = (ROOT / path).read_text(encoding="utf-8")
        code = source.split('"""', 2)[2]  # the docstring may name what is not read
        assert "site_gold_standard" not in code and "annotations" not in code, path
        assert "same_site" not in code and "name_pairs" not in code, path


def test_the_metric_script_reads_a_log_file(tmp_path: Path) -> None:
    log = tmp_path / "app.log"
    log.write_text(
        json.dumps({"event": "pair_scored", "status": "scored", "probability": 0.5}) + "\n",
        encoding="utf-8",
    )
    script = ROOT / "scripts" / "log_metrics.py"
    done = subprocess.run([sys.executable, str(script), str(log)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["pairs"] == {"scored": 1}
    missing = subprocess.run(
        [sys.executable, str(script), str(tmp_path / "none.log")], capture_output=True, text=True
    )
    assert missing.returncode != 0 and "not found" in missing.stderr


def test_the_drift_script_wants_one_of_its_two_modes() -> None:
    script = ROOT / "scripts" / "check_drift.py"
    done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    assert done.returncode != 0 and "--baseline or --extract" in done.stderr


# --- the drift script on real tables (needs the cohort and the trained model) -----------------

SAMPLE = ROOT / "data" / "sample" / "studies.jsonl"
INVENTED = " Pabellon Inventado Zzqx"


def _extract(directory: Path, rename: bool) -> Path:
    """Write a later 'extract' made from the committed sample: as it is, or with new names."""
    records = [json.loads(line) for line in SAMPLE.read_text(encoding="utf-8").splitlines()]
    if rename:
        for record in records:
            module = record["protocolSection"].get("contactsLocationsModule", {})
            for location in module.get("locations", []):
                if location.get("facility"):
                    location["facility"] += INVENTED
    directory.mkdir()
    lines = "\n".join(json.dumps(record, ensure_ascii=False) for record in records)
    (directory / "studies.jsonl").write_text(lines + "\n", encoding="utf-8")
    manifest = {"snapshot_id": "2027-01-01T00:00:00"}
    (directory / "bronze.json").write_text(json.dumps(manifest), encoding="utf-8")
    return directory


def _check_drift(extract: Path, reports: Path) -> subprocess.CompletedProcess[str]:
    # Its own reports folder, with the baseline alone: nothing recorded is compared or touched.
    reports.mkdir()
    baseline = ROOT / "reports" / "drift_baseline.json"
    (reports / "drift_baseline.json").write_bytes(baseline.read_bytes())
    script = str(ROOT / "scripts" / "check_drift.py")
    return subprocess.run(
        [sys.executable, script, "--extract", str(extract), "--reports", str(reports)],
        capture_output=True,
        text=True,
    )


@pytest.mark.data
def test_an_extract_with_no_new_name_is_not_drift(tmp_path: Path) -> None:
    # Every name of the sample is in the cohort: there is no window, and so no index.
    done = _check_drift(_extract(tmp_path / "same", rename=False), tmp_path / "reports")
    assert done.returncode == 0, done.stderr
    assert "nothing to compare, and nothing written" in done.stdout
    assert sorted(path.name for path in (tmp_path / "reports").iterdir()) == ["drift_baseline.json"]


@pytest.mark.data
def test_the_drift_script_exits_with_an_error_when_the_alert_fires(tmp_path: Path) -> None:
    # Invented names that share a long ending score high against each other: scores the
    # cohort hardly ever gives. The script says so, exits with its alert code, and without
    # --record writes nothing.
    done = _check_drift(_extract(tmp_path / "renamed", rename=True), tmp_path / "reports")
    said = re.search(
        r"Simulated window: ([\d,]+) new names, ([\d,]+) pairs\. Index ([\d.]+);", done.stdout
    )
    assert said, done.stdout + done.stderr
    assert int(said[1].replace(",", "")) > 0 and float(said[3].rstrip(".")) >= mon.ALERT
    assert done.returncode == 3 and "drift alert" in done.stderr
    assert sorted(path.name for path in (tmp_path / "reports").iterdir()) == ["drift_baseline.json"]


def test_a_line_cut_short_is_skipped_not_fatal() -> None:
    lines = [
        json.dumps({"event": "request", "method": "GET"}),  # no route, no status
        json.dumps({"event": "pair_scored"}),  # no status
        json.dumps({"event": "pair_scored", "status": "scored", "probability": "high"}),
        json.dumps("a string"),
        json.dumps({"event": "request", "method": "GET", "route": "/", "status": 200}),
    ]
    metric = mon.log_metric(lines)
    assert metric["requests"] == {"GET / 200": 1} and metric["skipped"] == 4
