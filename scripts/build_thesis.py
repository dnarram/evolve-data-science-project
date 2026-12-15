"""Build the thesis's PDF from its Markdown (phase 195).

Usage:
    uv run python scripts/build_thesis.py            # build both PDFs and their sidecar
    uv run python scripts/build_thesis.py --check    # are the PDFs those of the Markdown?
    uv run python scripts/build_thesis.py <file.md> --out <file.pdf>   # any document, no sidecar

The thesis is written in Markdown, so that it reads on the repository's site and its
figures can be tested. This script turns it into a page with a print style sheet and prints
it with headless Chrome. A sidecar, ``docs/entregas/06_tesis.json``, records the SHA-256 of
the Markdown each PDF was built from and of the PDF itself; ``--check`` and a test compare
them, so a PDF cannot fall behind its text. Chrome is not in CI: the PDFs are built locally
and committed.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
SIDECAR = ROOT / "docs" / "entregas" / "06_tesis.json"
THESES = (
    ROOT / "docs" / "entregas" / "06_trabajo_fin_de_master.md",
    ROOT / "docs" / "en" / "06_masters_thesis.md",
)
BROWSERS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "google-chrome",
    "chromium",
    "chromium-browser",
)
# The palette of the product's pages and figures (ADR-018): ink, muted, rule and accent.
STYLE = """
@page { size: A4; margin: 24mm 22mm 24mm 22mm;
        @bottom-center { content: counter(page); font: 9pt Georgia, serif; color: #64748B; } }
@page :first { @bottom-center { content: none; } }
html { font: 10.5pt/1.5 Georgia, 'Times New Roman', serif; color: #2C3E50; }
body { margin: 0; }
h1, h2, h3, h4 { font-family: 'Helvetica Neue', Arial, sans-serif; line-height: 1.2;
                 break-after: avoid; }
h1 { font-size: 24pt; margin: 0 0 6mm; }
h2 { font-size: 16pt; margin: 0 0 5mm; padding-top: 2mm; break-before: page;
     border-top: 2px solid #B95319; }
h3 { font-size: 12pt; margin: 7mm 0 2mm; }
h4 { font-size: 10.5pt; margin: 5mm 0 1mm; }
p, li { orphans: 3; widows: 3; }
p { margin: 0 0 3mm; text-align: justify; hyphens: auto; }
ul, ol { margin: 0 0 3mm; padding-left: 6mm; }
a { color: inherit; text-decoration: underline; text-decoration-color: #B95319; }
img { max-width: 100%; display: block; margin: 4mm auto 1mm; break-inside: avoid; }
em.caption, p.caption { display: block; text-align: center; font-size: 9pt; color: #64748B; }
table { border-collapse: collapse; width: 100%; margin: 3mm 0 5mm; font-size: 9pt;
        font-family: 'Helvetica Neue', Arial, sans-serif; break-inside: auto; }
tr { break-inside: avoid; }
th, td { border-bottom: 1px solid #E2E8F0; padding: 1.5mm 2mm; text-align: left;
         vertical-align: top; }
th { border-bottom: 1px solid #2C3E50; }
code { font: 8.5pt Menlo, Consolas, monospace; background: #F1F5F9; padding: 0 1mm; }
pre { background: #F1F5F9; padding: 3mm; break-inside: avoid; white-space: pre-wrap; }
pre code { background: none; padding: 0; }
blockquote { margin: 0 0 3mm; padding: 1mm 4mm; border-left: 2px solid #B95319;
             color: #64748B; }
hr { border: 0; border-top: 1px solid #E2E8F0; margin: 6mm 0; }
.cover h1 { margin-top: 55mm; font-size: 28pt; }
.cover { break-after: page; }
"""


def slug(heading: str) -> str:
    """Return a heading's anchor as the repository's site writes it.

    Args:
        heading: The heading's text, without its ``#`` marks.

    Returns:
        Lower case, with punctuation dropped and spaces as hyphens; accents are kept.
    """
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def to_html(text: str, base: Path, language: str) -> str:
    """Return a Markdown document as a page ready to print.

    Args:
        text: The Markdown.
        base: The document's directory, against which its images are resolved.
        language: The page's language, for hyphenation.

    Returns:
        The HTML, with the print style sheet and headings anchored as on the site.
    """
    converter = markdown.Markdown(
        extensions=["tables", "fenced_code", "toc", "sane_lists", "md_in_html", "attr_list"],
        extension_configs={"toc": {"slugify": lambda value, _separator: slug(value)}},
    )
    body = converter.convert(text)
    return (
        f'<!doctype html><html lang="{language}"><head><meta charset="utf-8">'
        f'<base href="{base.resolve().as_uri()}/"><style>{STYLE}</style></head>'
        f"<body>{body}</body></html>"
    )


def _browser() -> str:
    for candidate in BROWSERS:
        found = candidate if Path(candidate).exists() else shutil.which(candidate)
        if found:
            return str(found)
    sys.exit("Blocked: no Chrome or Chromium found to print the PDF")


def build(source: Path, target: Path) -> None:
    """Print a Markdown document to a PDF.

    Args:
        source: The Markdown file.
        target: The PDF to write.
    """
    language = "es" if "entregas" in source.parts else "en"
    page = to_html(source.read_text(encoding="utf-8"), source.parent, language)
    with tempfile.TemporaryDirectory() as scratch:
        html = Path(scratch) / "page.html"
        html.write_text(page, encoding="utf-8")
        command = [_browser(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer"]
        command += [f"--print-to-pdf={target}", html.as_uri()]
        done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode or not target.exists():
        sys.exit(f"Blocked: the browser did not print {target}:\n{done.stderr[-500:]}")


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check() -> list[str]:
    """Return what is wrong between the theses' Markdown, their PDFs and the sidecar.

    Returns:
        One line per difference; empty when each PDF is the one built from its Markdown.
    """
    if not SIDECAR.exists():
        return [f"{SIDECAR} not found"]
    recorded = json.loads(SIDECAR.read_text(encoding="utf-8"))
    wrong = []
    for source in THESES:
        name = source.relative_to(ROOT).as_posix()
        entry, pdf = recorded.get(name), source.with_suffix(".pdf")
        if entry is None or not pdf.exists():
            wrong.append(f"{name}: no PDF recorded")
        elif entry["markdown_sha256"] != _digest(source):
            wrong.append(f"{name}: the Markdown changed since its PDF was built")
        elif entry["pdf_sha256"] != _digest(pdf):
            wrong.append(f"{name}: the PDF is not the one that was built")
    return wrong


def main() -> None:
    """Build the PDFs and their sidecar, check them, or print one other document."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path, nargs="?", help="another Markdown file to print")
    parser.add_argument("--out", type=Path, help="where to write that file's PDF")
    parser.add_argument("--check", action="store_true", help="compare, and build nothing")
    args = parser.parse_args()
    if args.check:
        wrong = check()
        if wrong:
            sys.exit("Not up to date:\n" + "\n".join(f"  {line}" for line in wrong))
        print("Both PDFs are those of the Markdown.")
        return
    if args.source:
        build(args.source, args.out or args.source.with_suffix(".pdf"))
        print(f"Wrote {args.out or args.source.with_suffix('.pdf')}")
        return
    recorded = {}
    for source in THESES:
        if not source.exists():
            sys.exit(f"Blocked: {source} not found")
        pdf = source.with_suffix(".pdf")
        build(source, pdf)
        name = source.relative_to(ROOT).as_posix()
        recorded[name] = {"markdown_sha256": _digest(source), "pdf_sha256": _digest(pdf)}
        print(f"Wrote {pdf}")
    SIDECAR.write_text(json.dumps(recorded, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote {SIDECAR}")


if __name__ == "__main__":
    main()
