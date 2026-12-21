"""The documents a reader follows: their links resolve and their figures agree (phase 108)."""

import csv
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPANISH = ROOT / "docs" / "entregas" / "02_datos_y_preparacion.md"
ENGLISH = ROOT / "docs" / "en" / "02_data_and_preparation.md"
SPANISH_3 = ROOT / "docs" / "entregas" / "03_machine_learning.md"
ENGLISH_3 = ROOT / "docs" / "en" / "03_machine_learning.md"
SPANISH_4 = ROOT / "docs" / "entregas" / "04_diseno_frontal_ux.md"
ENGLISH_4 = ROOT / "docs" / "en" / "04_frontend_design_ux.md"
SPANISH_5 = ROOT / "docs" / "entregas" / "05_proyecto_final.md"
ENGLISH_5 = ROOT / "docs" / "en" / "05_final_project.md"
MODEL_CARD = ROOT / "docs" / "model_card.md"
LINKED_DOCUMENTS = (
    ROOT / "README.md",
    ROOT / "data" / "README.md",
    ROOT / "docs" / "data" / "data_dictionary.md",
    SPANISH,
    ENGLISH,
    SPANISH_3,
    ENGLISH_3,
    SPANISH_4,
    ENGLISH_4,
    SPANISH_5,
    ENGLISH_5,
    MODEL_CARD,
)
SECTIONS = (
    "## 1. Qué datos necesita el producto",
    "## 2. Fuentes reales y viabilidad",
    "## 3. Uso, privacidad y datos personales",
    "## 4. Del dato bruto al dato utilizable",
    "## 5. Riesgos y limitaciones",
)
# The brief of Deliverable 3 fixes its five headings word for word (phase 115).
SECTIONS_3 = (
    "## 1. Qué problema resuelve el modelo",
    "## 2. Datos de entrada y salida",
    "## 3. Baseline y selección de modelos",
    "## 4. Validación y evaluación",
    "## 5. Decisión y uso en el producto",
)
# The brief of Deliverable 4 fixes its five headings word for word (phase 125).
SECTIONS_4 = (
    "## 1. Utilidad y valor del producto",
    "## 2. Flujo de usuario",
    "## 3. Diseño del frontal",
    "## 4. Experiencia de usuario",
    "## 5. Continuidad hacia el MVP final",
)
# No brief fixes the final document's headings: phase 190 proposes them and the author
# decides. They are a draft's until then.
SECTIONS_5 = (
    "## 1. Qué hace el MVP y para quién",
    "## 2. Cómo está construido y qué mide",
    "## 3. Cómo ejecutarlo y qué probar",
    "## 4. Qué cambió desde la Entrega 4",
    "## 5. La rúbrica MLOps, con su evidencia",
    "## 6. Límites y trabajo futuro",
)
# Each deliverable: its graded Spanish file, its English version and its five headings.
DELIVERABLES = {
    "2": (SPANISH, ENGLISH, SECTIONS),
    "3": (SPANISH_3, ENGLISH_3, SECTIONS_3),
    "4": (SPANISH_4, ENGLISH_4, SECTIONS_4),
    "5": (SPANISH_5, ENGLISH_5, SECTIONS_5),
}
_LINK = re.compile(r"\]\(([^)\s]+)\)")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def _relative_targets(document: Path) -> list[str]:
    targets = _LINK.findall(document.read_text(encoding="utf-8"))
    return [t.split("#")[0] for t in targets if not t.startswith(("http://", "https://", "#"))]


@pytest.mark.parametrize("document", LINKED_DOCUMENTS, ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_resolve(document: Path) -> None:
    missing = [t for t in _relative_targets(document) if not (document.parent / t).exists()]
    assert missing == []


def _numbers(document: Path, thousands: str, decimal: str) -> Counter[str]:
    """Return the numbers a reader sees, in one format: no thousands mark, a decimal point."""
    visible = _LINK.sub("]", document.read_text(encoding="utf-8"))
    group = re.compile(rf"{re.escape(thousands)}(?=\d{{3}}(?!\d))")
    return Counter(group.sub("", token).replace(decimal, ".") for token in _NUMBER.findall(visible))


@pytest.mark.parametrize("number", sorted(DELIVERABLES))
def test_both_versions_of_a_deliverable_hold_the_same_numbers(number: str) -> None:
    graded, translation, _ = DELIVERABLES[number]
    spanish = _numbers(graded, thousands=".", decimal=",")
    english = _numbers(translation, thousands=",", decimal=".")
    assert spanish - english == Counter(), "only in the Spanish version"
    assert english - spanish == Counter(), "only in the English version"


def test_number_formats_are_read_as_the_same_value() -> None:
    assert re.sub(r"\.(?=\d{3}(?!\d))", "", "21.511") == "21511"
    assert "24,7".replace(",", ".") == "24.7"
    assert re.sub(r"\.(?=\d{3}(?!\d))", "", "2.0.5") == "2.0.5"


@pytest.mark.parametrize("number", sorted(DELIVERABLES))
def test_a_deliverable_has_its_five_sections_in_order(number: str) -> None:
    graded, _, sections = DELIVERABLES[number]
    headings = [
        line
        for line in graded.read_text(encoding="utf-8").splitlines()
        if re.match(r"## \d\. ", line)
    ]
    assert headings == list(sections)


def test_section_5_has_three_to_five_lines() -> None:
    text = SPANISH.read_text(encoding="utf-8")
    section = text.split(SECTIONS[-1])[1].split("\n---\n")[0]
    lines = [line for line in section.splitlines() if line.strip()]
    assert 3 <= len(lines) <= 5


@pytest.mark.parametrize("number", sorted(DELIVERABLES))
def test_the_english_version_points_to_the_graded_document(number: str) -> None:
    graded, translation, _ = DELIVERABLES[number]
    text = translation.read_text(encoding="utf-8")
    assert f"(../entregas/{graded.name})" in text
    assert "The Spanish file is the graded deliverable" in text


# --- every figure comes from a generated, committed source -------------------------------

REPORT = ROOT / "reports" / "eda_data_quality.md"
# Deliverable 2 is submitted and immutable, so its figures are read from the manifests as
# they stood at its tag, not from the live ones, which change as the annotation advances
# (ADR-007). Each copy is pinned by its SHA-256.
DELIVERABLE_2_MANIFESTS = ROOT / "data" / "manifests" / "entrega-02"
# These are content digests, not credentials: the comments tell the secret scan so.
MANIFESTS = {
    # pragma: allowlist nextline secret
    "bronze.json": "e2c57d5294f3ab43120561b245c3745916faff7943a92e3fbc55db1599d3ef68",
    # pragma: allowlist nextline secret
    "sample.json": "1a6e35c030476aca0059c98826b905c7ca7039ab7e04d5edb2181999153edcb2",
    # pragma: allowlist nextline secret
    "pipeline_bronze.json": "bf52c7f4e357054899872b87936cc6547046f70eb5035f644e8f695f26f4b701",
}
# Numbers that no generated source holds, each with where it is recorded.
RECORDED_ELSEWHERE = {
    "2023",  # the date of the registry's terms of use (ADR-014)
    "476",  # the size of the annotation sample (ADR-006); the manifest splits it by status
    "1.0.0",  # the package's version, in pyproject.toml, and the release tag that names it
}


def _leaves(node: object) -> list[object]:
    if isinstance(node, dict):
        return [leaf for value in node.values() for leaf in _leaves(value)]
    if isinstance(node, list):
        return [leaf for value in node for leaf in _leaves(value)]
    return [node]


def _generated_figures() -> set[str]:
    figures = set(_numbers(REPORT, thousands=",", decimal="."))
    for name in MANIFESTS:
        manifest = json.loads((DELIVERABLE_2_MANIFESTS / name).read_text(encoding="utf-8"))
        for leaf in _leaves(manifest):
            if isinstance(leaf, bool):
                continue
            if isinstance(leaf, int):
                figures.add(str(leaf))
            elif isinstance(leaf, float):
                figures.add(f"{leaf * 100:.1f}")  # a share, quoted as a percentage
    return figures


@pytest.mark.parametrize(("name", "digest"), sorted(MANIFESTS.items()))
def test_the_manifests_of_deliverable_2_are_those_of_its_tag(name: str, digest: str) -> None:
    content = (DELIVERABLE_2_MANIFESTS / name).read_bytes()
    assert hashlib.sha256(content).hexdigest() == digest


def test_every_figure_of_deliverable_2_is_in_a_generated_source() -> None:
    generated = _generated_figures()
    quoted = _numbers(SPANISH, thousands=".", decimal=",")
    figures = {n for n in quoted if "." in n or int(n) > 100}
    assert figures - generated - RECORDED_ELSEWHERE == set()


# --- Deliverable 3 -----------------------------------------------------------------------------

NOTEBOOK_02 = ROOT / "notebooks" / "02_pair_classifier.ipynb"
# What scores the test side: only the single evaluation may call them (ADR-006, phase 115).
TEST_SIDE_SCORING = ("held_out_pairs", "predict_systems", "evaluation_record")


def test_notebook_02_never_scores_the_test_side() -> None:
    text = NOTEBOOK_02.read_text(encoding="utf-8")
    assert not [name for name in TEST_SIDE_SCORING if name in text]
    # Its code neither imports the evaluation nor selects test-side rows by hand.
    cells = json.loads(text)["cells"]
    code = "\n".join("".join(c["source"]) for c in cells if c["cell_type"] == "code")
    assert "entity_resolution.evaluate" not in code
    assert not re.search(r"[\"']test[\"']", code)
    # It reads the test side's figures from the record instead, as it stood at the tag.
    assert "reports/entrega-03/er_evaluation.json" in text


def _words(document: Path) -> int:
    """Count words as Deliverable 2 did: tokens holding a letter or a digit, tables included."""
    return sum(
        1 for token in document.read_text(encoding="utf-8").split() if re.search(r"\w", token)
    )


def test_deliverable_3_keeps_to_2000_words() -> None:
    assert _words(SPANISH_3) <= 2000
    assert _words(SPANISH) == 2000  # the count that Deliverable 2 was held to


# Deliverable 3 is submitted and immutable, so its figures are read from the records as they
# stood at its tag: byte-identical copies under entrega-03/, each pinned by its SHA-256. A
# later version may record the live ones again (ADR-007, amended 2026-12-13; phase 116).
# These are content digests, not credentials: the comments tell the secret scan so.
FROZEN_3 = {
    "reports/entrega-03": {
        # pragma: allowlist nextline secret
        "model_selection.json": "72186dd29e4f1b1a4764774ce29972d26747429bd548d3f689da3fb5bb76a585",  # noqa: E501
        # pragma: allowlist nextline secret
        "model_selection.md": "f4305a20e6b6879ae48abcda35f1172aa71d02a6bb3336fdd221314635a971d6",  # noqa: E501
        # pragma: allowlist nextline secret
        "training.json": "7a366f2f6b74df6fde5652a347a9527c442299a34b45363332db504976157ec3",  # noqa: E501
        # pragma: allowlist nextline secret
        "training.md": "d698faa6ba7f4fe6cf985f201c19b5688767f848d3a1b520aeea4610fdc4d063",  # noqa: E501
        # pragma: allowlist nextline secret
        "er_evaluation.json": "8337a0f61f7944ff4cd45c131cc89e9d3a3ae701fe0873f43b1677a871020950",  # noqa: E501
        # pragma: allowlist nextline secret
        "er_evaluation.md": "80acf9f6ba41dbe8a9227f500087ebe6f4713ee435ddb5e9576dbc8dceb66551",  # noqa: E501
        # pragma: allowlist nextline secret
        "experience_profile.md": "cea3fa370d6c3fa1febcdb152fc7b82e91ce0cc21608568256edb41b440eb881",  # noqa: E501
    },
    "models/entrega-03": {
        # pragma: allowlist nextline secret
        "registry.json": "d995f5d2992a2cb51000cdeea9d2a21cf5f550fd378381d08c00780980c6cef2",  # noqa: E501
    },
    "data/manifests/entrega-03": {
        # pragma: allowlist nextline secret
        "bronze.json": "e2c57d5294f3ab43120561b245c3745916faff7943a92e3fbc55db1599d3ef68",  # noqa: E501
        # pragma: allowlist nextline secret
        "pipeline_bronze.json": "e254be9eb094bff4d667ba861cc3669d2ed6d5c83a8239ffce2e61ca390c849a",  # noqa: E501
        # pragma: allowlist nextline secret
        "resolution_bronze.json": "cc558bd6abf7c898471d4ccda3a39286fa99a2ac3dc728e4de9e0276b4059323",  # noqa: E501
    },
}
FROZEN_FILES = {
    f"{folder}/{name}": digest
    for folder, files in FROZEN_3.items()
    for name, digest in files.items()
}
# The records Deliverable 3 and the model card may quote (phase 115), and their Markdown
# renderings, which hold a few counts the JSON keeps as lists.
RECORDS_3 = tuple(
    ROOT / path
    for path in FROZEN_FILES
    if path.endswith(".json") and Path(path).name != "bronze.json"
)
RENDERED_3 = tuple(ROOT / path for path in FROZEN_FILES if path.endswith(".md"))


@pytest.mark.parametrize(("path", "digest"), sorted(FROZEN_FILES.items()))
def test_the_records_of_deliverable_3_are_those_of_its_tag(path: str, digest: str) -> None:
    assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest


def _record_figures() -> set[str]:
    """Return every figure of the records, in each form a document may quote it."""
    figures: set[str] = set()
    for path in RENDERED_3:
        figures |= set(_numbers(path, thousands=",", decimal="."))
    for path in RECORDS_3:
        for leaf in _leaves(json.loads(path.read_text(encoding="utf-8"))):
            if isinstance(leaf, bool) or leaf is None:
                continue
            if isinstance(leaf, int):
                figures.add(str(leaf))
            elif isinstance(leaf, float):
                # as recorded; a metric to three decimals; a threshold to two; a percentage
                figures |= {str(abs(leaf)), f"{abs(leaf):.3f}", f"{abs(leaf):.2f}"}
                figures.add(f"{leaf * 100:.1f}")
    return figures


@pytest.mark.parametrize(
    ("document", "thousands", "decimal"),
    [(SPANISH_3, ".", ","), (ENGLISH_3, ",", "."), (MODEL_CARD, ",", ".")],
    ids=["spanish", "english", "model_card"],
)
def test_every_figure_of_deliverable_3_is_in_a_committed_record(
    document: Path, thousands: str, decimal: str
) -> None:
    quoted = _numbers(document, thousands=thousands, decimal=decimal)
    figures = {n for n in quoted if "." in n or int(n) > 100}
    # The model card is a live document: it may also quote version 2's records (phase 119).
    live = _live_figures() | CITED_SOURCES if document == MODEL_CARD else set()
    assert figures - _record_figures() - live - RECORDED_ELSEWHERE == set()


# Version 2's records: the choice of the site key, its post-evaluation analysis, and the
# resolution under it. Version 3's: its extract, its cohort, its provinces and campus rules,
# its test sample and labels, the choice, the registry, the single evaluation and the head of
# the lists (phase 335). They are live, not frozen, until a deliverable quotes them.
RECORDS_LIVE = tuple(
    ROOT / path
    for path in (
        "reports/clustering_selection.json",
        "reports/er_post_evaluation.json",
        "data/manifests/resolution_bronze.json",
        "reports/drift.json",
        "reports/baseline_clustering.json",
        "data/manifests/v3/bronze.json",
        "data/manifests/v3/pipeline_sample.json",
        "data/manifests/v3/resolution_sample.json",
        "reports/v3/cohort.json",
        "reports/v3/province.json",
        "reports/v3/campus_rules.json",
        "reports/test_v3_draw.json",
        "reports/test_v3_labels.json",
        "reports/test_v3_review.json",
        "reports/version_3_selection.json",
        "models/v3/registry.json",
        "reports/er_evaluation_v3.json",
        "reports/head_of_lists.json",
        "data/manifests/v3/pipeline_bronze.json",
        "data/manifests/v3/resolution_bronze.json",
        "reports/v3/drift_baseline.json",
    )
)
# Numbers of the sources the live documents cite for the list's intended use (phase 335).
CITED_SOURCES = {
    "536",  # Regulation (EU) No 536/2014
    "2014",  # the regulation's year
    "3.7.1",  # the section of ICH E6(R3) on the selection of investigators
}


def _live_figures() -> set[str]:
    """Return every figure of version 2's records, in each form a document may quote it."""
    figures: set[str] = set()
    for path in RECORDS_LIVE:
        if path.with_suffix(".md").exists():  # the manifest has no rendering
            figures |= set(_numbers(path.with_suffix(".md"), thousands=",", decimal="."))
        for leaf in _leaves(json.loads(path.read_text(encoding="utf-8"))):
            if isinstance(leaf, bool) or leaf is None:
                continue
            if isinstance(leaf, int):
                figures.add(str(leaf))
            elif isinstance(leaf, float):
                figures |= {str(abs(leaf)), f"{abs(leaf):.3f}", f"{abs(leaf):.2f}"}
                figures.add(f"{leaf * 100:.1f}")
    return figures


# --- the author's error review (phase 92) ------------------------------------------------------

ERROR_REVIEW = ROOT / "data" / "annotations" / "error_review.csv"
# Phase 92's closed list, fixed before any error existed.
CATEGORIES = (
    "abbreviation",
    "language",
    "campus",
    "appended",
    "generic",
    "same_group",
    "typo",
    "doubtful_label",
    "other",
)
KINDS = {"false_merge": "false_merges", "missed_merge": "missed_merges"}


def _review() -> list[dict[str, str]]:
    """Read the review as the author saved it: UTF-8, commas or semicolons."""
    text = ERROR_REVIEW.read_text(encoding="utf-8-sig")
    dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;")
    return list(csv.DictReader(io.StringIO(text), dialect=dialect))


def test_the_review_holds_the_errors_of_the_record_in_order() -> None:
    run = json.loads((ROOT / "reports" / "er_evaluation.json").read_text(encoding="utf-8"))
    errors = run["runs"][0]["errors"]
    expected = [
        (kind, str(rank), pair["name_a"], pair["name_b"], pair["pair_stratum"])
        for kind, key in KINDS.items()
        for rank, pair in enumerate(errors[key], start=1)
    ]
    found = [(r["kind"], r["rank"], r["name_a"], r["name_b"], r["pair_stratum"]) for r in _review()]
    assert found == expected


def test_every_error_has_one_category_of_the_closed_list() -> None:
    rows = _review()
    assert [r["rank"] for r in rows if r["category"].strip() not in CATEGORIES] == []
    assert [
        r["rank"] for r in rows if r["category"].strip() == "other" and not r["reason"].strip()
    ] == []


def _category_counts(document: Path) -> dict[str, tuple[int, int]]:
    """Read the deliverable's table of categories: false merges, then missed merges."""
    row = re.compile(r"^\| `(\w+)` \| (\d+) \| (\d+) \|$")
    found = (row.match(line) for line in document.read_text(encoding="utf-8").splitlines())
    return {m[1]: (int(m[2]), int(m[3])) for m in found if m and m[1] in CATEGORIES}


@pytest.mark.parametrize("document", [SPANISH_3, ENGLISH_3], ids=["spanish", "english"])
def test_deliverable_3_quotes_the_review_as_saved(document: Path) -> None:
    counted = Counter((r["category"].strip(), r["kind"]) for r in _review())
    expected = {
        category: (counted[(category, "false_merge")], counted[(category, "missed_merge")])
        for category in CATEGORIES
        if counted[(category, "false_merge")] or counted[(category, "missed_merge")]
    }
    assert _category_counts(document) == expected


# --- Deliverable 4 -----------------------------------------------------------------------------

MOCKUP_IMAGES = ROOT / "docs" / "entregas" / "img"
# Deliverable 4 is tagged, so what it quotes and shows is pinned as Deliverable 3's records
# are: byte-identical copies of its records under entrega-04/, and the mockup's pages and
# captures where they are, each with its SHA-256 at the tag (ADR-007). The live records may
# be written again by a later version; these may not change.
# These are content digests, not credentials: the comments tell the secret scan so.
FROZEN_4 = {
    "reports/entrega-04": {
        # pragma: allowlist nextline secret
        "clustering_selection.json": "c4e5505a71d9286c92d47e401596ffd64548d15b84b74c7d3d9310a902653eeb",  # noqa: E501
        # pragma: allowlist nextline secret
        "clustering_selection.md": "5ca0e163d7805578815f4f2b95b2b6b38d8fe6b1f3e1b227cae4f355d45f3c94",  # noqa: E501
        # pragma: allowlist nextline secret
        "er_post_evaluation.json": "7840842e2661cdc209b37d9d6618a3a12eda9a03d048ce3b745f2c82bca310b5",  # noqa: E501
        # pragma: allowlist nextline secret
        "er_post_evaluation.md": "ba12d77aee996b4187166465a2571855dfdbbaff362e425b3638e5a604d934df",  # noqa: E501
        # pragma: allowlist nextline secret
        "experience_profile.md": "6673172d2992caf0ac85e36edc572e3489a9a50fcc17e932f6db1fc3ba626b59",  # noqa: E501
        # pragma: allowlist nextline secret
        "mockup_data.json": "088fc4976b174ebf65655c54b5ff4324116a50cf10c65d367ae24d636684c4a3",  # noqa: E501
    },
    "data/manifests/entrega-04": {
        # pragma: allowlist nextline secret
        "pipeline_bronze.json": "d41a6d8f454f40cab7e4b9668bc9896abcce67da7a94b30c4dd76561562c00b1",  # noqa: E501
        # pragma: allowlist nextline secret
        "resolution_bronze.json": "fe67d09b0a34e27647445b141fbd4f6ce20eeaa2239230ebda184a2100a915f8",  # noqa: E501
    },
    "docs/mockup": {
        # pragma: allowlist nextline secret
        "centro.html": "164086e3f9ad8ac93fdb25739d7181dfb6603782535cf8a642b17f63a480e383",  # noqa: E501
        # pragma: allowlist nextline secret
        "index.html": "88e3bba3d2c2a447d2937bbf88e01e113966b631883b918115e626d2904b2d9f",  # noqa: E501
        # pragma: allowlist nextline secret
        "indicacion-desconocida.html": "84c2f5ac2cd65f410ed3450b589d946dabdd74194a6ac2770b4791296627229c",  # noqa: E501
        # pragma: allowlist nextline secret
        "preseleccion.csv": "25a5d291bd2c1a2e86a2be7560289ae4ad7472d0275ce8043096b9d2850c9a6c",  # noqa: E501
        # pragma: allowlist nextline secret
        "resultados.html": "2f4eeb6ae5e3f108e25c98f44b13c010eb92492f4ff87c30a00adf82abafde5a",  # noqa: E501
        # pragma: allowlist nextline secret
        "sin-resultados.html": "b33f06386e71337342555562257c5fca62451488e46c5ffd5ac1f20433cd579c",  # noqa: E501
        # pragma: allowlist nextline secret
        "siteforge.css": "96b3e2cb7892e5acc97a2e15244bff2b1bdc5ad44846c61d6f30af2caf03f8e2",  # noqa: E501
    },
    "docs/entregas/img": {
        # pragma: allowlist nextline secret
        "04_capturas.json": "7e2e82f3887d2c7243650b9044551cc2ea2afe3e9e65cb08f17e30d451625a6f",  # noqa: E501
        # pragma: allowlist nextline secret
        "04_detalle_de_centro.png": "4b5dc1e5ebbcb54b1916b8e85159c9809fae606585e4805709afc7e75a1492e6",  # noqa: E501
        # pragma: allowlist nextline secret
        "04_indicacion_desconocida.png": "ee494a7327092ba394402b205004e79d1dc4e57b823715d74740770bf3e196e2",  # noqa: E501
        # pragma: allowlist nextline secret
        "04_inicio.png": "7f1da81eb1fb5f6f251b68854c69b662ae0b1db3982ad59af7e8f6e06dd576fa",  # noqa: E501
        # pragma: allowlist nextline secret
        "04_pantalla_principal.png": "4c3006819574b21dbe0b1253c0a4a3114d12e675f4365ef61af4043fbe27106f",  # noqa: E501
        # pragma: allowlist nextline secret
        "04_sin_resultados.png": "06f62e1c2b3759c2c6ec60c9fa312249ef680b965c2dda8a185bff660781c764",  # noqa: E501
    },
}
FROZEN_4_FILES = {
    f"{folder}/{name}": digest
    for folder, files in FROZEN_4.items()
    for name, digest in files.items()
}
RECORDS_4 = tuple(
    ROOT / path for path in FROZEN_4_FILES if "/entrega-04/" in path and path.endswith(".json")
)


@pytest.mark.parametrize(("path", "digest"), sorted(FROZEN_4_FILES.items()))
def test_what_deliverable_4_quotes_and_shows_is_that_of_its_tag(path: str, digest: str) -> None:
    assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest


def _frozen_4_figures() -> set[str]:
    """Return every figure of Deliverable 4's frozen records, in each form it may be quoted."""
    figures: set[str] = set()
    for path in RECORDS_4:
        if path.with_suffix(".md").exists():
            figures |= set(_numbers(path.with_suffix(".md"), thousands=",", decimal="."))
        for leaf in _leaves(json.loads(path.read_text(encoding="utf-8"))):
            if isinstance(leaf, bool) or leaf is None:
                continue
            if isinstance(leaf, int):
                figures.add(str(leaf))
            elif isinstance(leaf, float):
                figures |= {str(abs(leaf)), f"{abs(leaf):.3f}", f"{abs(leaf):.2f}"}
                figures.add(f"{leaf * 100:.1f}")
    return figures


def test_deliverable_4_keeps_to_2000_words() -> None:
    assert _words(SPANISH_4) <= 2000


@pytest.mark.parametrize(
    ("document", "thousands", "decimal"),
    [(SPANISH_4, ".", ","), (ENGLISH_4, ",", ".")],
    ids=["spanish", "english"],
)
def test_every_figure_of_deliverable_4_is_in_a_committed_record(
    document: Path, thousands: str, decimal: str
) -> None:
    # Its sources, as they stood at its tag: the mockup's record, version 2's records and
    # the manifests; and, for what it recalls of Deliverable 3, that deliverable's own.
    quoted = _numbers(document, thousands=thousands, decimal=decimal)
    figures = {n for n in quoted if "." in n or int(n) > 100}
    assert figures - _frozen_4_figures() - _record_figures() - RECORDED_ELSEWHERE == set()


@pytest.mark.parametrize("document", [SPANISH_4, ENGLISH_4], ids=["spanish", "english"])
def test_deliverable_4_shows_every_capture_of_the_mockup(document: Path) -> None:
    # The brief asks for at least one image of the main screen, saved and linked.
    text = document.read_text(encoding="utf-8")
    shown = set(re.findall(r"!\[[^\]]*\]\((?:\.\./entregas/)?img/(04_[a-z_]+\.png)\)", text))
    assert shown == {path.name for path in MOCKUP_IMAGES.glob("04_*.png")}
    assert "04_pantalla_principal.png" in shown
    assert "(../mockup/index.html)" in text  # and the pages themselves


def test_deliverable_4_declares_what_it_must() -> None:
    # Phase 125: the user's task is stated as experience, not research; the rule that chose
    # the clustering is not a pre-registration; its test-side figures are not an evaluation.
    text = SPANISH_4.read_text(encoding="utf-8")
    for statement in (
        "procede de la experiencia del autor",
        "no se han hecho entrevistas ni pruebas con usuarios",
        "no es un prerregistro",
        "un análisis posterior a la evaluación y no una segunda evaluación",
        "Las indicaciones están en inglés",
        "Alternativa descartada",
    ):
        assert statement in text, statement


# --- The final project (phase 190) --------------------------------------------------------------

# The final document quotes the live records: they are frozen when its tag is created.
RECORDS_5 = (
    *RECORDS_LIVE,
    *(
        ROOT / path
        for path in (
            "reports/withdrawn_effect.json",
            "reports/drift_baseline.json",
            "reports/er_evaluation.json",
            "data/manifests/bronze.json",
            "data/manifests/pipeline_bronze.json",
            "data/manifests/resolution_sample.json",
        )
    ),
)
_CODE = re.compile(r"```.*?```|`[^`\n]*`", flags=re.DOTALL)


def _figures_5() -> set[str]:
    figures: set[str] = set()
    for path in RECORDS_5:
        if path.with_suffix(".md").exists():
            figures |= set(_numbers(path.with_suffix(".md"), thousands=",", decimal="."))
        for leaf in _leaves(json.loads(path.read_text(encoding="utf-8"))):
            if isinstance(leaf, bool) or leaf is None:
                continue
            if isinstance(leaf, int):
                figures.add(str(leaf))
            elif isinstance(leaf, float):
                figures |= {str(abs(leaf)), f"{abs(leaf):.3f}", f"{abs(leaf):.2f}"}
                figures.add(f"{leaf * 100:.1f}")  # a share, as a percentage
    return figures


def _rubric_count() -> tuple[int, int]:
    """Return the items met and the items listed in the rubric's checklist."""
    checklist = (ROOT / "docs" / "plan" / "rubric-checklist.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (\d+) \| .*? \| (met|not met) \| ", checklist, flags=re.MULTILINE)
    assert [int(number) for number, _ in rows] == list(range(1, len(rows) + 1))
    return sum(state == "met" for _, state in rows), len(rows)


@pytest.mark.parametrize(
    ("document", "thousands", "decimal"),
    [(SPANISH_5, ".", ","), (ENGLISH_5, ",", ".")],
    ids=["spanish", "english"],
)
def test_every_figure_of_the_final_document_is_in_a_committed_record(
    document: Path, thousands: str, decimal: str, tmp_path: Path
) -> None:
    # Commands and file names are not figures: a port or a version is not a measurement.
    prose = tmp_path / document.name
    prose.write_text(_CODE.sub("", document.read_text(encoding="utf-8")), encoding="utf-8")
    quoted = _numbers(prose, thousands=thousands, decimal=decimal)
    figures = {n for n in quoted if "." in n or int(n) > 100}
    # The rubric's score is derived, not recorded: the items met over those that apply.
    met, listed = _rubric_count()
    assert figures - _figures_5() - CITED_SOURCES - {f"{10 * met / listed:.1f}"} == set()


def test_the_final_document_quotes_the_effect_of_withdrawn_trials_as_recorded() -> None:
    effect = json.loads((ROOT / "reports" / "withdrawn_effect.json").read_text(encoding="utf-8"))
    text = SPANISH_5.read_text(encoding="utf-8")
    assert (
        f"de {effect['sites_before']} centros en {effect['trials_before']} ensayos a "
        f"{effect['sites_after']} centros en {effect['trials_after']} ensayos"
    ) in text
    assert (
        f"Cambian de cifra {effect['sites_changed']} centros, ninguno en más de "
        f"{effect['largest_change']} ensayos, y {effect['sites_left']} de ellos"
    ) in text
    assert f"quedan fuera {effect['withdrawn_trials_excluded_in_cohort']} ensayos retirados" in text


def test_the_final_document_declares_what_it_must() -> None:
    # Phase 190: withdrawn trials and why; simulated traffic; the rule that chose version 2's
    # site key is not a pre-registration; no tests with users. Phase 335: what the list is
    # for, the fall in precision, where the test labels come from, why △ left, the merges
    # within one province as an illustration, and an automated review, not a person's.
    text = SPANISH_5.read_text(encoding="utf-8")
    for statement in (
        "Los ensayos retirados ya no cuentan como experiencia",
        "lee el estado que publica el registro, no el número de pacientes",
        "El tráfico es simulado",
        "Nadie ha usado la aplicación",
        "no es un prerregistro",
        "un análisis posterior a la evaluación y no una segunda evaluación",
        "No se ha probado con usuarios",
        "desde la etiqueta `v1.0.0`",
        "Una revisión automatizada auditó el repositorio",
        "la rama principal no estaba protegida",
        "No selecciona centros ni demuestra que un centro o sus investigadores sean idóneos",
        "la precisión baja de 0,849 a 0,702",
        "es entre anotadores automáticos, no entre personas",
        "La marca △ ya no se muestra",
        "*Una ilustración, no un resultado*",
        "Las reglas de campus no mostraron efecto",
        # The final audit of 2026-12-20 (phase 340): the precision difference has no
        # recorded interval; version 3's extract is attached to the release; △ could not be
        # tested; the head-of-lists count holds by construction; the rule is no strict
        # pre-registration; and what the model adds to version 2, in ADR-013's sentence.
        "El intervalo de la diferencia de precisión no se registró",
        "está adjunto a la versión `v1.0.0`",
        "no se pudo probar en los datos de desarrollo",
        "Es así por construcción",
        "No es un prerregistro en sentido estricto",
        "La frase habla del F1, que pesa igual los dos errores",
    ):
        assert statement in text, statement
    for document, draft in ((SPANISH_5, "Borrador"), (ENGLISH_5, "Draft")):
        assert draft not in document.read_text(encoding="utf-8")


# Statements the final audit of 2026-12-20 found false (phase 340). No live document says
# them again: the record does hold precision intervals; △ was not shown to fail, it could not
# be tested; the project is not reproducible end to end while version 3's extract is
# unpublished; and the campus rules' sources are public, not all official.
RETIRED_STATEMENTS = (
    "gives intervals for F1, not for precision",
    "gives intervals for F1 only",
    "give intervals for F1 only",
    "solo dan intervalos para el F1",
    "has never caught a mixture",
    "none mixed hospitals",
    "ninguno mezclaba hospitales",
    "with a method anyone can reproduce",
    "each with an official source",
    "con fuente oficial",
    "the ethics approval",
    # The author's decisions of 2026-12-21. The review of the test labels was an acceptance;
    # it is the product, not the project, that calls no language model; the proposal of the
    # test labels can be assembled again; a listed hospital's titled name is shown; and the
    # author's training is stated without a version.
    "reviewed all 375 labels and changed none",
    "reviewed the 375 labels and changed none",
    "he reviewed all 375 and changed none",
    "revisó las 375 etiquetas y no cambió ninguna",
    "The project calls no language model",
    "the project uses no language model",
    "el proyecto no usa ningún modelo de lenguaje",
    "so the agreement figures cannot be recomputed",
    "the agreement of 95.7 % cannot be recomputed",
    "is not shown on the pages, in the API or in the logs",
    "no se muestra en las páginas, la API ni los logs",
    "certified in ICH GCP",
)
LIVE_DOCUMENTS = (
    ROOT / "README.md",
    MODEL_CARD,
    SPANISH_5,
    ENGLISH_5,
    ROOT / "CHANGELOG.md",
    ROOT / "SECURITY.md",
    ROOT / "data" / "README.md",
    ROOT / "docs" / "retraining.md",
    ROOT / "docs" / "plan" / "rubric-checklist.md",
    ROOT / "data" / "annotations" / "test_v3_guide.md",
)


@pytest.mark.parametrize("document", LIVE_DOCUMENTS, ids=lambda p: str(p.relative_to(ROOT)))
def test_no_live_document_repeats_a_retired_statement(document: Path) -> None:
    text = _prose(document)
    assert [statement for statement in RETIRED_STATEMENTS if statement in text] == []


@pytest.mark.parametrize(
    "document",
    [ROOT / "README.md", MODEL_CARD, ENGLISH_5, SPANISH_5],
    ids=["readme", "model_card", "english", "spanish"],
)
def test_both_precision_intervals_are_quoted_from_the_record(document: Path) -> None:
    # Phase 340: the record's JSON holds the precision intervals its rendering leaves out.
    record = json.loads((ROOT / "reports" / "er_evaluation_v3.json").read_text(encoding="utf-8"))
    intervals = {
        row["quantity"]: (row["low"], row["high"])
        for row in record["runs"][-1]["intervals"]
        if row["stratum"] == "all"
    }
    text = _prose(document)
    for quantity in ("model_precision", "version_2_precision"):
        low, high = intervals[quantity]
        quoted = f"{low:.3f} to {high:.3f}"
        if document == SPANISH_5:
            quoted = quoted.replace(" to ", " a ").replace(".", ",")
        assert quoted in text, quantity


@pytest.mark.parametrize(
    ("document", "language"),
    [
        (SPANISH_5, "es"),
        (ENGLISH_5, "en"),
        (ROOT / "README.md", "en"),
        (MODEL_CARD, "en"),
    ],
    ids=["spanish", "english", "readme", "model_card"],
)
def test_what_the_model_adds_to_version_2_is_given_with_its_fixed_sentence(
    document: Path, language: str
) -> None:
    # ADR-013, amended 2026-12-15: the sentence goes into every document that discusses what
    # the model adds, word for word from the record (restored by phase 340).
    path = ROOT / "reports" / "baseline_clustering.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    assert record["reading"][f"sentence_{language}"] in _prose(document)


def test_the_documents_say_what_the_startup_check_compares() -> None:
    # Phase 340: the check compares what the model file declares; it does not verify weights.
    readme = _prose(ROOT / "README.md")
    security = _prose(ROOT / "SECURITY.md")
    assert "It does not compare the coefficients" in readme
    assert "It does not detect altered coefficients" in security
    assert "the model against the registry snapshot" not in readme


def test_the_documents_say_how_the_repository_was_built() -> None:
    # The final audit's finding B1, and the author's decision of 2026-12-21 (ADR-021).
    readme = _prose(ROOT / "README.md")
    assert "## How it was built" in readme
    for statement in (
        "written with an AI coding assistant, a large language model, directed by the author",
        'The reviews the repository calls "automated" were made with that assistant',
        "each by an instance with no access to the others' output",
        "The proposals of labels were made with it too",
        "What is the author's",
        'Decisions the records mark "by the author\'s delegation" were taken by an automated',
        "No figure was written by hand.",
        "The product itself calls no language model at run time.",
        "He is trained in ICH Good Clinical Practice.",
    ):
        assert statement in readme, statement
    # The same, in short, where a reader may arrive first.
    said = "written with an AI coding assistant, a large language model"
    assert said in _prose(MODEL_CARD) and said in _prose(ENGLISH_5)
    assert "con un asistente de programación de IA, un modelo de lenguaje grande" in _prose(
        SPANISH_5
    )
    scoped = "calls no language model at run time"
    for document in (ENGLISH_5, ROOT / "docs" / "plan" / "rubric-checklist.md"):
        assert f"the product {scoped}" in _prose(document) or f"The product {scoped}" in _prose(
            document
        )
    assert "el producto no llama a ningún modelo de lenguaje al ejecutarse" in _prose(SPANISH_5)


@pytest.mark.parametrize(
    ("document", "statements"),
    [
        (
            ROOT / "README.md",
            (
                "accepted all 375 labels after a review of under an hour, and changed none",
                "an acceptance of an automated proposal, not an independent annotation",
                "measures agreement with automated labels",
            ),
        ),
        (
            MODEL_CARD,
            (
                "accepted all 375 labels after a review of under an hour, and changed none",
                "an acceptance of an automated proposal, not an independent annotation",
                "measures agreement with automated labels",
            ),
        ),
        (
            ENGLISH_5,
            (
                "accepted all 375 labels after a review of under an hour, and changed none",
                "an acceptance of an automated proposal, not an independent annotation",
                "measures agreement with automated labels",
            ),
        ),
        (
            SPANISH_5,
            (
                "aceptó las 375 etiquetas tras una revisión de menos de una hora y no cambió",
                "la aceptación de una propuesta automática, no una anotación independiente",
                "el acuerdo con etiquetas automáticas",
            ),
        ),
        (
            ROOT / "data" / "annotations" / "test_v3_guide.md",
            (
                "he accepted all 375 after a review of under an hour, and changed none",
                "an acceptance of an automated proposal, not an independent annotation",
                "measures agreement with automated labels",
            ),
        ),
    ],
    ids=["readme", "model_card", "english", "spanish", "guide"],
)
def test_the_review_of_the_test_labels_is_called_an_acceptance(
    document: Path, statements: tuple[str, ...]
) -> None:
    # The final audit's finding B2, and the author's decision of 2026-12-21 (ADR-006).
    text = _prose(document)
    for statement in statements:
        assert statement in text, statement


def test_the_documents_say_which_titled_names_are_shown() -> None:
    # ADR-015, amended 2026-12-21: a listed hospital's name is shown, every other is withheld.
    listed = "data/curation/titled_hospital_names.csv"
    readme = _prose(ROOT / "README.md")
    assert "A name with a physician's title is shown only for a listed hospital." in readme
    assert "The logs make no exception" in readme and listed in readme
    assert "It withholds every other titled name." in _prose(MODEL_CARD)
    assert "titled_hospital_names.csv" in _prose(ROOT / "data" / "README.md")
    rule = _prose(ROOT / "CONTRIBUTING.md")
    assert "reviewed by eye before any file that contains it is committed" in rule
    assert listed in rule and "withheld from generated reports and from the logs" in rule
    assert "solo se muestra si es el oficial de un hospital del Catálogo Nacional" in _prose(
        SPANISH_5
    )
    decisions = _prose(ROOT / "docs" / "plan" / "decisions.md")
    for note in (
        "Amended 2026-12-21 — what the author's review of the test labels was",
        "Amended 2026-12-21 — the application shows a titled name that is a catalogue hospital's",
        "Amended 2026-12-21 — how the repository was built, said in public",
    ):
        assert note in decisions, note


def test_the_documents_say_the_proposal_of_the_test_labels_can_be_assembled_again() -> None:
    # The final audit's finding C14: the annotators' files are committed (2026-12-21).
    folder = ROOT / "data" / "annotations" / "test_v3_labelling"
    assert sorted(path.name for path in folder.iterdir()) == [
        "adjudication.csv",
        "annotator_a_labels.csv",
        "annotator_b_labels.csv",
        "slugs.csv",
    ]
    for document in (ROOT / "README.md", MODEL_CARD, folder.parent / "test_v3_guide.md"):
        assert "test_v3_labelling/" in _prose(document), document.name
    assert "`propose_test_labels.py` needs the annotators' files" not in _prose(ROOT / "README.md")


def _prose(document: Path) -> str:
    """Return a document's text with its quotation marks and line breaks read as one space."""
    text = re.sub(r"^> ?", "", document.read_text(encoding="utf-8"), flags=re.MULTILINE)
    return re.sub(r"\s+", " ", text)


@pytest.mark.parametrize(
    ("document", "language"),
    [
        (SPANISH_5, "es"),
        (ENGLISH_5, "en"),
        (ROOT / "README.md", "en"),
        (MODEL_CARD, "en"),
    ],
    ids=["spanish", "english", "readme", "model_card"],
)
def test_version_3s_result_is_given_with_its_fixed_sentence(document: Path, language: str) -> None:
    # ADR-021, point 5: the sentence written for the outcome, word for word, from the record.
    record = json.loads((ROOT / "reports" / "er_evaluation_v3.json").read_text(encoding="utf-8"))
    sentence = record["runs"][-1]["reading"][f"sentence_{language}"]
    assert sentence in _prose(document)


# Numbers the README quotes that no record holds, each with where it comes from.
README_ELSEWHERE = CITED_SOURCES | {
    "2012",  # the year of Getz (2012), the source of the share of sites that enrol no patient
    "1.36",  # the image's size on disk in gigabytes, as docker image ls reported it (2026-12-17)
}


def test_every_figure_of_the_readme_is_in_a_committed_record(tmp_path: Path) -> None:
    # Commands, versions and file names in code are not figures.
    readme = ROOT / "README.md"
    prose = tmp_path / readme.name
    prose.write_text(_CODE.sub("", readme.read_text(encoding="utf-8")), encoding="utf-8")
    quoted = _numbers(prose, thousands=",", decimal=".")
    figures = {n for n in quoted if "." in n or int(n) > 100}
    assert figures - _all_figures() - README_ELSEWHERE == set()


def test_the_final_document_counts_the_rubric_as_the_checklist_does() -> None:
    met, listed = _rubric_count()
    text = SPANISH_5.read_text(encoding="utf-8")
    score = f"{10 * met / listed:.1f}".replace(".", ",")
    assert f"Se cumplen {met} de los {listed} ítems: {score} sobre 10" in text
    # The blocks of the document's table add up to the same count.
    blocks = re.findall(r"^\| [^|]+ \| (\d+) de (\d+) \| ", text, flags=re.MULTILINE)
    assert sum(int(done) for done, _ in blocks) == met
    assert sum(int(total) for _, total in blocks) == listed


@pytest.mark.parametrize("document", [SPANISH_5, ENGLISH_5], ids=["spanish", "english"])
def test_the_final_document_shows_the_running_application(document: Path) -> None:
    # Two captures of the application on the cohort: the search's results and a site's detail.
    text = document.read_text(encoding="utf-8")
    shown = re.findall(r"!\[[^\]]+\]\((?:\.\./entregas/)?img/(05_[a-z_]+\.png)\)", text)
    assert shown == ["05_resultados.png", "05_detalle_de_centro.png"]
    assert set(shown) == {path.name for path in MOCKUP_IMAGES.glob("05_*.png")}


def test_the_final_document_is_short() -> None:
    # No brief fixes its length. The bound is the project's own: a quarter more than the
    # earlier deliverables, for a document that covers the whole product.
    assert _words(SPANISH_5) <= 2500


# --- The presentation (phase 195) ----------------------------------------------------------------

DECK = ROOT / "docs" / "entregas" / "06_presentacion.pptx"
# Figures quoted from the literature, each with its source beside it.
FROM_THE_LITERATURE = {
    "16000",  # sites in Getz (2012)
    "151",  # trials in Getz (2012)
    "0.10",  # the lower conventional threshold of the stability index (Yurdakul and Naranjo, 2020)
}
_CITED_YEAR = re.compile(r"\((?:[^()]*, )?(?:1[89]|20)\d{2}\)")


def _all_figures() -> set[str]:
    """Return every figure of every record a deliverable has quoted, frozen or live."""
    return (
        _generated_figures()
        | _record_figures()
        | _frozen_4_figures()
        | _figures_5()
        | RECORDED_ELSEWHERE
        | FROM_THE_LITERATURE
    )


def _deck_text(part: str) -> list[str]:
    """Return the text of every slide, or of every slide's notes, in order."""
    import zipfile

    with zipfile.ZipFile(DECK) as deck:
        names = sorted(
            (name for name in deck.namelist() if re.fullmatch(rf"ppt/{part}\d+\.xml", name)),
            key=lambda name: int(re.findall(r"\d+", name)[-1]),
        )
        return [
            " ".join(re.findall(r"<a:t>([^<]*)</a:t>", deck.read(name).decode("utf-8")))
            for name in names
        ]


def test_the_presentation_has_its_slides_and_every_slide_its_notes() -> None:
    slides, notes = _deck_text("slides/slide"), _deck_text("notesSlides/notesSlide")
    assert len(slides) == len(notes) == 13
    assert slides[0].startswith("SiteForge") and "Trabajo Fin de Máster" in slides[0]
    assert all(len(note) > 150 for note in notes)
    # What the documents must state, the slides state too.
    said = " ".join(slides)
    record = json.loads((ROOT / "reports" / "er_evaluation_v3.json").read_text(encoding="utf-8"))
    for statement in (
        "participación registrada",
        "no es una segunda evaluación",
        "Alimentada por B3, la misma agrupación no se distingue",
        # ADR-021, point 5: version 3's result in its fixed sentence, word for word.
        record["runs"][-1]["reading"]["sentence_es"],
        # The domain review of 2026-12-17: the precision fall beside the sentence, what the
        # figures count, who reviewed the labels, and what the list is for.
        "su precisión era 1,000; en nombres nuevos es 0,702",
        # The final audit of 2026-12-20 (phase 340): precision has an interval; what is
        # reproduced and what is not; and why △ left.
        "0,702 (de 0,413 a 0,974)",
        "El intervalo de la diferencia no se registró",
        "Qué se reproduce, y qué no",
        "No se pudo probar",
        "Se cuentan pares de nombres, no ensayos",
        # The author's decision of 2026-12-21: the review of the test labels was an
        # acceptance of an automated proposal, and the slides say how long it took.
        "aceptados por el autor tras una revisión de menos de una hora",
        "Etiquetas automáticas, aceptadas por el autor tras menos de una hora de revisión",
        "no una selección",
        "Nadie ha usado todavía el producto",
        "tráfico simulado",
    ):
        assert statement in said, statement
    # The retired wording and mark are not presented as the product's.
    assert "acredit" not in said and "experiencia demostrable" not in said
    assert "Puede incluir otro hospital" not in said
    # Nor what the final audit found false, on the slides or in their notes.
    spoken = said + " " + " ".join(notes)
    for retired in (
        "Etiquetas revisadas por una sola persona",
        "yo revisé las 375 etiquetas",
        "Reproducible de punta a punta",
        "Todo el proyecto se reproduce",
        "cualquiera puede reproducir",
        "ninguno era una mezcla real",
    ):
        assert retired not in spoken, retired


@pytest.mark.parametrize(
    "part", ["slides/slide", "notesSlides/notesSlide"], ids=["slides", "notes"]
)
def test_every_figure_of_the_presentation_is_in_a_committed_record(
    part: str, tmp_path: Path
) -> None:
    text = "\n".join(line for line in _deck_text(part) if "docker" not in line)
    prose = tmp_path / "deck.md"
    prose.write_text(_CITED_YEAR.sub("", text), encoding="utf-8")
    quoted = _numbers(prose, thousands=".", decimal=",")
    figures = {n for n in quoted if "." in n or int(n) > 100}
    # The regulation and the ICH section the intended use cites are sources, not figures.
    assert figures - _all_figures() - CITED_SOURCES == set()
