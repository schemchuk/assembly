"""The `assembly` command line. Subcommands (render, check, record, capabilities, setup)
arrive with their tasks; T01 ships only `--version`."""

import argparse
from collections.abc import Sequence

from assembly import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="assembly",
        description="Render a checked shot plan and a project's assets into video.",
    )
    parser.add_argument("--version", action="version", version=f"assembly {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    build_parser().parse_args(argv)
    return 0
