# Switching a project to assembly

What a consumer project does to render its reels through assembly (ADR 010 for the
first one). Each part below is meant to become one task in the consumer's own
`docs/03-tasks.md`, done in its own window; assembly never writes to a consumer's repo.
The project keeps its own renderer as fallback until a reel ships through assembly without
failures.

## 1. Install assembly on the machine

```sh
git clone https://github.com/schemchuk/assembly ~/.local/share/assembly
uv run --project ~/.local/share/assembly assembly setup   # engine, once per clone
```

Updates are `git pull` in that clone (ADR 008). The director's clone is read from
`~/.local/share/director` or `ASSEMBLY_DIRECTOR`. Pin the contract majors you speak:
`assets/v1`, `render/v1`.

**Accept:** `assembly capabilities --json` prints the adapter, its sizes, angles, moves,
transitions and poses.

## 2. Scenes as image files

A scene is an image (`.svg` or `.png`) at the reel's size, with optional layers for
parallax (far to near, each on the full canvas; profile `parallax` 0..1, default 0.5, 0 off). A
project that draws its scenes in code exports each one once as a still.

A plan that gives a shot a `place` (`shotplan/v1.3`, from the director's `--places`) has that
shot drawn on the scene of the same id, so the place ids of the director's catalogue are scene
ids in `assets.yaml`; `assembly check` names a place with no scene. A shot without a place is
drawn on `--scene`, else the first scene.

**Accept:** one image per scene id, under the project folder, with its rights.

## 3. Heroes as SVG with fixed part ids

One SVG per hero with the groups `legs`, `arm-back`, `body`, `head` (holding
`eyes-open`, `eyes-closed`, `mouth-closed`, `mouth-open`, `mouth-wide`) and `arm-front`.
Its rig in the YAML: `viewbox` [w, h], `neck`, `front` and `back` shoulder points,
optional `blink` (frame offset), `holds` (the back hand holds a prop) and `head_width` (the
head with ears and hat, in viewBox units, centred on the neck; default 0.7 of the neck
height; the camera keeps it whole in frame). The head is the box from the top of the figure
down to `neck`, so put `neck` where the head ends (a horse's chin), not mid-head: a close shot
frames exactly that box. `poses`: the
ones it may take, from what the adapter draws (`idle`, `talking`, `point`, `shrug`,
`laugh` in remotion-2d).

A rig may also name, per part in `rig.points`, a `parent` (the part whose turn this one follows:
a shin follows its leg; a prop with only a `parent` stays in the hand while the arm swings, no
pivot of its own needed) and an `own` movement (a looped movement of the hero that turns this
part all the time, standing or walking, e.g. a tail; the part needs a `pivot`). Sample:
`samples/assets-parts.yaml`. `assembly capabilities --json` lists them under `rig_features`.
A four-legged hero is the same data: four `leg*` parts, a `walk` whose phases turn every leg
(the check names a leg left still); sample `samples/assets-quadruped.yaml`.
A flying hero (rig feature `flying`) has no `leg*` parts and lists a movement `fly`: wings as
an `own` movement, `fly` usually a small `lift` bob of the whole hero. Standing it hovers (plays
`fly` all the time, offset by its id so two flyers never bob together); an act with move `fly`
and `from` / `to` flies across along a gentle arc, its ground shadow (a group `shadow`) staying on
the ground. A `walk` on a hero without legs is refused by name. Sample `samples/assets-fly.yaml`.

**Accept:** `assembly check` names no hero problem.

## 4. `assets.yaml` per reel

Written by the project's own code from its cast, scenes and voiced lines
(`schema/assets.v1.json`, samples in `samples/assets.yaml` and `schema/samples/`):

- `contract: assets/v1.3`, `project: <id>`, `profiles` (e.g. `9:16`, 1080 x 1920, 30 fps,
  `captions: line | words | none`, `captions_at: top | bottom`, default `top`; only `top`
  keeps the captions off the faces).
- `heroes`, `scenes`, `sounds` (id = the plan's sound text in lower case, `-` between
  words: "plate scrape" -> `plate-scrape`).
- `voice`: one entry per script line id, `who`, `text` (captions show it as written),
  `audio` (WAV, 16-bit PCM), optional `words` timings (for word captions) and `pose`
  (the gesture while the line plays: a plan names no pose).
- Every asset: `source`, `licence`, `commercial: true`, `ai_generated`. Paths relative to
  the YAML, inside the project folder.

**Accept:** `assembly check <plan> <assets.yaml>` exits 0 on a real reel.

### Generated sounds (`assembly sfx`)

```sh
uv run --project ~/.local/share/assembly assembly sfx plate-scrape \
  --prompt "metal plate scraping on stone" --duration 1.5 --assets <project folder>
uv run --project ~/.local/share/assembly assembly sfx --list sounds.yaml --assets <project folder>
```

The key `ELEVENLABS_API_KEY` is read from `<project folder>/.env`, only when a call is made.
The WAV and its `.gen.json` land in `generated/sfx/`; the command prints the `sounds:` entry
to paste into `assets.yaml` (it never edits your file). A made sound is reused by its id with
no call; a changed prompt, duration or loop refuses until `--force`. `--list` takes a YAML
`sounds:` of `{id, prompt, duration?, loop?, fallback?}` and makes each missing one.

### Music bed (`assembly music`)

```sh
uv run --project ~/.local/share/assembly assembly music --plan <plan.json> \
  --assets <project folder>/assets.yaml --brief "calm, slow, warm"
```

Paste the printed `music:` entry into `assets.yaml`. The render mixes the bed under the voice
by itself: `gain_db` -18, a further `duck_db` -10 while a line plays, `fade_s` 0.5, `start_s`,
`end_s`, all optional. The render never calls the network and never needs the key. A sound or
bed whose file is missing does not stop it: it plays the `fallback` sound you named (else
nothing) and the record's `fallbacks` says so; `assembly check` warns about it beforehand.

### By quota, never a failure (T23)

Before every call `assembly sfx` and `assembly music` read the producer's quota file
(`~/.local/share/producer/elevenlabs-quota.json`, `eleven-quota/v1`, written by `producer
eleven` every 6 hours; `ASSEMBLY_ELEVEN_QUOTA` names another). Your folder is matched to a
project by its `root`; it may spend its `left` minus the credits of its sidecars dated after
the file's `updated`. No call is made when that is less than the call needs (an estimate: the
rate measured on earlier calls of the kind, times the length), when the file is missing, older
than 24 h or has no `account_left`, or when no project has your folder.

No call, and every refusal of the API (401, 402, 429, `quota_exceeded`, the network), ends
the same way: nothing is written, one line on stderr says why, the printed entry carries the
asset's `fallback`, and the command exits 0. The fallback is `--fallback ID`, a list item's
`fallback`, or the entry's own `fallback` in your `assets.yaml` (for `sfx`: the one in the
`--assets` folder). Paste the entry as always: the render plays the fallback (or, without
one, leaves the sound out / plays no music) until a later run makes the file. Only a wrong
command line exits non-zero.

Every sidecar is `gen/v1.1`: `credits` is the rise of the account's counter, read for up to
120 s after the call; if it never moves, the estimate, with `credits_measured: false`.

## 5. Render through assembly, own renderer as fallback

```sh
uv run --project ~/.local/share/assembly assembly render <plan.json> <assets.yaml> \
  -o out/<reel>/video.mp4 --wait 600 --json
```

The plan comes from the director (`director direct`, with `--avoid` for what the adapter
lacks, e.g. `angle:overhead,pov` and `move:crane,orbit` for remotion-2d). Exit 0: the video
and `video.mp4.render.json` (`render/v1`) are in place. Exit non-zero: no video, the record
names the stage, the shot and the reason, `release_blocked: true`; the project then renders
with its own renderer and reports the failure, so the daily release goes on. Only one
render runs on a machine at a time (`--wait` seconds, else refused at once).

**Accept:** one reel rendered through assembly and released; its record validates
(`assembly record out/<reel>/video.mp4 --json`).
