# STATUS

Handoff for the next session (updated 2026-12-05, after T09).

- **Gate:** 5, code. Tasks in `docs/03-tasks.md` (T01-T11).
- **Done:** T01 (scaffold, CLI, hygiene, CI) PR #1; T02 (`assets/v1` schema, loader
  `assembly.assets.load`, samples in `schema/samples/`) PR #2; T03 (`render/v1` schema,
  `assembly.record` writer/reader, `assembly record <video> [--json]`, sample records) PR #3;
  T04 (`assembly.plan.load`, `assembly check`, `assembly capabilities`) PR #4;
  T05 (`assembly.timing.build`: voice-driven timeline, mouth levels) PR #5;
  T06 (`engines/remotion/`, `assembly setup`, `assembly render` with lock, stage timeouts,
  tree kill, record on every run; scene + plain cuts) PR #6;
  T07 (Hero component: rig, blink, lip sync, line `pose` in assets/v1.1, placement by
  `frame.where`; golden frames from `samples/`, `assembly.golden`) PR #7;
  T08 (2D camera: sizes, angles, moves) PR #8;
  T09 (every transition, captions verbatim line or word by word via profile `captions` in
  assets/v1.2, voice and sounds on an audio track as long as the video) PR #9.
- **Repo:** public, `schemchuk/assembly` (producer's rule: craft only, no assets, renders or
  anything personal; `tests/test_hygiene.py` guards it, deny list `tests/hygiene_deny.txt`).
- **Next step:** T10 (end to end and the full record), branch `feat/T10-end-to-end`.
  `assembly render` ties T04-T09: check, timing, render, hashes, record on success and on
  every failure stage. Accept: spec AC 2 (same frames and same record bar time and machine),
  AC 3, AC 5, AC 7 on the sample plan; a failure in each stage leaves a valid record with
  `release_blocked: true`. Golden frames: `assembly.golden` (`FRAMES`, `camera_frames`,
  `transition_frames`, `all_frames`), `uv run python -m assembly.golden --update` rewrites
  all of `tests/golden/`; a failed golden test in CI uploads what it rendered
  (artifact `rendered-frames`).
  Run `uv run assembly setup` once per clone. The director's clone:
  `~/.local/share/director`, or `ASSEMBLY_DIRECTOR` (CI checks it out into `.director`).
- **Notes:** `schema/samples/` validate with `check_files=False`; real generic
  files live in `samples/` (CC0). `setup-uv` has no moving major tag: pin full
  versions. Plan `sound` text maps to a sound id (lower case, `-`).
  Record: `third_party` means licence is not `own`; `machine` is the host name,
  written only into the consumer's folder. Timing: voice only stretches shots, never
  shortens; voice WAVs must be 16-bit PCM; timeline paths stay relative to the assets YAML. Render: staging copies files read-only into the system temp dir (Remotion's server
  refuses symlinks; architecture part 10 updated); the scene is the first in the assets or
  `--scene`. Heroes: a plan names no pose, so a consumer's `assets.yaml` puts each
  line's gesture into its voice line `pose` (Hivewood's line actions, for T11). Camera: the
  subject is the first speaker in frame, else the first hero listed; a plan names no move
  direction, so `pan`/`truck` go left to right, `tilt` up, `whip_pan` comes from the side
  with more stage. Transitions: `end` only on the last shot (check);
  joins never move frames (architecture part 13). Captions: Noto Sans Bold from npm
  (OFL, NOTICE); the caption layer has `will-change: transform` so Chrome draws grey, not
  LCD, anti-aliasing (CI drew colour fringes otherwise); `scripts/captions.mjs` runs
  `src/captions.ts` under Node (type stripping, Node >= 22.18). Tests use their own lock via `ASSEMBLY_STATE`. Merge PRs without asking him; only the agreed cases (rules: git.md) need his OK.
