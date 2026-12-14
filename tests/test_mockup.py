"""The mockup of Deliverable 4 is its record rendered, and its images show its pages (phase 124).

Nothing here needs the cohort's tables: the pages are rendered from the committed record
alone. The rules that pick the examples are tested on invented hospitals.
"""

import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd
import pytest

from siteforge.api import mockup, views
from siteforge.entity_resolution.records import canonical
from siteforge.ingestion.quality import has_person_title
from tests.api.tables import PIPELINE_MANIFEST, RESOLUTION_MANIFEST, tables

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "reports" / "mockup_data.json"
PAGES = ROOT / "docs" / "mockup"
IMAGES = ROOT / "docs" / "entregas" / "img"
SIDECAR = IMAGES / "04_capturas.json"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_IMAGE_BYTES = 1024 * 1024  # the cap of pre-commit's check-added-large-files

record = json.loads(RECORD.read_text(encoding="utf-8"))


class _Links(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.targets: list[str] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.targets += [value or "" for name, value in attrs if name in ("href", "src", "action")]


def _strings(value: object) -> list[str]:
    if isinstance(value, dict):
        return [s for item in value.values() for s in _strings(item)]
    if isinstance(value, list):
        return [s for item in value for s in _strings(item)]
    return [value] if isinstance(value, str) else []


# --- the committed mockup ---------------------------------------------------------------------


def test_the_committed_pages_are_the_record_rendered() -> None:
    rendered = mockup.render_mockup(record)
    assert {path.name for path in PAGES.iterdir()} == set(rendered)
    for name, text in rendered.items():
        assert (PAGES / name).read_bytes() == text.encode("utf-8"), name


def test_the_record_follows_its_rules_and_its_bounds() -> None:
    rules = record["rules"]
    assert record["results"]["query"] == {"mesh_term": rules["mesh_term"], "phase": None}
    assert (
        record["results"]["rows"][0]["site_id"] == rules["site_id"] == record["detail"]["site_id"]
    )
    assert record["no_result"]["query"]["phase"] == rules["no_result_phase"]
    assert rules["mesh_term"].startswith(rules["unknown_term"] + " ")
    assert record["unknown"]["query"]["mesh_term"] == rules["unknown_term"]
    # ADR-007: about ten rows, each with the trials behind its count; the detail in part.
    rows = record["results"]["rows"]
    assert len(rows) == mockup.ROWS < record["results"]["sites"]
    assert all(len(row["nct_ids"]) == row["n_trials"] for row in rows)
    # The detail is opened from the search: it holds the trials behind the row's count, all
    # of them, and every name the site gathers, so that the evidence can be read in full.
    detail = record["detail"]
    assert detail["search"] == {"mesh_term": rules["mesh_term"], "phase": None,
                                "n_trials": rows[0]["n_trials"]}  # fmt: skip
    assert [trial["nct_id"] for trial in detail["trials"]] == rows[0]["nct_ids"]
    assert len(detail["spellings"]) == detail["n_spellings"]
    # What the search suggests includes the example itself.
    assert len(record["catalogue"]) <= mockup.CATALOGUE
    assert rules["mesh_term"] in [entry["mesh_term"] for entry in record["catalogue"]]
    assert (
        record["provenance"]["key"]
        == json.loads((ROOT / "data/manifests/resolution_bronze.json").read_text(encoding="utf-8"))[
            "key"
        ]
    )


def test_no_titled_name_is_in_the_record_or_the_pages() -> None:
    # ADR-015: a name with a physician's title is withheld everywhere.
    assert not [text for text in _strings(record) if has_person_title(text)]
    for page in PAGES.glob("*.html"):
        visible = re.sub(r"<[^>]+>", " ", page.read_text(encoding="utf-8"))
        assert not has_person_title(visible.replace("Saltar al contenido", "")), page.name


def test_every_link_resolves_and_none_leaves_the_registry() -> None:
    for page in PAGES.glob("*.html"):
        for target in _Links(page.read_text(encoding="utf-8")).targets:
            if "//" in target:
                assert re.fullmatch(r"https://clinicaltrials\.gov/study/NCT\d{8}", target), target
            elif not target.startswith("#"):
                name, _, anchor = target.partition("#")
                assert (PAGES / name).exists(), f"{page.name} links to {target}"
                if anchor:  # a link into a page lands on something
                    assert f'id="{anchor}"' in (PAGES / name).read_text(encoding="utf-8"), target


def test_each_image_shows_the_committed_page() -> None:
    sidecar = json.loads(SIDECAR.read_text(encoding="utf-8"))
    assert set(sidecar["captures"]) == set(mockup.CAPTURES)
    for image, (page, width, height) in mockup.CAPTURES.items():
        entry = sidecar["captures"][image]
        assert entry == {
            "page": page,
            "page_sha256": hashlib.sha256((PAGES / page).read_bytes()).hexdigest(),
            "window": [width, height],
        }, f"{image} was captured from another version of {page}: run capture_mockup.py"
        data = (IMAGES / image).read_bytes()
        assert data.startswith(PNG_SIGNATURE) and len(data) < MAX_IMAGE_BYTES
        # The PNG header holds the size: the window's, at one pixel per CSS pixel.
        assert int.from_bytes(data[16:20], "big") == width
        assert int.from_bytes(data[20:24], "big") == height


# --- the rules, on invented hospitals ---------------------------------------------------------


@pytest.fixture(scope="module")
def synthetic() -> dict:  # type: ignore[type-arg]
    built = mockup.mockup_record(tables(), PIPELINE_MANIFEST, RESOLUTION_MANIFEST, "Neoplasms")
    return canonical(built)  # type: ignore[no-any-return]


def test_the_rules_pick_the_examples_and_nothing_is_hand_picked(synthetic: dict) -> None:  # type: ignore[type-arg]
    rules = synthetic["rules"]
    # The term most trials carry as their own, other than the cohort's.
    assert rules["mesh_term"] == "Breast Neoplasms"
    assert rules["site_id"] == "hospital-universitario-norte"  # the first row's site
    assert rules["no_result_phase"] == "EARLY_PHASE1"  # the first phase that leaves no site
    assert rules["unknown_term"] == "Breast" and synthetic["unknown"]["suggestions"] == [
        "Breast Neoplasms"
    ]
    assert synthetic["start"]["popular"][0]["mesh_term"] == "Breast Neoplasms"


def test_a_rule_that_picks_nothing_leaves_its_page_out() -> None:
    data = tables()
    # The term's first word is itself a term, so nothing typed is unknown; and every trial
    # carries every phase, so no phase leaves the indication without a site.
    conditions = data.trial_conditions
    breast = conditions.loc[conditions["mesh_term"] == "Breast Neoplasms"].assign(
        mesh_term="Breast"
    )
    every_phase = "/".join(views.PHASES)
    experience = data.site_experience.assign(phase=every_phase)
    moved = views.Tables(data.sites, data.site_links, experience, pd.concat([conditions, breast]),
                         data.trials, data.site_names)  # fmt: skip
    built = canonical(
        mockup.mockup_record(moved, PIPELINE_MANIFEST, RESOLUTION_MANIFEST, "Neoplasms")
    )
    assert built["rules"]["unknown_term"] is None and built["unknown"] is None
    assert built["rules"]["no_result_phase"] is None and built["no_result"] is None
    files = mockup.render_mockup(built)
    assert mockup.UNKNOWN_PAGE not in files and mockup.NO_RESULT_PAGE not in files
    assert mockup.RESULTS_PAGE in files and mockup.SHORTLIST in files
    assert mockup.mockup_links(built).search("Breast Neoplasms", "EARLY_PHASE1") is None


def test_the_links_lead_only_to_the_mockups_own_files(synthetic: dict) -> None:  # type: ignore[type-arg]
    links = mockup.mockup_links(synthetic)
    assert links.search("Breast Neoplasms", None) == mockup.RESULTS_PAGE
    assert links.search("Breast Neoplasms", "EARLY_PHASE1") == mockup.NO_RESULT_PAGE
    assert links.search("Lung Neoplasms", None) is None
    assert links.site("hospital-universitario-norte", "Breast Neoplasms", None) == mockup.SITE_PAGE
    # The one detail page is that of the example's search: no other site, search or phase.
    assert links.site("centro-sur", "Breast Neoplasms", None) is None
    assert links.site("hospital-universitario-norte", "Lung Neoplasms", None) is None
    assert links.site("hospital-universitario-norte", "Breast Neoplasms", "PHASE2") is None
    assert links.site("hospital-universitario-norte", None, None) is None
    assert links.shortlist("Breast Neoplasms", None) == mockup.SHORTLIST
    assert links.shortlist("Breast Neoplasms", "PHASE2") is None
    files = mockup.render_mockup(synthetic)
    assert set(files) == {
        mockup.START_PAGE, mockup.RESULTS_PAGE, mockup.SITE_PAGE, mockup.NO_RESULT_PAGE,
        mockup.UNKNOWN_PAGE, mockup.SHORTLIST, mockup.STYLESHEET,
    }  # fmt: skip
    for name, text in files.items():
        for target in _Links(text).targets if name.endswith(".html") else []:
            local = target.partition("#")[0]
            assert "//" in target or target.startswith("#") or local in files, (name, target)
