# 02 — Architecture

Status: approved 2026-12-04 (his "так", gate 3). Source: `docs/01-spec.md`.
Each major choice has a decision record in `docs/decisions/` (ADR: options, decision, why).
Choices 001 and 004 were picked by him with buttons on 2026-12-04; the rest follow from the
spec and from what Hivewood and the beekeeper factory already proved.

Principle: build it the way the director is built, and grow the picture from the renderers
the consumers already run (both draw SVG heroes with a rig in Remotion).

## Picture

```
 consumer project (Hivewood first)                         director (separate repo)
   assets.yaml (assets/v1): heroes, scenes,                  shotplan.json (shotplan/v1),
   voice lines (text + audio), sounds, licences              checked
        |                                                         |
        +--------------------------+------------------------------+
                                   v   `assembly render` / `check` (CLI, JSON out)
 +-------------- assembly core (Python, live clone ~/.local/share/assembly) ------------+
 |  contracts: validate plan (pinned shotplan schema), assets/v1, render/v1             |
 |  check: plan x assets x adapter capabilities -> ok / failures by shot id             |
 |  timing: voice drives line shots, silent shots keep plan length -> timeline          |
 |  lipsync: mouth levels per frame from each line's audio                              |
 |  lock + timeouts: one render per machine, every stage bounded                        |
 |  record: render/v1 next to the video, also on failure                                |
 +----------------------------------+---------------------------------------------------+
                                    | resolved timeline (props JSON) + read-only asset dir
                                    v
 engines/remotion/ (TypeScript, Remotion 2D): Shot, Camera, Hero (SVG rig), Scene, Caption,
 Transition -> video.mp4                                  (later: other engine adapters)
                                    |
                                    v
 consumer's out/: video.mp4 + video.render.json  -> postpilot reads both; project bot reports
```

## Parts

1. **Python core, Remotion adapter inside** (ADR 001): package `assembly` (Python 3.12, uv),
   one CLI `assembly` with `render`, `check`, `record`, `capabilities`. The engine is a
   Remotion project in `engines/remotion/` driven as a subprocess with a props file, the
   way Hivewood's `render.py` already works. Adapters share one Python interface:
   `capabilities()`, `render(timeline, asset_dir, out, timeout)`.
2. **Contracts** (ADR 002, 003): `schema/assets.v1.json` and `schema/render.v1.json`, JSON
   Schema, major-versioned like the director's. The `shotplan/v1` schema is read from the
   director's live clone, never copied or changed here. Samples in `schema/samples/`
   include 16:9, long narrated, stills, clips and word captions (spec AC 9).
3. **Assets as files** (ADR 002): a hero is one SVG with the fixed part ids both consumers
   already use (`legs`, `arm-back`, `body`, `head` with `eyes-*` and `mouth-*`,
   `arm-front`) plus its rig numbers (neck, shoulders, blink offset, holds) and pose list in
   the YAML; a `shotplan/v1` shot names no pose, so a voice line may name the pose its
   speaker takes while it plays (`pose`, default `talking`, assets/v1.1, T07): `check`
   refuses a pose the hero does not list or the engine does not draw; a silent hero stands
   `idle`; a scene is an image file (SVG or PNG, optional layers for parallax); a voice
   line is its id (the script's line id), its text, its audio file and optional word
   timings; a sound is a file with a name. Every asset carries `source`, `licence`,
   `commercial` and `ai_generated`. Paths are relative to the YAML and must stay inside
   the project folder.
4. **Voice drives timing** (ADR 004, his choice): a shot with lines plays them back to
   back from its start (0.25 s breath between lines) and ends 0.25 s after the last one;
   if that needs more than the plan gave, the shot is stretched, otherwise it keeps the
   plan's length (the director's hold is never cut); shots without lines keep the
   plan's length. Lengths are whole frames at the profile's fps. The tolerance comes from
   a `total_length` rule in the plan's style in the director's clone, else 15%. Every changed shot is listed in the record (`retimed`: planned and real
   length). If the total leaves the plan's length by more than the tolerance in the plan's
   style (default 15%), the render fails naming the longest-stretched shot.
5. **Capabilities, fail loudly** (ADR 005): the adapter declares the sizes, angles, moves
   and transitions it renders; `check` refuses any plan asking for more, naming the shot
   and the field, before any frame is drawn. Remotion 2D v1 plans to support every size;
   angles `eye`, `high`, `low`, `dutch`, `over_shoulder`; moves `static`, `pan`, `tilt`,
   `push_in`, `pull_out`, `zoom`, `truck`, `dolly`, `handheld`, `whip_pan`; every
   transition. `overhead`, `pov`, `crane`, `orbit` fail in 2D v1. `assembly capabilities
   --json` lets the director avoid them if it chooses (its call, in its repo).
   The check also matches the plan to the assets: every `frame[].who` not `off_screen` is
   a hero id; every `line_ids[]` a voice line id; `sound` (the director's short text) asks
   for the sound whose id is that text in lower case with each run of other characters a
   `-` ("plate scrape" -> `plate-scrape`); `format.aspect` needs a profile of that aspect.
   A shot's `place` (`shotplan/v1.3`) must be a scene id in the assets (T21); a shot without
   one is drawn on the render's scene (T06).
6. **2D camera**: a shot is the scene plus heroes placed by `frame.where`; shot size sets a
   crop and scale around the speaking hero (or the frame's center), angle shifts the
   horizon and tilts, a move interpolates the crop over the shot, `handheld` adds seeded
   noise. Pure functions of the frame, so a frame renders the same every time.
   T08 (2026-12-05, `engines/remotion/src/camera.ts`): the subject is the shot's first
   speaker in frame, else the first hero the plan lists. `extreme_wide` shows the whole
   stage; `wide` fits the group; tighter sizes set the visible height in shares of the
   subject, centred on a point of it taken from the rig (neck for the head sizes, the front
   shoulder for `insert`). `high` / `low` shift the subject by a tenth of the view, `dutch`
   turns 8 degrees, `over_shoulder` puts the subject at a third and the nearest other hero's
   near half at the far edge (2D has no back view, so the other hero is seen as drawn).
   Moves are offsets, zoom and turn along the shot; `pan` and `zoom` move the whole picture,
   `truck`, `dolly`, `push_in`, `pull_out` move the scene half as much as the heroes
   (parallax); `whip_pan` holds, whips in from the side with more stage, blurs by its speed,
   and lands on the subject. The scale never drops below what keeps the whole path, turned,
   on the stage, so no frame shows past the scene's edge.
   Heads (issue #11, 2026-12-05): no head is cut by the frame edge. The head is the box from
   the top of the hero's box down to the neck, `rig.head_width` wide (assets/v1.3; default
   0.7 of its height) around the neck. The subject keeps 3 % of the frame height above its
   box on every frame and the camera steps back until its head stays whole all along the
   shot (a push-in on `close` ends on the whole head), bar `extreme_close` and `insert`,
   which crop it by design. Another hero whose head would not be whole on some frame the
   shot rests on (a whip: once it lands) is left out of the shot, never cut; the
   over-the-shoulder hero stays, the edge is its point. `scripts/heads.mjs` runs the same
   code under Node for the tests.
   Captions never cover a face (T25, 2026-12-26): with captions at the top, every head drawn
   sits below the tallest caption (three rows: the top 29 % of a 9:16 frame), in every shot
   of the reel, so the framing does not jump between lines. The camera looks higher and steps
   back where the head would not fit, `extreme_close` and `insert` too when their head
   shows (such a shot is then framed about as `close`); `full` widens to keep the feet. A
   margin of 0.12 of the head under the neck keeps a mouth or muzzle that reaches below it.
   With `captions_at: bottom` or `captions: none` the framing is unchanged, and bottom
   captions are not kept clear of faces.
7. **Lip sync from audio** (ADR 006): assembly computes mouth levels per frame from each
   line's audio loudness (Hivewood's proven method, made generic), so no project has to.
8. **Render record** (ADR 003): `<video>.render.json` (`render/v1`), written at the end of
   every run, good or failed, with every field of spec F4. `assembly record <video>
   [--json]` prints it. Hashes: SHA-256 of the plan file, each asset, the output and the
   engine sources and lockfile. T10 (2026-12-05): two renders of the same plan and assets
   give the same record bar its run fields (`render_id`, `started_at`, `finished_at`,
   `wall_minutes`, `machine`; `assembly.record.stable`), the output hash included. An
   error nobody planned for still writes the record, naming the stage it broke in.
9. **One render at a time, timeouts** (ADR 007): an OS file lock in
   `~/.local/state/assembly/render.lock`; a second call waits up to `--wait` (default 0:
   refuse at once, so a project's daily cycle decides) and then fails with "busy". Stages
   (validate, stage, render, hash) each have a timeout; the engine render scales with
   length (default 3 min per minute of video, at least 5 min). A timed-out render is
   killed with its child processes.
10. **Read only on consumers**: assets are read in place; the engine sees them through a
    temporary staging dir outside both repos, holding read-only copies of the files the
    timeline uses (changed in T06, 2026-12-05: Remotion's static server refuses symlinks;
    the dir is removed after every run); assembly writes only the output video and its
    record (spec AC 7). A shot with a `place` is drawn on the scene of that id (T21); a shot
    without one on the scene `--scene` names, else the first of the assets.
    T10 (2026-12-05): the engine renders through `engines/remotion/render.mjs`, not
    `remotion render`. Remotion's own video path hands raw frames to its encoder, and the
    same timeline came out a few pixels different from run to run (a different output
    hash each time). Its PNG frames are the same every run, and so is x264 on the same
    frames, so the script renders the audio to WAV, then streams the PNG frames in order
    into Remotion's bundled ffmpeg: x264 CRF 18 on 4 threads (its output depends on the
    thread count), AAC 320k, no metadata, bitexact flags. Frames go through a pipe, not
    the staging dir, which sits in the system temp dir (often RAM).
11. **Delivery** (ADR 008): live clone `~/.local/share/assembly` on `main`, run as
    `uv run --project ~/.local/share/assembly assembly render ...`; the engine's
    `node_modules` installed by `assembly setup` (`npm ci`, pinned lockfile). Consumers
    pin the contract majors they speak (`assets/v1`, `render/v1`). Updates reach them by
    `git pull` of the clone.
12. **Golden frames** (ADR 009): `samples/` holds a generic hero, scene, voice clip and
    plan made for this repo (CC0, made by us, no consumer's art). CI renders chosen frames
    as stills and compares them with `tests/golden/*.png` by per-pixel difference under a
    small tolerance (fonts and anti-aliasing). A golden change needs the new frames in the
    PR. T07: a frame matches when at most 0.1% of its pixels differ by more than 40 of 255
    in a channel; the stills come from one bundle (`engines/remotion/stills.mjs`), and
    `python -m assembly.golden --update` rewrites them. Projects keep golden tests with their own heroes in their own repos.
13. **Transitions, captions, sound** (T09, 2026-12-05): resolved in the timeline
    (`assembly.timing`), drawn by `engines/remotion/src/transition.ts`, `Caption.tsx`. A
    shot's `transition` is how it passes into the next. The cuts (`cut`, `match_cut`,
    `smash_cut`, `jump_cut`) change the picture between two frames: what makes a match, a
    smash or a jump is in the shots the plan chose. `dissolve` (0.5 s) and `whip` (0.3 s,
    out to the left, in from the right, blurred by speed) overlap the two shots in a window
    centred on the cut; `fade` goes down to black over 0.3 s and up over 0.3 s. Each shot
    gives at most half its length to one side, so nothing moves in time and the voice keeps
    its frames. `end` closes the reel on its last frame and `check` refuses it before the
    last shot; the last shot with `fade` fades to black, with anything else it just ends.
    Captions are each line's text as written, over the line's frames, inside the frame's
    safe area: the upper band by default, clear of faces (part 6) and of a phone's controls,
    or just above the controls, by the profile's `captions_at: top | bottom` (assets/v1.3, issue
    #11; at 1080 x 1920 the safe area is top 260 px, sides 90 px, bottom 560 px; a wide
    frame keeps a tenth on every side) (Noto Sans Bold from npm, Latin and Cyrillic). A line
    longer than three rows comes in pages, cut at single spaces, one after another over the
    line's frames (each page its share of the characters, or from its first word's timing
    word by word), same `line_id`; the pages joined by one space are the line's text, so a
    long German line no longer runs down over a close-up's face (beekeeper 008). The
    profile's `captions`
    (assets/v1.2) picks `line` (default), `words` (all words shown, the one being said
    lit, from the line's word timings) or `none`. The test runs the engine's own
    `captions.ts` under Node over every frame and compares with the asset text character
    for character. Lines play from their first frame, sounds from their shot's start, each
    to its own end; the render always carries an audio track as long as the video.
14. **Hivewood's switch** (ADR 010): the generic parts of Hivewood's renderer (rig, poses,
    caption, audio, lip sync) are rewritten here without its heroes or scenes. Hivewood
    then exports its scenes as images, writes `assets.yaml`, and calls assembly for reel
    002 with its own renderer as fallback; those are Hivewood tasks in Hivewood's window.

15. **Generated sound and music** (cycle 2, issue #15; ADR 011-013; approved 2026-12-10, his
    "так", gate 3): two new CLI commands beside `render`, never part of it.
    - `assembly sfx <id> --prompt ... [--duration s] [--loop]` and `assembly music --plan
      ... --assets ... --brief ...` call ElevenLabs (Python SDK `elevenlabs`; sound effects
      model `eleven_text_to_sound_v3`, music model `music_v2_5`, as the vendored skills
      name them) and write a WAV (16-bit PCM, as the timing stage needs; the API's mp3 is
      converted with the ffmpeg Remotion already bundles) plus its sidecar
      `<name>.gen.json` into `<assets folder>/generated/{sfx,music}/` (ADR 012). They print
      the YAML entry to add; they never edit the consumer's `assets.yaml`.
    - The key `ELEVENLABS_API_KEY` is read only by these two commands, from the consumer's
      `.env` (never from the environment of a render, never written to a record, log or
      sidecar). No `.env`, no key: the command exits with a clear error and does nothing.
    - A sound is made once: an id whose WAV and sidecar exist and match the prompt is
      reused with no call; `--force` makes it again. Music length is the timeline's total
      length from `assembly.timing.build` (the bed's brief gives mood and tempo, the
      instrumental flag is on by default); the API's longest bed bounds a reel, longer
      videos need looping and come later.
    - **assets/v1.4**: `music` entry `{id, audio, gain_db, duck_db, fade_s, start_s, end_s}`
      with the usual rights fields; a `sound` and a `music` entry may carry `fallback` (the
      id of the consumer's own sound). The loader refuses a generated file without its
      sidecar and a sidecar-backed entry that says `ai_generated: false`.
    - **Render stays offline** (ADR 011): it reads the WAVs, builds the music track in the
      engine's audio stage with the ducking envelope computed from the timeline (ADR 013),
      and mixes it under the voice and sounds. A generated file that is missing falls
      back to its `fallback` sound (none: skipped, no music): the render succeeds and the
      record names the fallback and the reason.
    - **Record** (`render/v1.1`, additive): `generated` lists each generated file used (id,
      kind, source, model, prompt, plan, date, licence, credits, SHA-256) and `fallbacks`
      lists each substitution; `cost_credits` is the sum of the credits in the sidecars
      of the files the render uses. The check lists a missing generated file as a warning,
      not a failure. Cost in EUR stays 0 until the account's price per credit is recorded
      by his word.
    - **Tests and CI** use recorded API responses (fixtures made once by hand from short
      real calls, a few cents of credits, with his key) behind an interface; no test touches
      the network, a test fails if `elevenlabs` is called unmocked.
    - **Vendored skills**: `sound-effects` and `music` of `elevenlabs/skills` at commit
      `19f67eb4da5a6f66466f2f57baf01909d137241f` (MIT) go to `agents/skills/` as text and
      licence only, after the safety check; no other skill of that repository.

## Flows

- **Render (per reel):** project voices its lines -> `director direct` -> checked plan ->
  `assembly check` (plan x assets x capabilities) -> `assembly render` -> video + record ->
  project's bot shows a preview or the failure -> postpilot publishes.
- **Failure:** any stage fails -> exit code non-zero, record with stage, shot id, reason,
  retries (0 in v1: a deterministic render is not retried), `release_blocked: true`.

## Security and privacy

- Public repo: craft only. A test scans the tree for media outside `samples/` and for the
  hero, world and cast ids of known consumers (read from their live checkouts in CI-less
  local runs, from a short deny list otherwise).
- No network calls at render time (Remotion telemetry and update checks off); no secrets.

## Open for gate 4 (tasks)

- Cycle 2: exact fields of `assets/v1.4` and `render/v1.1`; which output format the SFX and
  music endpoints give on the Starter plan (PCM or mp3 converted); the price per credit.

- Exact field lists of `assets/v1` and `render/v1` (written as schemas in the first tasks).
- The 2D camera math per size, angle and move, verified by golden frames.

## Part 16: drawn-art rigs, movements and layers (cycle 3, approved 2026-12-10)

Source: spec cycle 3 (F9-F12), ADR 014.

```
 consumer rig file (parts, points, movements)   consumer scene layers + still
            \                                       /
             -> assets/v1.5 (hero.parts, hero.points, hero.moves, entry.move,
                              scene.layers) ->  assembly.assets.load / check
                                                     |
                      engines/remotion: Hero reads parts + points + movement data
                      Scene stacks layers (parallax from the camera move)
```

- **Hero:** today's component turns five named groups. It becomes driven by the hero's own
  list: the turns come from the hero's points and the movement's phases (an eased blend of
  phase i to i+1, the last phase blends into the first, so a loop closes). Heroes without
  the new fields take today's path unchanged (golden frames guard it).
- **Movement data:** `{cycle, phases: [{part: degrees, ..., lift, sway}]}`; a part's own
  animation (a tail) is a second, independent movement on the same hero.
- **Acts (T13):** `assets.acts` entries `{hero, move, shot, at, length}` say who plays which
  movement in which plan shot; `render.dress` turns them into `shot.acts` in absolute frames and
  gives each hero its `parts` and `moves`. `engines/remotion/src/move.ts` is the interpreter,
  `Hero` turns each part by `rig.points[part].pivot` (head and arms keep neck, front, back).
  A moving hero's idle head sway stops; a line's gesture still plays under it.
- **Crossing the frame:** the entry's `from` and `to` are the plan's `where` words;
  position is an eased interpolation over the entry's length; the movement plays on top (T14:
  `stage.ts` `stageOf`; the camera frames the hero half way and keeps its head whole at both
  ends; a leftward crossing is drawn mirrored; the record lists the entries, `render/v1.2`).
- **Layers:** each layer is one file on the frame canvas; the scene stacks them far to
  near; a camera move offsets layer k by `strength * depth_k`, with `parallax` a profile
  number (default small, 0 turns it off). No layers: the still, as today.
- **Capabilities and check:** extended with movements and rig features; a missing capability
  fails loudly by id (ADR 005 holds).
- **Golden frames:** the four phases of `walk` on a generic sample rig, each other movement
  once, a layered scene under a move; the regenerate script of ADR 009 stays.
- **Sound** is cycle 2 (ADR 011-013) and untouched.

### Open for gate 4 (cycle 3)

- Exact fields of `assets/v1.5` (written as the schema in T12).
- Depth values of layers when the consumer gives none (equal steps from far to near).
