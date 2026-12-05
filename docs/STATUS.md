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
- **Next step:** T08 (2D camera: sizes, angles, moves as pure functions of the frame, golden
  frames for each), branch `feat/T08-camera`. Heroes are placed on the full stage in
  `engines/remotion/src/stage.ts`; the camera crops and scales that stage. New golden
  frames: add them to `FRAMES` in `src/assembly/golden.py`, then
  `uv run python -m assembly.golden --update`; T08 will move today's frames (all `wide`),
  so their update belongs in its PR. Run `uv run assembly setup` once per clone.
  The director's clone: `~/.local/share/director`, or `ASSEMBLY_DIRECTOR` (CI checks it
  out into `.director`).
- **Notes:** `schema/samples/` validate with `check_files=False`; real generic
  files live in `samples/` (CC0). `setup-uv` has no moving major tag: pin full
  versions. Plan `sound` text maps to a sound id (lower case, `-`).
  Record: `third_party` means licence is not `own`; `machine` is the host name,
  written only into the consumer's folder. Timing: voice only stretches shots, never
  shortens; voice WAVs must be 16-bit PCM; timeline paths stay relative to the assets YAML. Render: staging copies files read-only into the system temp dir (Remotion's server
  refuses symlinks; architecture part 10 updated); the scene is the first in the assets or
  `--scene`. Heroes: a plan names no pose, so a consumer's `assets.yaml` puts each
  line's gesture into its voice line `pose` (Hivewood's line actions, for T11). Tests use their own lock via `ASSEMBLY_STATE`. Merge PRs without asking him; only the agreed cases (rules: git.md) need his OK.
