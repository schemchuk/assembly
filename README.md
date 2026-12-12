# assembly

The assembly step of a small AI video studio. It takes a checked **shot plan** (`shotplan/v1`,
written by the [director](https://github.com/schemchuk/director)) and a project's own assets
(heroes, scenes, voice lines, sounds) and renders the video shot by shot: shot sizes, camera
moves, transitions, captions. One adapter per engine, shared by every project of the studio;
the first engine is [Remotion](https://www.remotion.dev/) 2D.

## Why

A shot plan is stage and camera terms, no pixels. It only becomes a better video when
something renders it shot by shot. Each project used to render from its own timeline with one
fixed frame per scene; assembly does that step once, for all of them, and fails loudly with
the shot id when a plan asks for something its engine cannot shoot, instead of quietly
simplifying it.

## How it works

- **Contracts:** `assets/v1` (a project describes its heroes, scenes, voice and sounds as files
  in its own folder, each with source, licence, commercial use and an AI flag) and `render/v1`
  (a record next to every video, also on failure). The `shotplan/v1` schema stays the
  director's.
- **check:** plan x assets x engine capabilities, before any frame is drawn.
- **render:** voice drives the timing, mouth levels come from the line audio, the Remotion
  engine draws the frames; one render per machine, every stage under a timeout.
- **Read only:** assets are read in place; assembly writes only the video and its record.

Design: [docs/01-spec.md](docs/01-spec.md), [docs/02-architecture.md](docs/02-architecture.md),
decisions in [docs/decisions/](docs/decisions/), tasks in [docs/03-tasks.md](docs/03-tasks.md).

## Status

Under construction: package, CLI and repo hygiene (T01); the `assets/v1` contract
([schema/assets.v1.json](schema/assets.v1.json), samples in [schema/samples/](schema/samples/))
and its loader `assembly.assets.load` (T02); the `render/v1` record
([schema/render.v1.json](schema/render.v1.json)), written next to every video and printed by
`assembly record <video> [--json]` (T03); plan intake and
`assembly check <plan> <assets>` against the engine's `assembly capabilities [--json]` (T04);
voice-driven timing and lip sync `assembly.timing.build` (T05); the Remotion engine in
[engines/remotion/](engines/remotion/), installed by `assembly setup`, and
`assembly render <plan> <assets> -o <video> [--wait S] [--timeout S]`: one render per
machine, every stage under a timeout, a record on every run (T06); heroes on the scene: SVG
rig, blink, lip sync, the line's pose (`talking`, `point`, `shrug`, `laugh`, `idle`), placed
by the plan's `frame.where`, checked by golden frames (T07); the 2D camera: every size,
angle and move of the plan, parallax, seeded handheld, whip blur (T08); every transition of
the plan, captions from the lines' own text (whole or word by word, profile `captions`,
assets/v1.2), voice and sounds on an audio track as long as the video (T09); captions in
the frame's safe area, top or bottom by profile `captions_at`, and no hero's head cut by
the frame edge (assets/v1.3, issue #11); a line over three rows comes in pages, one after
another, so it never runs down over a face. Next: the full record of every stage (T10).

## Develop

```
uv sync
uv run assembly setup     # the engine: npm ci from the lockfile, its headless browser
uv run assembly --version
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

Tests read the `shotplan/v1` schema from a clone of
[schemchuk/director](https://github.com/schemchuk/director): `~/.local/share/director` by
default, or the folder in `ASSEMBLY_DIRECTOR`.

Golden frames: [samples/](samples/) holds a generic hero, scene, voice, sound and three plans made for
this repo (CC0-1.0); chosen stills of it are compared with [tests/golden/](tests/golden/). A change
that is meant to move pixels ships the new frames in its PR:

```
uv run python -m assembly.golden            # compare and print each frame's difference
uv run python -m assembly.golden --update   # rewrite tests/golden/
```

This repo holds craft only: no consumer's heroes, scenes, renders or anything personal. A test
fails on media files outside `samples/` and `tests/golden/` and on known consumers' ids
(`tests/hygiene_deny.txt`).

## Licence

MIT, see [LICENSE](LICENSE). Third-party notes in [NOTICE](NOTICE).
