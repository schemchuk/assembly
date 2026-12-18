"""The `assembly` command line. Subcommands arrive with their tasks: `record` (T03), `check`
and `capabilities` (T04), `render` and `setup` (T06), `sfx` (G04), `music` (G05); the last two
fall back instead of failing (T23)."""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import yaml

from assembly import __version__, assets, engine, generate, music, plan, sfx
from assembly import record as render_record
from assembly import render as render_mod
from assembly.capabilities import ADAPTERS, DEFAULT
from assembly.check import check, warnings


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

    ren = commands.add_parser("render", help="render a plan and assets into a video and record")
    ren.add_argument("plan", type=Path, help="the shot plan (shotplan/v1 JSON)")
    ren.add_argument("assets", type=Path, help="the project's assets YAML (assets/v1)")
    ren.add_argument("-o", "--out", type=Path, required=True, help="the video to write (.mp4)")
    ren.add_argument("--profile", help="the assets profile (default: first of the plan's aspect)")
    ren.add_argument("--scene", help="the scene to draw (default: the first in the assets)")
    ren.add_argument(
        "--wait",
        type=float,
        default=0,
        metavar="SECONDS",
        help="wait this long for another render to finish (default 0: refuse at once)",
    )
    ren.add_argument(
        "--timeout",
        type=float,
        metavar="SECONDS",
        help="engine render timeout (default: 3 min per minute of video, at least 5 min)",
    )
    ren.add_argument(
        "--director",
        type=Path,
        help=f"the director's clone (default: ${plan.DIRECTOR_ENV} or {plan.DEFAULT_DIRECTOR})",
    )
    ren.add_argument("--json", action="store_true", help="print the record as JSON")

    sfx_cmd = commands.add_parser(
        "sfx", help="make a sound effect with ElevenLabs once, keep it by its id"
    )
    sfx_cmd.add_argument(
        "id", nargs="?", help="the sound id (the plan's sound text, `-` between words)"
    )
    sfx_cmd.add_argument("--prompt", help="what the sound is")
    sfx_cmd.add_argument("--duration", type=float, metavar="SECONDS", help="length, 0.5-30 s")
    sfx_cmd.add_argument("--loop", action="store_true", help="make it loop seamlessly")
    sfx_cmd.add_argument(
        "--assets",
        type=Path,
        default=Path("."),
        metavar="DIR",
        help="the consumer's assets folder, which holds .env (default: here)",
    )
    sfx_cmd.add_argument("--force", action="store_true", help="make it again, replacing the files")
    sfx_cmd.add_argument(
        "--fallback",
        metavar="ID",
        help="the sound played in its place when it cannot be made "
        "(default: its `fallback` in the folder's assets.yaml)",
    )
    sfx_cmd.add_argument(
        "--list",
        type=Path,
        metavar="FILE",
        help="a sound list (YAML `sounds:` of id, prompt, duration, loop): make each missing one",
    )

    mus = commands.add_parser(
        "music", help="make the video's music bed with ElevenLabs once, keep it by its id"
    )
    mus.add_argument("--plan", type=Path, required=True, help="the shotplan the bed is for")
    mus.add_argument(
        "--assets", type=Path, required=True, help="the assets YAML (its folder holds .env)"
    )
    mus.add_argument("--brief", required=True, help="the mood and tempo of the bed")
    mus.add_argument(
        "--id", default=music.DEFAULT_ID, help=f"the bed's id (default: {music.DEFAULT_ID})"
    )
    mus.add_argument(
        "--vocals", action="store_true", help="allow vocals (the bed is instrumental by default)"
    )
    mus.add_argument("--force", action="store_true", help="make it again, replacing the files")
    mus.add_argument(
        "--fallback",
        metavar="ID",
        help="the sound played in its place when it cannot be made "
        "(default: the bed's `fallback` in the assets YAML; none: no music)",
    )
    mus.add_argument(
        "--director",
        type=Path,
        help=f"the director's clone (default: ${plan.DIRECTOR_ENV} or {plan.DEFAULT_DIRECTOR})",
    )

    commands.add_parser("setup", help="install the engine (npm ci) and its headless browser")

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
    assert found_plan is not None and found_assets is not None
    if not args.no_files:
        for warning in warnings(found_plan, found_assets):
            print(f"assembly check: warning: {warning}", file=sys.stderr)
    print(f"ok: plan {found_plan.id!r}, {len(found_plan.shots)} shots, adapter {args.adapter}")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    found = render_mod.run(
        args.plan,
        args.assets,
        args.out,
        profile=args.profile,
        scene=args.scene,
        wait=args.wait,
        director=args.director,
        timeout=args.timeout,
    )
    if args.json:
        print(json.dumps(found, ensure_ascii=False, indent=2))
    else:
        print(render_record.describe(found))
    return 0 if found["status"] == "ok" else 1


def print_entries(entries: list[dict[str, object]]) -> None:
    print(yaml.safe_dump({"sounds": entries}, sort_keys=False, allow_unicode=True), end="")


def fallback_line(fallback: str | None, kind: str) -> str:
    """What the render plays instead of a file that was not made."""
    if fallback:
        return f"the render plays the fallback {fallback!r} in its place"
    return (
        "no fallback, so the render plays no music"
        if kind == "music"
        else ("no fallback, so the render leaves the sound out")
    )


def cmd_sfx(args: argparse.Namespace) -> int:
    def fail(message: str) -> int:
        print(f"assembly sfx: {message}", file=sys.stderr)
        return 1

    try:
        if args.list:
            if args.id or args.prompt or args.duration is not None or args.loop or args.fallback:
                return fail(
                    "--list takes the sounds from the file, not an id, --prompt or --fallback"
                )
            requests = sfx.read_list(args.list)
        else:
            if not args.id or not args.prompt:
                return fail("give an id and --prompt, or --list FILE")
            requests = [sfx.Request(args.id, args.prompt, args.duration, args.loop, args.fallback)]
    except sfx.SfxError as err:
        return fail(str(err))
    declared = args.assets / "assets.yaml"
    requests = [
        r
        if r.fallback
        else replace(r, fallback=generate.declared_fallback(declared, "sounds", r.id))
        for r in requests
    ]
    entries: list[dict[str, object]] = []
    failed = 0
    for request in requests:
        try:
            outcome = sfx.make(args.assets, request, force=args.force)
        except sfx.SfxError as err:
            failed += 1
            print(f"assembly sfx: {err}", file=sys.stderr)
            continue
        entries.append(outcome.entry)
        done = "reused" if outcome.reused else "made"
        if outcome.no_call:
            done = f"not made: {outcome.no_call}; {fallback_line(request.fallback, 'sound')}"
        print(f"assembly sfx: {request.id}: {done}", file=sys.stderr)
    if entries:
        print_entries(entries)
    return 1 if failed else 0


def cmd_music(args: argparse.Namespace) -> int:
    try:
        length_ms = music.timeline_length_ms(args.plan, args.assets, args.director)
        fallback = args.fallback or generate.declared_fallback(args.assets, "music", args.id)
        request = music.Request(args.id, args.brief, length_ms, not args.vocals, fallback)
        outcome = music.make(args.assets.parent, request, force=args.force)
    except music.MusicError as err:
        print(f"assembly music: {err}", file=sys.stderr)
        return 1
    done = f"{'reused' if outcome.reused else 'made'} ({length_ms / 1000:g} s)"
    if outcome.no_call:
        done = f"not made: {outcome.no_call}; {fallback_line(fallback, 'music')}"
    print(f"assembly music: {request.id}: {done}", file=sys.stderr)
    print(yaml.safe_dump({"music": [outcome.entry]}, sort_keys=False, allow_unicode=True), end="")
    return 0


def cmd_setup() -> int:
    try:
        engine.setup()
    except engine.EngineError as err:
        print(f"assembly setup: {err}", file=sys.stderr)
        return 1
    print(f"ok: engine {engine.NAME} (remotion {engine.version()}) in {engine.ENGINE_DIR}")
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
    if args.command == "render":
        return cmd_render(args)
    if args.command == "sfx":
        return cmd_sfx(args)
    if args.command == "music":
        return cmd_music(args)
    if args.command == "setup":
        return cmd_setup()
    if args.command == "capabilities":
        return cmd_capabilities(args.adapter, args.json)
    return 0
