"""Command-line entry point for SiteForge."""

import argparse
from collections.abc import Sequence

from siteforge import __version__

DESCRIPTION = (
    "SiteForge identifies and profiles clinical trial sites from the public AACT registry. "
    "See the README for the data pipeline and the scripts/ directory for operational steps."
)


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser.

    Returns:
        The configured parser. Later phases register their subcommands on it.
    """
    parser = argparse.ArgumentParser(prog="siteforge", description=DESCRIPTION)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line interface.

    Args:
        argv: Arguments to parse, excluding the program name. Defaults to ``sys.argv[1:]``.

    Returns:
        The process exit code.
    """
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0

import os
