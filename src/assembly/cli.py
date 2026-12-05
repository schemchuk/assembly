"""The `assembly` command line. Subcommands arrive with their tasks: `record` (T03), `check`
and `capabilities` (T04); render and setup later."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from assembly import __version__, assets, plan
from assembly import record as render_record
from assembly.capabilities import ADAPTERS, DEFAULT
from assembly.check import check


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

    chk = commands.add_parser("check", help="check a plan against assets and the adapter")
    chk.add_argument("plan", type=Path, help="the shot plan (shotplan/v1 JSON)")
    chk.add_argument("assets", type=Path, help="the project's assets YAML (assets/v1)")
    chk.add_argument(
        "--director",
        type=Path,
        help=f"the director's clone (default: ${plan.DIRECTOR_ENV} or {plan.DEFAULT_DIRECTOR})",
    )
    chk.add_argument("--no-files", action="store_true", help="do not require the asset files")
    adapter_arg(chk)

    cap = commands.add_parser("capabilities", help="print what the adapter renders")
    cap.add_argument("--json", action="store_true", help="print as JSON")
    adapter_arg(cap)
    return parser


def adapter_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--adapter", choices=sorted(ADAPTERS), default=DEFAULT.adapter, help="the adapter"
    )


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


def cmd_check(args: argparse.Namespace) -> int:
    problems: list[str] = []
    found_plan = found_assets = None
    try:
        found_plan = plan.load(args.plan, director=args.director)
    except plan.PlanError as err:
        problems += [f"{err.source}: {p}" for p in err.problems]
    try:
        found_assets = assets.load(args.assets, check_files=not args.no_files)
    except assets.AssetsError as err:
        problems += [f"{err.source}: {p}" for p in err.problems]
    if found_plan and found_assets:
        problems += check(found_plan, found_assets, ADAPTERS[args.adapter])
    for problem in problems:
        print(f"assembly check: {problem}", file=sys.stderr)
    if problems:
        return 1
    assert found_plan is not None
    print(f"ok: plan {found_plan.id!r}, {len(found_plan.shots)} shots, adapter {args.adapter}")
    return 0


def cmd_capabilities(adapter: str, as_json: bool) -> int:
    caps = ADAPTERS[adapter]
    if as_json:
        print(json.dumps(caps.as_json(), indent=2))
        return 0
    print(f"adapter: {caps.adapter}")
    for key, values in caps.as_json().items():
        if key != "adapter":
            print(f"{key}: {', '.join(values)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "record":
        return cmd_record(args.video, args.json)
    if args.command == "check":
        return cmd_check(args)
    if args.command == "capabilities":
        return cmd_capabilities(args.adapter, args.json)
    return 0
