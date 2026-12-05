# STATUS

Handoff for the next session (updated 2026-12-05).

- **Gate:** 5, code. Tasks in `docs/03-tasks.md` (T01-T11).
- **Done:** T01 (scaffold, CLI, hygiene, CI) PR #1; T02 (`assets/v1` schema, loader
  `assembly.assets.load`, samples in `schema/samples/`) PR #2; T03 (`render/v1` schema,
  `assembly.record` writer/reader, `assembly record <video> [--json]`, sample records) PR #3;
  T04 (`assembly.plan.load`, `assembly check`, `assembly capabilities`) PR #4;
  T05 (`assembly.timing.build`: voice-driven timeline, mouth levels) PR #5;
  T06 (`engines/remotion/`, `assembly setup`, `assembly render` with lock, stage timeouts,
  tree kill, record on every run; scene + plain cuts) PR #6;
  T07 (Hero component: rig, blink, lip sync, line `pose` in assets/v1.1, placement by
  `frame.where`; golden frames from `samples/`, `assembly.golden`) PR #7.
- **Repo:** public, `schemchuk/assembly` (producer's rule: craft only, no assets, renders or
  anything personal; `tests/test_hygiene.py` guards it, deny list `tests/hygiene_deny.txt`).
- **Next step:** T09 (transitions, captions, sound), branch `feat/T09-transitions-captions`.
  Every `shotplan/v1` transition; captions from line text verbatim (line or word by word);
  voice and sounds on the audio track. Accept: golden frames mid-transition, caption text
  equals asset text character for character, audio length equals video length.
  New golden frames: a third sample plan or shots added to `samples/camera.json`'s pattern
  (`assembly.golden`: `FRAMES`, `camera_frames`, `all_frames`), then
  `uv run python -m assembly.golden --update` (it rewrites all of `tests/golden/`).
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
  with more stage. Tests use their own lock via `ASSEMBLY_STATE`. Merge PRs without asking him; only the agreed cases (rules: git.md) need his OK.
