# STATUS

Handoff for the next session (updated 2026-12-26, T25 done).

- **T25 (2026-12-26, producer):** captions never cover a face; the camera keeps heads below
  them (architecture part 6). Needed from consumers: nothing, the next render has it once the
  live clone is pulled; a reel already rendered needs a new render.

- **Cycle 3 (2026-12-10):** drawn-art rigs, movements, layered scenes (issue #16). Gates 1-4
  closed by his "так"; tasks `T12`-`T18` in `docs/03-tasks.md`. **T12 done** (`assets/v1.5`: hero
  `parts`/`points`/`moves`, optional layer `depth`; samples `samples/assets-rig.yaml`,
  `heroes/rig-human.svg`, `scenes/layers/`; PR #32). **T13 done** (movement interpreter `engines/remotion/src/move.ts`, assets
  `acts`, `walk` in capabilities, check names a movement a hero cannot play; golden `walk-1`..`walk-5`;
  PR #33). **T15 done** (layered scenes: profile `parallax`,
  `camera.layer(depth)`, golden `layers-*`; PR #34). **T14 done** (acts `from`/`to`: a hero crosses
  the frame, eased, head kept whole; record `render/v1.2` `acts`; golden `cross-*`; PR #35).
  **T19 done** (render removes its Remotion bundle from /tmp; PR #36). **T20 done** (his word: no
  crab walks: hero `facing: front` + `views` `side`/`back`, picked by the crossing's direction,
  check names a missing view, `capabilities` lists `views`; golden `views-*`). **T16 done** (#38). **T17 done** (#39). **T18 done** (quadruped sample, golden `quad-*`, `rig_features` `quadruped`, pilot accepted: see T18; PR open). **Cycle 3 is complete.** Needed from the consumer (Hivewood, not done from here): (1) write `acts` for walkers and the four-legged hero in `assets.yaml`: episode 013 has none, so nothing walks in the assembly render (director `moves` with `from`/`to` in the plan); (2) wire `rig.points[part].parent` (the trident follows the hand) and `rig.points[part].own` (the tail swishes standing); (3) optional: a true four-beat walk for its four-legged hero (its legs go in diagonal pairs); (4) its `style.yaml` is drawn since T49, so its classic daily path is only checked by assembly's golden frames. Older note: T18 needed the
  consumer's pilot (Hivewood T43).
- **Gate:** 5, code. Tasks in `docs/03-tasks.md` (T01-T11; cycle 2 `G01`-`G07`).
- **Cycle 2 (2026-12-10):** generated sound effects and music through ElevenLabs (issue #15;
  heads-up #16 is not in it). Gates 1-4 closed by his "так"; spec, architecture part 15 and
  ADR 011-013 in `docs/`. He is on the paid ElevenLabs plan (Starter); the key is in his
  `.env` (git-ignored; never read it, never print it). Real API calls only to record test
  fixtures (G03), after his "так" on a credit cap; CI never calls the network.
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
  assets/v1.2, voice and sounds on an audio track as long as the video) PR #9;
  T10 (end to end: same plan and assets give the same video bytes and record bar
  `record.RUN_FIELDS`; every stage failure, stage timeout or unplanned error leaves a valid
  record) PR #10.
  Issue #11 (reel 002: captions mid-frame, heads cut) PR #12: captions in the safe area,
  upper band by default (profile `captions_at: top | bottom`, assets/v1.3); the subject
  keeps headroom and its whole head, other heroes whose head the edge would cut are left
  out of the shot; optional rig `head_width` (default 0.7 of the neck height). Live clone
  pulled. Hivewood reruns `hivewood build episodes/002-20261201`; its `assets.yaml` needs
  nothing new.
- **Repo:** public, `schemchuk/assembly` (producer's rule: craft only, no assets, renders or
  anything personal; `tests/test_hygiene.py` guards it, deny list `tests/hygiene_deny.txt`).
- **Consumer guide:** `docs/consumers.md` (what a project does to switch; one task per part).
- **T11 (2026-12-05):** Hivewood closed T32-T36 (issue #13); reel 002 rendered through
  assembly meets spec AC 1 (result in `docs/03-tasks.md` T11; he said «ок»). The director
  now takes a project's sounds (`--sounds`, director#22), so plan sounds are the
  project's own. Hivewood's daily cycle renders through assembly, own render as fallback.
- **Cycle 2 done:** G01 (`agents/skills/`: ElevenLabs `sound-effects` and `music` skills at
  `19f67eb4`, text only, pinned by `tests/test_vendored_skills.py`; `agents/` is excluded from
  ruff so the files stay byte for byte) PR #20; G02 (assets/v1.4: `music`, `fallback`; sidecar `gen/v1` in
  `schema/gen.v1.json`, `assembly.sidecar`; loader rules of ADR 012; `render/v1.1` fields
  `generated`, `fallbacks`, `cost_credits` in the schema only, the writer fills them in G06) PR #22;
  G03 (`assembly.generate`: `Generator` with ElevenLabs, fixture and recording
  implementations, key from the consumer's `.env` only, WAV + sidecar; `tests/conftest.py`
  blocks the network; real fixtures in `tests/fixtures/elevenlabs/` recorded 2026-12-10 by
  `scripts/record_fixtures.py`) PR #24. The key is in assembly's own `.env` (it needs
  Sound Effects, Music and User read). The subscription counter does not move per call, so
  sidecar `credits` is 0.0 (his word: do not count money).
  G04 (`assembly sfx`, `assembly.sfx`: id, `--prompt`, `--duration`, `--loop`, `--force`, `--list`
  sound list; reuse by id with no call and no key read; prints the `sounds:` entry) PR #26;
  G05 (`assembly music --plan --assets --brief [--id] [--vocals] [--force]`, `assembly.music`: length
  from the timeline's total, `generate.save(fit_s=)` cuts the mp3 decode's padding, refuses over
  600 s or under 3 s, reuse by id with no call; prints the `music:` entry) PR #28.
  G06 (`assembly.mix`: the bed with ducking from the timeline, fallbacks of missing generated
  files, `generated` / `fallbacks` / `cost_credits` in the record, now `render/v1.1`;
  `assembly check` warns about missing generated files) PR #30.
- **Cycle 4 (2026-12-12, the beekeeper factory, its M7, ADR 013):** **T21 done** (a shot's
  `place`, `shotplan/v1.3`, draws the scene of that id; check names a place with no scene;
  golden `places-p1|p2`; PR #41). The factory's place ids must be scene ids in its `assets.yaml`.
  **T22 done** (a flying hero: no `leg*` parts + movement `fly`; hovers standing, flies across on
  an arc, shadow on the ground; `walk` on a legless hero refused; golden `fly-*`; PR #42).
  The factory's bee: wings as an `own` movement, `fly` a small `lift` bob (guide part 3).
- **Cycle 5 (2026-12-18, producer T49):** **T23 done** (`assembly.quota`: before every
  `assembly sfx` / `assembly music` call the folder's `left` in the producer's
  `eleven-quota/v1` file, minus its sidecars since `updated`; no call, and every API refusal,
  ends in the asset's `fallback` with exit 0; sidecar `gen/v1.1` with `credits_measured`, the
  counter read for up to 120 s; guide `docs/consumers.md` part 4). Hivewood T73 and
  history-en can now generate by quota.
- **Next step:** cycle 5 has no task left in `docs/03-tasks.md`; next work from the producer
  (`../producer`) or the consumers' reports.
- **Older next step (cycle 2):** G07 (needs Hivewood's own tasks in its window first), one task
  per window. Older next step, still open: see the day's release (18:00 Berlin, reel 006, rendered by assembly, no
  fallback) run on time; then tick T11's last clause and close issue #13. After that v1 is
  done: next work comes from the producer (`../producer`), or from what consumers report.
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
  `src/captions.ts` under Node (type stripping, Node >= 22.18). Engine render: `engines/remotion/render.mjs`
  (WAV, then PNG frames piped into ffmpeg, x264 on 4 threads, bitexact), not `remotion
  render`, whose raw-frame path differs by a few pixels per run (architecture part 10). Tests use their own lock via `ASSEMBLY_STATE`. Merge PRs without asking him; only the agreed cases (rules: git.md) need his OK.
- **T24 (2026-12-23):** a plan `sound` that is not a sound id (Hivewood 023-025: Cyrillic
  descriptions) is refused by name in `check` / `render`, never `KeyError: ''`; `assembly
  music` makes the bed anyway. Needed from Hivewood (not done from here): its plans must carry
  its sound ids (director `sounds`), else every assembly render falls back to its own render.
