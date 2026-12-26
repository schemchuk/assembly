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

## Cycle 2: generated sound and music (issue #15)

Status: approved 2026-12-10 (his "так", gate 4 of cycle 2). Source: spec cycle 2,
architecture part 15, ADR 011-013. Ids `G01`..`G07` (the `T` ids stay free for the drawn-art
track of issue #16). Same rules as above: one task per branch `feat/<id>-<slug>`, one PR,
under ~400 changed non-test lines, CI green. No test calls the network. The first real
ElevenLabs call (G03) needs his "так" on a credit cap; he gave the key in the consumer's
`.env`, never in this repo.

## G01 — Vendored skills

- `sound-effects` and `music` of `elevenlabs/skills` at commit `19f67eb4` into
  `agents/skills/` (text and MIT licence only), listed in NOTICE with the commit; the usual
  safety check read of every file before it lands (no scripts that run, no network
  instructions beyond the documented API).
- **Accept:** the two folders and licence are present and match the pinned commit; a test
  fails if another skill of that repository or an executable file appears under them; the
  hygiene test still passes.
- **Result (2026-12-10):** five files and the licence under `agents/skills/`, all read first:
  docs only, no scripts; the install steps they mention (`npx onboard`, `curl | sh`) are not
  run here (NOTICE says so). `tests/test_vendored_skills.py` pins files and SHA-256.

## G02 — `assets/v1.4` and `render/v1.1`

- `music` entry `{id, audio, gain_db, duck_db, fade_s, start_s, end_s}` with rights fields;
  `fallback` on `sound` and `music`; sidecar `<name>.gen.json` schema (source, model, prompt,
  parameters, plan, date, credits, SHA-256, licence). Loader rules of ADR 012. Record
  `render/v1.1` (additive): `generated`, `fallbacks`, `cost_credits`. Samples validate.
- **Accept:** v1.0-v1.3 assets still load; a generated file without a sidecar, a sidecar
  with `ai_generated: false`, a sidecar whose hash differs from its WAV, and an entry
  without a licence are each refused naming the asset; a v1.1 record validates and an
  old record still reads.
- **Result (2026-12-10):** a generated entry is one whose file has a sidecar, or whose source
  starts with `elevenlabs`, or whose path lies in a `generated` folder. `fallback` names
  another sound of the project. Sidecar read side: `assembly.sidecar`; the writer is G03.
  `record.CONTRACT` stays `render/v1` until G06 writes the new fields.

## G03 — Generation core and fixtures

- Interface `Generator` (sound, music) with an ElevenLabs implementation (`elevenlabs` SDK)
  and a recorded-fixture implementation; key read only from the consumer's `.env` (no key:
  clear error, nothing done); sidecar writer; mp3 or PCM output to 16-bit PCM WAV; a guard
  that makes any unmocked network call fail a test.
- Fixtures: a few short real calls recorded once into `tests/fixtures/` (generic prompts,
  a few cents of credits, his "так" on the cap first).
- **Accept:** with fixtures a prompt gives a valid WAV and sidecar; no `.env` gives the
  error and writes nothing; the key never appears in a sidecar, log or exception text
  (test greps for it); a test that calls the real client fails.
- **Result (2026-12-10):** three real calls recorded (knock, wind loop, 3 s bed; mp3_44100_128,
  plan starter), replayed by tests into valid WAV and sidecar. Credits read as 0.0: the
  subscription counter does not move per call, and he said not to count money. Licence terms
  checked and recorded in NOTICE.

## G04 — `assembly sfx`

- `assembly sfx <id> --prompt ... [--duration] [--loop] [--assets DIR] [--force]`; reuse of
  an existing id with a matching prompt makes no call; prints the `sounds:` YAML entry;
  `--list` reads a consumer's sound list and makes each missing sound once.
- **Accept:** second run with the same id makes zero calls; a changed prompt without
  `--force` refuses; the WAV passes the timing stage's 16-bit PCM check; a generation error
  exits non-zero, writes nothing partial and is not retried silently.

## G05 — `assembly music`

- `assembly music --plan P --assets A --brief "mood, tempo" [--force]`: length from the
  timeline's total, instrumental on by default, optional cue points; refuses a length over
  the API's limit with a clear message (looping comes later); prints the `music:` entry.
- **Accept:** the bed's length equals the timeline's within a frame; the brief and length
  are in the sidecar; same id and brief reuse the file with no call.

## G06 — Render: bed, ducking, fallbacks, record

- Engine audio stage mixes the bed with the ducking envelope of ADR 013 (windows from the
  timeline), fades and `start_s` / `end_s`; missing generated sound or bed falls back
  (`fallback` sound, else none) and is named in `fallbacks`; `generated` and `cost_credits`
  in the record; `assembly check` warns about missing generated files.
- **Accept:** same plan and assets render to the same bytes twice (T10 holds with a bed);
  audio length equals video length; measured bed level is lower under a voice line than
  between lines by about `duck_db`; with the bed file removed the render succeeds, exits 0
  and the record names the fallback and reason; the render makes no network call and runs
  with no key.

- **Result (2026-12-10):** `assembly.mix` runs on the timeline before staging. The bed is the
  first `music` entry; its gain per frame is a pure function of the voice windows (down to
  `duck_db` over 0.15 s ending as a line starts, back up over 0.5 s after it, linear in dB;
  fades linear in amplitude), written into the props as `music.gains` and applied by the
  engine through `Html5Audio volume`. A generated sound or bed whose file is absent (the
  loader no longer refuses it) plays its `fallback` chain's first present sound, else is
  skipped; `fallbacks` names each with the reason. `generated` is read from the sidecars of
  the files that play, `cost_credits` their sum; the record is `render/v1.1` (assets whose
  file is absent are not listed). `assembly check` prints `warning:` lines and still exits
  0. Measured in the test: a 12 dB duck reads as 12.0 dB in the output audio. Several
  `music` entries: only the first plays.

## G07 — Hivewood acceptance

- Depends on Hivewood's own tasks in Hivewood's window (its nine sounds listed for `sfx`, a
  music brief, `assets.yaml` entries added). Here: fix whatever the run reveals, in assembly
  only, and record the result.
- **Accept:** spec criterion 15: a Hivewood reel renders with its nine sounds made by
  `assembly sfx` and a music bed under the voice; the record lists every generated file with
  its licence and `ai_generated: true`; the daily release ran on time; credits used are in
  the record.

## After v1 (not tasks yet)

16:9 long narrated renders with stills and clips; then generation adapters (TTS, music,
image to video, free and licensed only); 3D and paid engines by proposal.

## Cycle 3: drawn-art rigs, movements and layered scenes (issue #16)

Status: approved 2026-12-10 (his "так", gate 4 of cycle 3). Source: spec cycle 3, architecture
part 16, ADR 014. Ids `T12`..`T18`. Same rules as above: one task per branch
`feat/<id>-<slug>`, one PR, under ~400 changed non-test lines, CI green, no network in tests.
The consumer is Hivewood (its T51 writes the new assets; its T43 is the pilot). Samples are
generic CC0 rigs made in this repo, never a consumer's heroes.

## T12 — `assets/v1.5`: rig-driven parts and points
- **Done** (2026-12-10, PR #32).
- `hero.parts`, `hero.points`, `hero.moves` and `scene.layers` in the schema and the loader;
  a hero without them loads as before; unknown or duplicate part ids, a point that a listed
  movement needs but is missing, and a layer file that does not exist fail by name.
- Generic sample human rig (CC0 SVG, hip and knee points) and sample layered scene.
- **Accept:** old samples and cycle 1-2 golden frames unchanged; the new sample loads; each
  bad case fails with a clear message.

## T13 — The movement interpreter and `walk`
- **Done** (2026-12-10, `feat/T13-walk-interpreter`). Shape: assets entry `acts: [{hero, move,
  shot, at?, length?}]` (the plan stays unchanged; T14 adds `from`/`to` to it); `move.ts` blends
  the phases with an eased step and closes a loop; `capabilities.movements`; walk needs a `leg*`
  part. Golden: `walk-1`..`walk-4`, and `walk-5` rendered and compared equal to `walk-1`.
- Depends on: T12. The Hero component reads the hero's parts, points and movement phases
  (blend, loop); `walk` on the sample rig; `assembly capabilities --json` lists `walk`;
  `assembly check` names a movement a hero does not list.
- **Accept:** golden frames of the four walk phases; the fifth phase equals the first; a
  hero without legs asked to walk is refused by name before the render.

## T14 — A hero crosses the frame
- **Done** (2026-12-10, `feat/T14-cross-frame`). Shape: an `acts` entry may carry `from` and
  `to`, two `where` words (both or neither; `off_screen` is not one); the hero stands at `from`
  before the act, moves with an eased step (slow in, slow out) over its frames, stands at `to`
  after; a leftward crossing draws the hero mirrored. The camera frames the stage with the hero
  half way and steps back until its whole head is in frame at both ends (headroom as before).
  The record (`render/v1.2`) lists the entries as `acts`. Golden: `cross-c1-*` (left to right)
  and `cross-c2-*` (right to left), `start|mid|end` (`samples/cross.json`,
  `assets-cross.yaml`); cycle 1-3 golden frames unchanged.
- Depends on: T13. The assets entry with `from`, `to`, start and length; eased position
  while the movement plays; the framing rules (head room, whole head) hold during the move.
- **Accept:** a golden clip frame set of a hero walking from `left` to `right`; the record
  notes the entry; a missing `where` word fails by name.

## T15 — Layered scenes and parallax
- **Done** (2026-12-10, `feat/T15-layers-parallax`). Shape: the scene draws `layers` far to
  near, each on the whole canvas with its own camera view; a layer at depth d moves with the
  heroes less by `parallax * d` (profile `parallax`, 0..1, default 0.5: the far layer then
  moves like the flat scene did). Only on `truck`, `dolly`, `push_in`, `pull_out`; other
  moves carry every layer with the heroes. Layers without depth step equally (render
  `scene_of`). Golden: `layers-push_in-mid|end`, `layers-truck-mid|end`
  (`samples/layers.json`, `assets-layers.yaml`). A scene without layers goes to the engine as
  before: all cycle 1-2 golden frames unchanged. `walk-1`..`walk-5` were re-rendered: the
  sample rig's scene now draws its three layers (sky, hills, ground) instead of the ground only.
- Depends on: T12. The scene stacks `layers`; the camera move offsets each by depth
  (`parallax` profile number, default small, 0 off); a scene with only a still is unchanged.
- **Accept:** golden frames of a layered scene under `push_in` and `truck`; a still-only
  scene renders byte-identical to before.

## T16 — More movements
- **Done** (2026-12-11, `feat/T16-more-movements`). `wave`, `sit`, `carry`, `look_around`, `hands_on_hips`, `head_shake` are listed by `capabilities` and need the parts they turn (`MOVEMENT_NEEDS`); `check` still refuses an unlisted one. Three things the consumer's rig asked for, all data: a part may name a `parent` in `rig.points` (a shin follows its leg's turn about the leg's pivot, then bends about its own: sit with bent knees); a phase may give `turn` (-1..1, the head narrows and shifts, eyes and mouth go further); a hero SVG group with id `shadow` stays on the ground while the figure goes up or down. Sample: `samples/assets-moves.yaml`, `samples/moves.json`, `samples/heroes/rig-human-knees.svg`; golden `moves-<move>-a|b` (twelve frames, the other 81 unchanged). Not done here: a one-shot (`loop: false`) sit that eases in.
- Depends on: T13. `wave`, `sit`, `carry`, `look_around`, `hands_on_hips`, `head_shake` run
  from data on the sample rig; capabilities list them; `check` refuses an unlisted one.
- **Accept:** one golden frame set per movement on the sample rig.

## T17 — Rig features: held part, own-animation part
- **Done** (2026-12-11, `feat/T17-held-own-parts`). Held part: a part with a `parent` in `rig.points` follows the parent's turn (the movement's, else the gesture's) even when no movement turns it, so a prop stays in the hand while the arm swings; it needs no pivot of its own. Own animation: `rig.points[part].own` names a looped movement of the hero that turns that part all the time, standing or walking (the shot's frame drives it, added to what a playing movement does with it); the loader names an own movement the hero lacks, one that does not loop or does not turn the part, and a part without a pivot. `capabilities --json` lists `rig_features`: `held_part`, `own_animation`. Sample `samples/assets-parts.yaml` + `parts.json` + `heroes/rig-human-prop.svg`; golden `parts-held-a|b`, `parts-own-a|b` (the other 93 unchanged). The quadruped is T18.
- Depends on: T13. A part marked `holds` stays put while the arm moves; a part with its own
  movement (a tail) animates independently of the playing movement.
- **Accept:** a golden pair: a held part stays aligned under `walk`; the own-animation part
  sways while the hero stands and while it walks.

## T18 — Quadruped rig and acceptance on the consumer's pilot
- Depends on: T14, T15, T17 and the consumer's T51, T43. A four-beat walk from data
  (`leg-front-a/b`, `leg-back-a/b` style ids are the consumer's; here a generic sample);
  then the consumer's drawn pilot reel renders through assembly and by its own renderer,
  and the walk agrees in golden frames. Record the result here.
- **Accept:** spec criteria 17-20; the four beats distinct and looped; the daily release
  of the consumer in its classic style unchanged.
- **Done in assembly** (2026-12-11, `feat/T18-quadruped`). Generic quadruped sample: `samples/heroes/rig-quadruped.svg` (parts `leg-hind-near|far`, `leg-fore-near|far`, `body`, `head`, `tail`), `samples/assets-quadruped.yaml`, `samples/quadruped.json`; a four-beat walk from data (each leg one quarter cycle after the one before, so the four stances and the four legs' series all differ) and a tail with `own: swish`. `capabilities --json` lists `rig_features` `quadruped`; the loader names a four-legged hero (four or more `leg*` parts) whose `walk` leaves a leg still. The engine needed no change: parts, pivots, `parent` and `own` (T12-T17) already draw it. Golden `quad-1`..`quad-5` (`quad-5` equals `quad-1`: closed loop; the other 97 frames byte-identical).
- **Acceptance on the consumer's pilot** (2026-12-11, Hivewood episode 013-20261211, read only, rendered from a scratch copy):
  - Criterion 17: the consumer's four-legged hero (kind quadruped; `rig.drawn.yaml` -> `assets.yaml`) loads and passes `assembly check`; the episode's record is `render/v1.2`, status ok, no fallbacks. **But the episode's `assets.yaml` has no `acts` and the plan no `moves`: no hero walks in the shipped 013.** With an `acts` entry added in the scratch copy (its `walk` in shot `s4`, `from: left` `to: right`) assembly draws his side view crossing with all four legs swinging and the tail; the own render draws the same walk-in. The walk numbers are the same in both (side and front phases of `assets.yaml` equal `rig.drawn.yaml`, checked). Frames are **not pixel-equal**, as Hivewood's T54 already noted: assembly frames the plan's shot size with parallax, the own render the whole stage, so the golden comparison is of the walk phases and of the legs' pose per phase, not of pixels. Pixel-golden frames of a quadruped walk live here, on the generic sample.
  - Criterion 18: all 97 earlier golden frames and records unchanged. 19: a leg left still, a movement or part the engine cannot draw is named by `assembly check`. 20: layered parallax frames unchanged (T15).
  - Criterion on the daily release: classic path = the cycle 1-2 frames, byte-identical. Note: Hivewood's `characters/style.yaml` is already `drawn` since its T49, so the daily release is drawn now; the classic path was checked by its golden frames, not by a daily build.
  - The consumer's hero walks in **diagonal pairs** (front-a with back-b), so the four phases are four stances but only two leg patterns; a true four-beat walk is the sample's. Fine for assembly (data); a Hivewood art decision.

## T19 — A render leaves no bundle behind
- **Done** (2026-12-10, PR #36). Why: every render and every still run left
  a Remotion webpack bundle (~45 MB) in `/tmp`; a day of test renders filled the 7.5 GB tmpfs
  (167 folders) and stopped the work. `render.mjs` and `stills.mjs` now remove their bundle in
  `finally`, success or failure. The machine's own sweep (`~/.local/bin/cache-clean`) runs
  hourly for anything a killed run leaves (older than 2 h), not daily.
- **Accept:** after a golden-frame render no `remotion-webpack-bundle-*` is left in the temp
  dir that run used.

## T20 — Views of a hero: no crab walks (his word 2026-12-10)
- **Done** (2026-12-10, `feat/T20-hero-views`). His word: heroes walk forward, back, left and
  right, not sideways like crabs. A hero drawn facing the viewer slid sideways across the frame
  (T14). Shape: a hero may say `facing: front` and list `views` (`side`, looks right, drawn mirrored
  when it walks left; `back`), each an SVG with its own rig, parts and movements (the viewbox
  equals the hero's). While a crossing act plays the engine draws the view its direction shows
  (`view_of`: across the frame `side`, toward the viewer the hero itself, away `back`); standing,
  the hero's own art. A hero with `facing: front` and no view for the direction fails the
  check by name; a hero without `facing` is drawn as before. `capabilities --json` lists `views`.
  Golden: `views-v1|v2|v3-mid|end` (`samples/views.json`, `assets-views.yaml`,
  `heroes/rig-human-side.svg`, `rig-human-back.svg`); cycle 1-3 golden frames unchanged.
- Depends on: T14. The consumer (hivewood T53 draws the views, T54 writes them).
- **Accept:** golden frames of a side, a toward-viewer and an away walk; a missing view, a view
  without the movement and a view with another viewbox fail by name.

## Cycle 4: the beekeeper factory as the second consumer (factory ADR 013)

Status: approved 2026-12-12 (his "так" to the producer's plan for the factory, its spec F8,
roadmap M7). Same rules as above. The consumer is the beekeeper factory
(`~/VS_Code_projects/beekeeper-ai-integrator`, its T51-T54); samples stay generic CC0.

## T21 — A scene per shot
- **Done** (2026-12-12, `feat/T21-scene-per-shot`). Timing keeps a shot's `place`; `dress` gives
  that shot the scene of the same id (`render.with_place`, layers and depth as T15), the engine
  draws `shot.scene` else the timeline's; `--scene` stays the default of shots without a place.
  `assembly check` names `shot '<id>': place: no scene '<place>' in the assets`. The plan
  schema is read from the director's clone as always (ADR 008), not copied. Sample
  `samples/places.json` + `assets-places.yaml`; golden `places-p1|p2` (the other 102 unchanged).
- Depends on: director T20 (`shotplan/v1.3`, a `place` per shot; copy of its schema pinned).
- Today a render draws one scene under every shot (`render.pick_scene`: `--scene`, else the
  first). Change: a shot with a `place` is drawn on the scene of that id in `assets.yaml`
  (layers and parallax as T15); a shot without one keeps today's choice. `assembly check`
  names a place with no scene. A cut between two places is a plain cut of the plan's
  transition; heroes keep their `frame` places.
- **Accept:** golden frames of a two-shot plan on two scenes; a plan without places renders
  byte-identical to before (all earlier golden frames unchanged); a missing scene fails by name.

## T22 — A flying hero
- **Done** (2026-12-12, `feat/T22-flying-hero`). A hero with no `leg*` parts that lists `fly` is a
  flyer (`move.flies`): with no act it plays `fly` all the time (`hoverAt`, offset by a hash of its
  id); an act with move `fly` and `from` / `to` rises 8 % of the frame height half way along a sine
  arc (`stage.ts` `ARC`), its `shadow` group kept on the ground (`Spot.air`); the camera's
  `reach` takes the top of the arc. The loader names `move 'walk' needs a leg part; a hero without
  legs flies (move 'fly')`; `capabilities` lists `fly` and `flying`. No schema field is new
  (`assets/v1.5`, text of `moves` only). Sample `samples/fly.json` + `assets-fly.yaml`; golden
  `fly-hover-a|b`, `fly-cross-start|mid|end` (the other 104 unchanged). Hivewood's assets all load.
- Depends on: T17 (own-animation part). The factory's bee flies: wings as an own animation,
  no legs to walk on.
- Change: a hero may say `moves: fly` with no `leg*` parts: standing it hovers (a small,
  seeded bob of the whole hero, wings on their own loop); crossing the frame (`from` / `to`,
  T14) it flies along a gentle arc instead of the walk phases, the view as T20. The loader
  names a `walk` on a hero without legs. `capabilities --json` lists `rig_features` `flying`
  and `movements` `fly`.
- **Accept:** golden frames of a generic flyer hovering and flying across, wings moving in
  both; earlier golden frames unchanged; a walk asked of a legless hero fails by name.


## Cycle 5: ElevenLabs by quota, never a failure (producer T49, his word 2026-12-18)

His words: Hivewood and history-en start using ElevenLabs, history-en first; nothing may
fail because a quota ran out. The producer counts and splits the month (`producer eleven`,
every 6 hours) into `~/.local/share/producer/elevenlabs-quota.json`, contract
`eleven-quota/v1`: `updated`, `period_end`, `account_left`, and per project `root`, `quota`,
`used`, `left`, `first` (history-en 60%, Hivewood 30%, a 10% reserve that only history-en
may spend; `left` already holds it).

## T23 — Honest credits, a quota check before a call, a fallback instead of a failure

**Done** (2026-12-18): `assembly.quota`, `gen/v1.1`, `--fallback`; tests `tests/test_quota.py`.
The rate before any measured call is ElevenLabs' 40 credits a second for sound and a guess of
20 a second for music (`quota.DEFAULT_RATE`); the first measured call of a kind replaces it.

- **Honest credits:** the subscription counter lags, so sidecar `credits` is 0.0 today and
  the producer cannot count a project's spend. After a call, poll `/v1/user/subscription`
  up to 120 s until it moves; if it never does, write the estimate from the rate measured on
  the call's kind and length and mark it (`gen/v1.1`: `credits_measured: false`).
- **Quota check before every `assembly sfx` / `assembly music` call:** the consumer's folder
  is matched to a project by `root` in the quota file; what it may spend now is its `left`
  minus the credits of its sidecars dated after `updated`. Too little for this call, a quota
  file missing or older than 24 h with `account_left` not readable, or no project for the
  folder: no call.
- **Never a failure:** "no call" and every API refusal (401, 402, 429, `quota_exceeded`,
  network) end in the asset's `fallback` (assets/v1.4) and a clear line naming why, exit 0
  with the fallback written into the printed entry; the render already never calls the API.
  Exit non-zero only for a wrong command line.
- **Tests:** quota file fixtures: enough, too little, history-en spending the reserve,
  missing file, stale file, unknown folder; API refusals from the fixture generator; each
  ends in the fallback, the render of a plan with that asset passes.

## T24 — A plan sound that is not an id: a clear refusal, never a traceback

**Done** (2026-12-23, `feat/T24-sound-refusal`): `check.sound_problem` (the text as written,
"is not a sound id" or "names sound 'x', not in the assets", up to 5 of the assets' ids);
`timing.build` adds it to `TimingError`, or with `sounds_required=False` keeps the shot
without its sound; `assembly music` builds that way, so one shot's sound never stops the bed.
On Hivewood's real 025 plan: check names every text, the bed length is 22 134 ms.

Status: approved 2026-12-23 (his "так"). Found on Hivewood's 023-025 (2026-12-21..23): the
plan's `sound` was free text ("тріск полум'я, ..."), not a sound id of the project, so
every assembly render fell back to the consumer's own render, with no music bed.

- **Now:** `check.sound_id` keeps only `[a-z0-9]`, so a Cyrillic text becomes `''`;
  `assembly check` says `needs sound '' in the assets`, and `assembly music` goes through
  `music.timeline_length_ms` → `timing.build` without the check and dies on `KeyError: ''`
  (`timing.py`, `sounds[sound_id(...)]`).
- **Change:** when the text gives no id, or an id not in `sounds`, `check` names the shot,
  the text as written and the ids the assets do have (first few), and says the plan must use
  the project's sound ids (director `sounds`). `timing.build` never indexes a missing sound:
  it raises `TimingError` naming the same thing; `assembly music` and `assembly render`
  print that line and exit non-zero, no traceback.
- **Not here:** mapping free text to ids. The plan carries ids; that is the director's
  contract and the consumer's call (`sounds`).
- **Accept:** tests with a Cyrillic sound text and a Latin text that is not an id: `check`,
  `music`, `render` each refuse by name, no traceback; plans with ids unchanged (golden frames
  unchanged).

## T25. Captions never cover a face

Status: from the producer, his word 2026-12-26 («щоб я не пік раків після перегляду»): in
Hivewood's 029-20261226 the captions lay over the heroes' faces on `medium`, `full`, `close`
and `insert` shots.

- **Change:** captions stay large, centred, whole lines at the top; the camera keeps every
  head below them (architecture part 6).
- **Accept:** on every sample plan and every shot size no head is under the captions or cut
  (`tests/test_framing.py`); trial stills of the real episode show the faces clear.

**Done** (2026-12-26, `feat/T25-captions-clear-of-faces`): `captions.ts` `clearOf`,
`camera.ts`; caption golden frames regenerated. Checked on stills of every caption of
029-20261226, both its first plan and its re-made one. Not covered: `captions_at: bottom`
(no consumer uses it).
