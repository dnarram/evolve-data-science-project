import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import pandera.errors
import pytest

from siteforge.entity_resolution import inference as inf
from siteforge.entity_resolution import registry as r
from tests.entity_resolution.workspace import registered_store

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "predict_pairs.py"
EXAMPLE = ROOT / "tests" / "fixtures" / "pair_requests.csv"


class _B3:
    """Baseline B3 behind the interface of a loaded model, counting what it is asked."""

    def __init__(self) -> None:
        self.asked: list[pd.DataFrame] = []

    def predict(self, frame: pd.DataFrame) -> pd.DataFrame:
        self.asked.append(frame)
        return r.PairModel().predict(None, frame)


def _requests(*pairs: tuple[str, str]) -> pd.DataFrame:
    return pd.DataFrame(pairs, columns=["name_a", "name_b"])


@pytest.fixture(scope="module")
def store(tmp_path_factory: pytest.TempPathFactory) -> str:
    return registered_store(tmp_path_factory.mktemp("inference"))


# --- the contracts and the scoring ------------------------------------------------------------


def test_scored_masked_and_blank_pairs() -> None:
    model = _B3()
    requests = _requests(
        ("Hospital del Mar", "Hospital del Mar ( Site 0333)"),
        ("Hospital del Mar", "Research Site"),  # a sponsor placeholder states no institution
        ("- -", "Hospital del Mar"),  # normalizes to nothing
        ("Hospital del Mar", "Hospital Universitario Virgen Macarena"),
    )
    out = inf.score_pairs(requests, model, version=7)
    assert out["status"].tolist() == ["scored", "masked", "blank", "scored"]
    assert out["probability"].isna().tolist() == [False, True, True, False]
    assert out["same_site"].tolist()[0] is True and out["same_site"].tolist()[3] is False
    assert pd.isna(out["same_site"].iloc[1]) and pd.isna(out["same_site"].iloc[2])
    assert out["name_b_normalized"].iloc[0] == "hospital del mar"
    assert out["model_version"].tolist() == [7, 7, 7, 7]
    # the model is asked once, and only about the pairs that can be scored
    assert len(model.asked) == 1 and len(model.asked[0]) == 2
    assert list(out.columns) == [
        "name_a", "name_b", "name_a_normalized", "name_b_normalized",
        "status", "probability", "same_site", "model_version",
    ]  # fmt: skip


def test_nothing_to_score_never_calls_the_model() -> None:
    model = _B3()
    out = inf.score_pairs(_requests(("Research Site", "Hospital del Mar")), model, version=1)
    assert out["status"].tolist() == ["masked"] and model.asked == []


@pytest.mark.parametrize(
    ("frame", "message"),
    [
        (pd.DataFrame({"name_a": ["x"]}), "name_b"),
        (pd.DataFrame({"name_a": ["x"], "name_b": ["y"], "city": ["z"]}), "city"),
        (_requests(("Hospital del Mar", "  ")), "must not be empty"),
        (_requests(), "holds no pair"),
    ],
)
def test_an_invalid_input_is_rejected_before_the_model_is_called(
    frame: pd.DataFrame, message: str
) -> None:
    model = _B3()
    with pytest.raises(inf.InvalidRequestError, match=message):
        inf.score_pairs(frame, model, version=1)
    assert model.asked == []


def test_a_model_that_breaks_the_output_contract_is_caught() -> None:
    class Broken:
        def predict(self, frame: pd.DataFrame) -> pd.DataFrame:
            return pd.DataFrame(
                {"probability": [1.5] * len(frame), "same_site": [True] * len(frame)}
            )

    with pytest.raises(pandera.errors.SchemaErrors):
        inf.score_pairs(_requests(("Hospital del Mar", "Hospital Clinic")), Broken(), version=1)


def test_reading_the_input(tmp_path: Path) -> None:
    assert list(inf.read_requests(EXAMPLE).columns) == ["name_a", "name_b"]
    with pytest.raises(inf.InvalidRequestError, match="not found"):
        inf.read_requests(tmp_path / "none.csv")
    (tmp_path / "empty.csv").write_text("", encoding="utf-8")
    with pytest.raises(inf.InvalidRequestError, match="not a CSV with a header row"):
        inf.read_requests(tmp_path / "empty.csv")


def test_the_module_fits_nothing() -> None:
    assert ".fit(" not in Path(inf.__file__).read_text(encoding="utf-8")


# --- the model comes from the registry ----------------------------------------------------------


def test_the_champion_answers_the_example_input(store: str) -> None:
    model, version = inf.load_model(inf.DEFAULT_MODEL_URI, store)
    assert version == r.aliases(store)["champion"] == 2
    out = inf.score_pairs(inf.read_requests(EXAMPLE), model, version)
    assert len(out) == 10 and (out["model_version"] == 2).all()
    placeholder = out[out["name_b"] == "Research Site"].iloc[0]
    assert placeholder["status"] == "masked" and pd.isna(placeholder["probability"])
    assert (out["status"] == "scored").sum() == 9
    assert out.loc[out["status"] == "scored", "probability"].between(0, 1).all()


def test_a_version_can_be_named(store: str) -> None:
    model, version = inf.load_model(f"models:/{r.MODEL_NAME}/1", store)
    assert version == 1
    out = inf.score_pairs(_requests(("Hospital del Mar", "Hospital del Mar")), model, version)
    assert out["probability"].iloc[0] == 1.0  # baseline B3: identical names


@pytest.mark.parametrize(
    "uri",
    [
        "runs:/abc/model",
        f"models:/{r.MODEL_NAME}",
        f"models:/{r.MODEL_NAME}@nobody",
        "models:/other@champion",
    ],
)
def test_a_model_that_cannot_be_loaded_says_why(store: str, uri: str) -> None:
    with pytest.raises(LookupError):
        inf.load_model(uri, store)


def test_no_store_is_created_by_asking_for_a_model(tmp_path: Path) -> None:
    with pytest.raises(LookupError, match="no model store"):
        inf.load_model(inf.DEFAULT_MODEL_URI, f"sqlite:///{tmp_path / 'none.db'}")
    assert not (tmp_path / "none.db").exists()


# --- the script -------------------------------------------------------------------------------


def _run(store: str, source: Path, out: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--input", str(source), "--out", str(out),
         "--tracking-uri", store, *extra],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )  # fmt: skip


def test_the_script_scores_the_example_input(store: str, tmp_path: Path) -> None:
    out = tmp_path / "nested" / "predictions.csv"
    result = _run(store, EXAMPLE, out)
    assert result.returncode == 0, result.stderr
    assert "Model version 2: 10 pairs, 9 scored" in result.stdout
    written: Any = pd.read_csv(out, dtype="string", keep_default_na=False)
    assert len(written) == 10 and set(written["status"]) == {"scored", "masked"}
    assert written.loc[written["status"] == "masked", "probability"].tolist() == [""]
    assert set(written["model_version"]) == {"2"}
    assert set(written["same_site"]) <= {"True", "False", ""}


def test_the_script_writes_no_cell_a_spreadsheet_would_run(store: str, tmp_path: Path) -> None:
    source, out = tmp_path / "pairs.csv", tmp_path / "predictions.csv"
    source.write_text(
        'name_a,name_b\n"=HYPERLINK(""http://x"",""a"")",Hospital del Mar\n'
        "@SUM(1+1),+cmd\nHospital del Mar,Hospital Clinic\n",
        encoding="utf-8",
    )
    result = _run(store, source, out)
    assert result.returncode == 0, result.stderr
    written: Any = pd.read_csv(out, dtype="string", keep_default_na=False)
    assert list(written["name_a"]) == [
        '\'=HYPERLINK("http://x","a")',
        "'@SUM(1+1)",
        "Hospital del Mar",
    ]
    assert list(written["name_b"]) == ["Hospital del Mar", "'+cmd", "Hospital Clinic"]
    cells = written[["name_a", "name_b", "name_a_normalized", "name_b_normalized"]]
    assert not any(str(cell).startswith(("=", "+", "-", "@")) for cell in cells.to_numpy().ravel())


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("name_a\nHospital del Mar\n", "name_b"),
        ("name_a,name_b,city\nHospital del Mar,Hospital Clinic,Barcelona\n", "city"),
        ("name_a,name_b\nHospital del Mar,\n", "must not be empty"),
        ("name_a,name_b\n", "holds no pair"),
        ("", "not a CSV"),
    ],
)
def test_the_script_rejects_an_invalid_input_and_writes_nothing(
    store: str, tmp_path: Path, content: str, message: str
) -> None:
    source, out = tmp_path / "in.csv", tmp_path / "out.csv"
    source.write_text(content, encoding="utf-8")
    result = _run(store, source, out)
    assert result.returncode == 2 and message in result.stderr
    assert "nothing written" in result.stderr and not out.exists()


def test_a_file_that_is_not_utf8_is_an_invalid_input(store: str, tmp_path: Path) -> None:
    source, out = tmp_path / "in.csv", tmp_path / "out.csv"
    source.write_bytes("name_a,name_b\nClínica del Mar,Hospital del Mar\n".encode("latin-1"))
    result = _run(store, source, out)
    assert result.returncode == 2 and "not UTF-8" in result.stderr
    assert "nothing written" in result.stderr and not out.exists()


def test_the_script_says_how_to_get_a_model(tmp_path: Path) -> None:
    out = tmp_path / "out.csv"
    result = _run(f"sqlite:///{tmp_path / 'none.db'}", EXAMPLE, out)
    assert result.returncode == 1 and "train_pair_classifier.py" in result.stderr
    assert not out.exists() and not (tmp_path / "none.db").exists()


def test_the_normalization_and_the_masking_can_be_a_versions_own() -> None:
    model = _B3()
    requests = _requests(("Hospital del Mar", "Hospital Norte"), ("Hospital del Mar", "Grupo X"))
    out = inf.score_pairs(
        requests,
        model,
        version=3,
        normalize=lambda name: name.upper(),
        masked=lambda name: name.startswith("Grupo"),
    )
    assert out["name_a_normalized"].iloc[0] == "HOSPITAL DEL MAR"
    assert out["status"].tolist() == ["scored", "masked"]
