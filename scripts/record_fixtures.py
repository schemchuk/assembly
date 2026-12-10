"""Record the ElevenLabs fixtures once, by hand (G03). Real calls: they spend credits.

    uv run python scripts/record_fixtures.py --env-dir <folder with .env> --cap <credits>

Makes a few short calls with generic prompts and stops before a call once the credits used so
far reach ``--cap``. Answers land in ``tests/fixtures/elevenlabs/`` for ``FixtureGenerator``.
Never run by tests or CI.
"""

import argparse
import sys
from pathlib import Path

from assembly.generate import (
    ElevenLabsGenerator,
    GenerationError,
    Generator,
    RecordingGenerator,
    read_key,
)

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "elevenlabs"
# (name, call): generic prompts, the shortest lengths the API takes.
REQUESTS = (
    ("knock", lambda g: g.sound("a soft wooden knock", duration_s=1.0, loop=False)),
    ("wind", lambda g: g.sound("gentle wind in leaves", duration_s=2.0, loop=True)),
    ("bed", lambda g: g.music("calm folk bed, slow", length_ms=3000, instrumental=True)),
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env-dir", type=Path, required=True, help="folder holding the .env")
    parser.add_argument("--cap", type=float, required=True, help="credits to stay within")
    args = parser.parse_args()
    try:
        real = ElevenLabsGenerator(read_key(args.env_dir))
        generator: Generator = RecordingGenerator(real, FIXTURES)
        spent = 0.0
        for name, call in REQUESTS:
            if spent >= args.cap:
                print(f"stopped before {name}: {spent} credits used, cap {args.cap}")
                break
            made = call(generator)
            spent += made.credits
            print(f"{name}: {made.credits} credits ({made.plan}), {len(made.audio)} bytes")
    except GenerationError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    print(f"done: {spent} credits of cap {args.cap}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
