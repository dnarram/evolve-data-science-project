"""The script that prints the thesis: anchors as the site writes them, and a page to print."""

import importlib.util
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_thesis", ROOT / "scripts/build_thesis.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_heading_is_anchored_as_the_repositorys_site_does() -> None:
    slug = _script().slug
    assert slug("4. Datos") == "4-datos"
    assert slug("5.2 Anotación y partición por centro") == "52-anotación-y-partición-por-centro"
    assert slug("Evaluation: what was measured, and how") == "evaluation-what-was-measured-and-how"


def test_the_page_carries_the_style_the_anchors_and_the_images_base(tmp_path: Path) -> None:
    script = _script()
    text = (
        "# Título\n\n## 1. Introducción\n\nVer [los datos](#2-datos).\n\n"
        "## 2. Datos\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"
    )
    page = script.to_html(text, tmp_path, "es")
    assert '<html lang="es">' in page and "@page" in page
    assert 'id="1-introducción"' in page and 'id="2-datos"' in page and 'href="#2-datos"' in page
    assert "<table>" in page and f'<base href="{tmp_path.resolve().as_uri()}/">' in page
