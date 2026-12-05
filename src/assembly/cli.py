"""The `assembly` command line. Subcommands arrive with their tasks: `record` (T03); render,
check, capabilities and setup later."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from assembly import __version__
from assembly import record as render_record


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="assembly",
        description="Render a checked shot plan and a project's assets into video.",
    )
    parser.add_argument("--version", action="version", version=f"assembly {__version__}")
    commands = parser.add_subparsers(dest="command")
    rec = commands.add_parser("record", help="print the render record of a video")
    rec.add_argument("video", type=Path, help="the video, or its .render.json record")
    rec.add_argument("--json", action="store_true", help="print the record as JSON")
    return parser


def cmd_record(video: Path, as_json: bool) -> int:
    try:
        found = render_record.read(video)
    except render_record.RecordError as err:
        print(f"assembly record: {err}", file=sys.stderr)
        return 1
    if as_json:
        print(json.dumps(found, ensure_ascii=False, indent=2))
    else:
        print(render_record.describe(found))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "record":
        return cmd_record(args.video, args.json)
    return 0
