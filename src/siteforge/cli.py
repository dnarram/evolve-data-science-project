"""Command-line entry point for SiteForge."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from siteforge.config import Settings

from siteforge import __version__

DESCRIPTION = (
    "SiteForge identifies and profiles clinical trial sites from the ClinicalTrials.gov registry. "
    "See the README for the data pipeline and the scripts/ directory for operational steps."
)

# Where each source's records and manifest live, and where its run writes by default. A demo
# run on the sample never overwrites the cohort's tables.
SOURCES: Final[dict[str, tuple[Path, Path, Path]]] = {
    "sample": (
        Path("data/sample/studies.jsonl"),
        Path("data/manifests/sample.json"),
        Path("data/sample_run"),
    ),
    "bronze": (
        Path("data/bronze/studies.jsonl"),
        Path("data/manifests/bronze.json"),
        Path("data"),
    ),
}
ANNOTATIONS: Final[Path] = Path("data/annotations")
# The names the system is developed against (phase 30); the pipeline keeps those that sit on
# a test-side site out of the pairs (ADR-006).
FIXTURE: Final[Path] = Path("tests/fixtures/er_cases.json")
# The ports a service can listen on.
PORTS: Final[range] = range(1, 65536)


def _port(text: str) -> int:
    """Return a port given on the command line, or refuse one no service can listen on."""
    try:
        port = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None
    if port not in PORTS:
        raise argparse.ArgumentTypeError(f"{port} is not between {PORTS[0]} and {PORTS[-1]}")
    return port


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser.

    Returns:
        The configured parser, with the ``pipeline`` and ``serve`` subcommands.
    """
    parser = argparse.ArgumentParser(prog="siteforge", description=DESCRIPTION)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command")
    pipeline = commands.add_parser(
        "pipeline", help="build the Silver and Gold tables from Bronze records"
    )
    pipeline.add_argument(
        "--source",
        choices=sorted(SOURCES),
        default="sample",
        help="the committed sample (default) or the local Bronze extract",
    )
    pipeline.add_argument(
        "--out", type=Path, help="output directory; default data/sample_run or data"
    )
    serve = commands.add_parser(
        "serve", help="serve the pages and the API from the verified tables (ADR-019)"
    )
    serve.add_argument("--host", help="the address to listen on; default from SITEFORGE_HOST")
    serve.add_argument("--port", type=_port, help="the port; default from SITEFORGE_PORT")
    serve.add_argument(
        "--check",
        action="store_true",
        help="verify the tables and the model, say what would be served, and exit",
    )
    return parser


def _settings(refusal: str) -> "Settings | None":
    """Return the settings, or say in one line which one is not valid and return ``None``.

    A setting comes from the environment or from ``.env``, typed by whoever runs the
    command: a value the product does not know, such as a data set, a port or a date, is
    answered with its name and what is wrong, never with a traceback.
    """
    from pydantic import ValidationError

    from siteforge.config import get_settings

    try:
        return get_settings()
    except ValidationError as error:
        wrong = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        print(f"{refusal}: a setting is not valid: {wrong}", file=sys.stderr)
        return None


def _serve(host: str | None, port: int | None, check: bool = False) -> int:
    import uvicorn

    from siteforge.api.app import create_app
    from siteforge.api.logs import configure_logging
    from siteforge.api.store import StoreError, load_store

    settings = _settings("Refused to start")
    if settings is None:
        return 1
    try:
        store = load_store(
            settings.data_dir,
            settings.manifests_dir,
            settings.models_dir,
            settings.dataset,
            settings.version,
            settings.curation_dir,
            settings.reports_dir,
            settings.reference_dir,
        )
    except StoreError as error:
        print(f"Refused to start: {error}", file=sys.stderr)
        return 1
    try:
        # What serving reads from the manifests at start, the check reads too.
        application = create_app(store)
    except (KeyError, TypeError, ValueError) as error:
        print(f"Refused to start: the manifests lack what the pages need: {error}", file=sys.stderr)
        return 1
    identity = store.identity
    # For whoever starts it; standard output is kept for the JSON log lines alone.
    print(
        f"Serving the {identity['dataset']}, data of {identity['snapshot_id']}, "
        f"manifest {identity['manifest_sha256'][:12]}, model version {identity['model_version']}"
        + (f", product version {settings.version}" if settings.version != 2 else ""),
        file=sys.stderr,
    )
    if check:
        return 0
    # From here on every line of the process is one JSON object (ADR-020).
    configure_logging()
    uvicorn.run(
        application, host=host or settings.host, port=port or settings.port, log_config=None
    )
    return 0


def _pipeline(source: str, out: Path | None) -> int:
    from siteforge.entity_resolution.annotation import read_development_names
    from siteforge.pipeline import run_pipeline

    records, manifest_path, default_out = SOURCES[source]
    if not records.exists():
        print(f"{records} not found; run scripts/extract_bronze.py first")
        return 1
    settings = _settings("Blocked")
    if settings is None:
        return 1
    destination = out or default_out
    manifest = run_pipeline(
        records,
        manifest_path,
        ANNOTATIONS,
        destination,
        settings,
        read_development_names(FIXTURE),
    )
    print(f"Wrote Silver and Gold tables and manifest.json to {destination}")
    for table, entry in manifest["tables"].items():
        print(f"  {table}: {entry['rows']:,} rows")
    print(f"  coverage: {manifest['coverage']:.1%} of facility rows have an identifiable name")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line interface.

    Args:
        argv: Arguments to parse, excluding the program name. Defaults to ``sys.argv[1:]``.

    Returns:
        The process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "pipeline":
        return _pipeline(args.source, args.out)
    if args.command == "serve":
        return _serve(args.host, args.port, args.check)
    parser.print_help()
    return 0
