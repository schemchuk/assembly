# 03 — Tasks

Status: approved 2026-12-04 (his "так", gate 4). Source: `docs/02-architecture.md`.

One task per branch `feat/<id>-<slug>`, one PR per task, under ~400 changed non-test lines.
Every task: `ruff check`, `pytest` (and `npm run lint` in `engines/remotion/` once it
exists) pass in CI before merge. Order follows the producer's needs: the Hivewood path first.

## T01 — Scaffold and repo hygiene

- uv package `assembly` (Python 3.12), CLI `assembly` with `--version`; ruff, pytest;
  GitHub Actions CI; README, LICENSE (MIT), NOTICE (Remotion licence note: free for an
  individual, checked 2026-12-04).
- Hygiene test (spec AC 6): fails on media files outside `samples/` and on ids from a deny
  list of known consumers' heroes, worlds and casts (list kept in `tests/`, ids only).
- **Accept:** `uv run assembly --version` prints the version; CI green; the hygiene test
  fails on a planted `.mp4` and on a planted hero id, passes on the clean tree.

## T02 — `assets/v1` contract and loader

- `schema/assets.v1.json`: heroes (SVG, part ids, rig numbers, poses), scenes (image,
  optional layers), stills, clips, voice lines (id, text, audio, optional word timings,
  optional mouth levels), sounds, profiles (aspect, resolution, fps); each asset with
  `source`, `licence`, `commercial`, `ai_generated`.
- Loader: validates, resolves paths relative to the YAML, refuses paths leaving the
  project folder, refuses assets without licence or commercial use (spec AC 4).
- Samples: a 9:16 short and a 16:9 long narrated profile with stills, clips and word
  captions (spec AC 9).
- **Accept:** every sample validates; tests for each refusal name the asset; no rendering.

## T03 — `render/v1` record

- `schema/render.v1.json` with every field of spec F4 (incl. `retimed`, failures,
  `release_blocked`, AI and third-party assets with licences); writer and reader;
  `assembly record <video> [--json]`.
- **Accept:** a written record validates; `--json` round-trips; a failure record without an
  output hash validates; plan id copied from the plan.

## T04 — Plan intake and `assembly check`

- Read `shotplan/v1` with the schema from the director's live clone (path configurable,
  major pinned, unknown major refused).
- Check plan x assets (every cast id, line id and sound the plan names exists) x adapter
  capabilities (ADR 005); `assembly capabilities --json`.
- **Accept:** the director's sample plan checks ok against sample assets; tests for a
  missing hero, a missing line, `orbit`, `overhead` each name the shot id and field;
  exit code non-zero on failure.

## T05 — Timing and lip sync

- Voice drives timing (ADR 004): shot lengths from line audio, silent shots kept,
  `retimed` list, tolerance from the plan's style (default 15%) else fail naming the shot.
- Mouth levels per frame from the line's WAV loudness (ADR 006); supplied levels win.
- Output: the resolved timeline (props JSON) for the engine.
- **Accept:** unit tests with generated WAVs: a long line stretches its shot, silent shots
  keep length, over-tolerance fails with the shot id; mouth levels match a known tone.

## T06 — Remotion engine, setup, lock and timeouts

- `engines/remotion/` (Remotion pinned to the version Hivewood runs), composition from
  the props JSON: scenes and plain cuts only for now. `assembly setup` runs `npm ci`.
- Staging dir of read-only symlinks outside both repos; render as a subprocess;
  telemetry and update checks off.
- File lock (ADR 007): second render refused as busy, `--wait` waits; per-stage timeouts
  kill the process tree and write a failure record.
- **Accept:** sample plan renders an MP4 with the right duration, size and fps; a second
  concurrent render is refused; a forced short timeout kills the render and leaves a
  failure record; nothing written outside the output path and record (spec AC 7, 8).

## T07 — Heroes and golden frames

- Generic sample hero made for this repo (CC0 SVG with the standard part ids) and scene.
- Hero component: rig, poses, blink, mouth from levels, placement by `frame.where`.
- Golden frames (ADR 009): render chosen stills, compare with `tests/golden/*.png` under a
  tolerance; a script regenerates them for a PR.
- **Accept:** golden frames for idle, talking and each pose match; a moved arm fails the
  test.

## T08 — 2D camera

- Sizes (crop and scale around the speaker or frame center), angles (`eye`, `high`, `low`,
  `dutch`, `over_shoulder`), moves (`static`, `pan`, `tilt`, `push_in`, `pull_out`,
  `zoom`, `truck`, `dolly`, `handheld` seeded, `whip_pan`), pure functions of the frame.
- **Accept:** golden frames for each size and angle and for the start, middle and end of
  each move; same frame rendered twice is identical.

## T09 — Transitions, captions, sound

- Every `shotplan/v1` transition; captions from line text verbatim (line or word by word);
  voice lines and sounds on the audio track.
- **Accept:** golden frames mid-transition; a test compares rendered caption text with the
  asset text character for character; audio track length equals video length.

## T10 — End to end and the full record

- `assembly render` ties T04-T09: check, timing, render, hashes, record (success and every
  failure stage).
- **Accept:** spec AC 2 (same frames and same record bar time and machine), AC 3, AC 5,
  AC 7 on the sample plan; failure in each stage leaves a valid record with
  `release_blocked: true`.

## T11 — Hivewood reel 002 (acceptance)

- Depends on the director's T15 (reel 002 as `script/v1` plus a checked plan) and on
  Hivewood's own tasks, done in Hivewood's window: export scenes as images, write
  `assets.yaml`, call assembly with its renderer as fallback.
- Here: fix whatever reel 002 reveals (in assembly only), and record the result.
- **Accept:** spec AC 1: reel 002 renders through assembly, more than one shot, planned
  moves and cuts, subtitles equal to Hivewood's text; the record validates; Hivewood's
  daily release ran on time that day.
- **Result (2026-12-05):** reel 002 rendered by assembly `a4f0a2a` (after #11), render
  `r-20261205T134555Z-560cdf`: 7 shots (planned `handheld`, `push_in`; `cut`, `smash_cut`,
  `match_cut`), 17.6 s, 1080x1920; `assembly check` exit 0, `assembly record --json` exit 0,
  record plan id and hash equal Hivewood's `shotplan.json`, no failures; captions equal the
  episode's six lines word for word (rebuilt timeline compared). He watched it: «ок». Only
  fix reel 002 needed here: #11. Open: the day's release (18:00 Berlin, reel 006, also
  rendered by assembly without fallback) to be seen run on time.

## After v1 (not tasks yet)

16:9 long narrated renders with stills and clips; then generation adapters (TTS, music,
image to video, free and licensed only); 3D and paid engines by proposal.
