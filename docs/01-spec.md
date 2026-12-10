# 01 — Spec

Status: approved 2026-12-04 (his "так", gate 2).

What assembly does and why. No technology here: that is gate 3.
Source: `BRIEF.md` and the confirmed summary in `docs/00-interview.md`.

## Why

The director turns a script into a shot plan and renders nothing. Today each project renders
its own way, one fixed frame per scene, so a good plan never reaches the screen. Assembly is
the step from plan to video: it renders each shot as planned, over the project's own assets,
and is shared by every project of the studio, so an improvement in rendering helps them all.

## Who uses it

- **Consumer projects** (Hivewood first, then the beekeeper factory, later the producer's
  channels): they call assembly with a checked plan and their assets and get a video and a
  render record back.
- **Agents working in those projects**: they render, check assets or read a record without
  copying any rendering code into the project.
- **The producer**: leads the team; the order of assembly's work follows its needs. It reads
  render records (time, cost, failures) for its numbers.
- **Postpilot**: reads the render record next to the video (plan id, AI flag, licences).
- **Volodymyr**: does not run it; he hears about a failure from the calling project's bot.

## What it does

### F1. Render: plan to video

- Input: a `shotplan/v1` that passed the director's check, the project's assets described by
  `assets/v1`, and an output path in the project's folder.
- Output: one video file, rendered shot by shot in the plan's order: each shot's length,
  shot size, angle, camera move, who is in frame and where, the action, and the cut or
  transition into the next shot, over the ready voice audio and sounds.
- Subtitles show the project's own words and timings, verbatim. Assembly never writes,
  changes, shortens or translates a word.
- Aspect, resolution and fps come from the plan or from a named profile of the project.
- One render at a time on the machine; every stage has a timeout.

### F2. Assets: a contract, not a copy

- A project describes its heroes (poses, rig), scenes, stills, clips, voice audio, sounds
  and caption timings as files in its own folder, by the versioned contract `assets/v1`.
- Assembly reads them in place and copies nothing into its repo; it keeps no heroes, worlds
  or casts of any project.
- Every asset names its source, licence (commercial use yes / no) and `ai_generated`. An
  asset with no licence, or without commercial use, is refused before any rendering.
- A check command validates a project's assets against the contract and the plan (every
  hero, scene, line and sound the plan names exists) without rendering.

### F3. Fail loudly, never simplify

- A plan element assembly cannot render (an unknown move, a missing pose, a transition the
  engine lacks) stops the render with an error naming the shot id and the reason. Assembly
  never quietly drops or simplifies a shot.
- A failed render exits non-zero and still writes the render record with its failures
  (stage, shot id, reason, retries, release blocked). The calling project's bot tells him.

### F4. Render record

- Every output, good or failed, gets a render record next to the video in the consumer's
  folder, readable by people and with `--json`: project, plan id and hash, contract
  versions, asset hashes, engine and version, output hash, render id; duration, aspect,
  resolution, fps; wall-clock minutes and machine; cost in EUR (0 while engines are free);
  failures; which assets are AI-generated or third-party, with their licences.
- The plan id flows plan -> render record -> postpilot release -> `stats/v1` `plan_id`.

### F5. Engines as adapters

- Each engine is an adapter behind one interface; v1 has one: Remotion 2D, grown from
  Hivewood's renderer. 3D and paid engines come later as new adapters, a paid one only after
  his "так" on a proposal.
- An adapter declares what it can render (moves, transitions, shot sizes, formats); a plan
  asking for more fails before rendering (F3).

### F6. Delivery and updates

- Live clone `~/.local/share/assembly` on `main`, run as a CLI; a consumer pins the
  contract major it speaks. Updates reach every consumer by the clone; a contract major
  change never breaks a pinned consumer.
- Golden-frame tests: chosen frames of sample renders are compared with stored frames
  before each merge. Golden frames in this repo come only from generic sample assets;
  golden tests with a project's heroes live in that project.

## Acceptance criteria

1. Hivewood reel 002, from the director's checked plan and Hivewood's `assets/v1`, renders
   through assembly into a video with more than one shot, the planned moves and cuts, and
   subtitles equal word for word to Hivewood's text.
2. The same plan and assets render to the same frames (golden test) and the same record
   apart from time and machine fields.
3. A plan with an element the adapter lacks fails before rendering, exits non-zero, and the
   record names the shot id and the reason.
4. An asset without a licence or without commercial use is refused by the check and by the
   render, naming the asset.
5. The render record carries every field of F4, and `--json` output validates against its
   schema; the plan id equals the plan's id.
6. Assembly's repo holds no consumer's assets, renders or anything personal; a test scans
   it for hero, world or cast names of known consumers and for media files outside samples.
7. A render never writes to a consumer's folder outside the given output path and record.
8. Hivewood's daily release is not blocked: a second render waits or is refused, and every
   stage stops at its timeout with a failure in the record.
9. `assets/v1` and the render record schema have room for 16:9, 5-50 min, narration-driven
   cuts, stills and clips, and word-by-word captions; samples of each validate, even though
   code v1 renders only the Hivewood path.

## Non-goals

- Writing or editing words (lines, subtitles, titles), voice, covers; composing music
  itself (cycle 2 only asks a generator for a bed from a project's brief, F7-F8).
- Choosing format, style, title or cover; direction itself (the director's job).
- Publishing or calling any platform (postpilot's job); sending messages (the projects'
  bots).
- Reading the brain; keeping heroes or copying assets.
- In v1 code: 16:9 long narrated renders, stills and clips, 3D, paid engines, generation
  (TTS, music, image to video). They come next, in that order. Cycle 2 (below) takes
  generated sound effects and music; TTS and image to video stay later.

## Constraints

- Free engines only without his "так"; Remotion is free for him as an individual (checked
  2026-12-04; a company of more than 3 employees would need a paid licence).
- No tool without commercial rights; no footage without a recorded licence; the AI flag is
  never dropped and watermarks never stripped; no cloned real voices.
- Contracts it does not own (`shotplan` the director's, `stats` and `findings` the
  producer's) are changed only by a PR in the owner's repo.
- Public repo: craft only.
- Hivewood keeps its own renderer as a fallback until reel 002 ships through assembly
  without failures; retiring it is Hivewood's task, in Hivewood's window.

## Cycle 2: generated sound and music (2026-12-10, issue #15)

Status: approved 2026-12-10 (his "так", gate 2 of cycle 2). Source: interview round 3.
Engine and vendor: ElevenLabs, on the paid plan he took on 2026-12-10.

### F7. Sound effects

- `assembly sfx` turns a prompt (the plan's `sound` text or a consumer's sound list) into a
  WAV in the consumer's assets folder, with duration and loop options.
- A sound once made is kept and reused by its id, never generated twice.
- Hivewood's nine sounds, synthesized in its code today, become generated files.

### F8. Music

- `assembly music` makes one instrumental bed per video from a brief (mood, tempo, length
  equal to the video), with optional cue points by beat.
- The bed is ducked under the voice by assembly in the audio track. The plan does not
  name music; the director's `shotplan` changes only through a PR in its repo, and only if
  one bed is not enough.

### F9. Provenance, cost, failure

- `assets/v1.4` has a `music` entry (file, gain, ducking, start, end). Every generated file
  records source `elevenlabs`, model, prompt, account plan, date, licence and
  `ai_generated: true`; the flag is never dropped.
- The API key lives only in the consumer's `.env`; credits used per render go into the
  render record (cost accounting).
- A failed generation never fails a render: it falls back to the consumer's own sounds and
  no music, and the record names the fallback and the reason. This is the one named
  exception to F3's "never simplify", and it is always visible.
- Tests and CI use recorded fixtures only and never call the API.

### Acceptance criteria (cycle 2)

10. `assembly sfx` makes a WAV from a prompt with the given duration and loop option; the
    same id the second time reuses the file and makes no call.
11. `assembly music` makes a bed of the video's length; the render ducks it under the voice
    and the output audio is as long as the video.
12. Every generated file is in the record with source, model, prompt, plan, date, licence
    and `ai_generated: true`; the check refuses a generated file without them.
13. Credits used per render are in the record; the key is read only from the consumer's
    `.env` and appears in no record, log or repo file.
14. With generation forced to fail, the render still succeeds with the consumer's own
    sounds and no music, and the record names the fallback.
15. A Hivewood reel renders with its nine sounds made by `assembly sfx` and a music bed
    under the voice, and the daily release runs on time.
16. The test suite and CI make no network call to ElevenLabs.

### Constraints (cycle 2)

- Vendored skills: only `sound-effects` and `music` of `elevenlabs/skills` (MIT), pinned to
  a commit, after the usual safety check. No voice cloning, no dubbing, no cloned real
  voices.
- Read the plan's terms for commercial use and record it before writing the licence field.
- Credits are limited on the Starter plan: no bulk generation; a sound is made once.
- Public repo: craft only; no generated media, prompts of a project or key in it.
- Issue #16 (Hivewood's drawn art: rigs, layered locations, times of day) is not in this
  cycle; the rig and layer formats keep room for it.

## Open for gate 3 (architecture)

- Language and layout of the CLI around the Remotion project; how a consumer passes paths.
- Shape of `assets/v1` and the render record schema.
- How Hivewood's renderer code moves into the adapter without its heroes.
- How golden frames are compared (tolerance) and where samples live.
- How the "one render at a time" lock and timeouts work on his PC.

## Cycle 3: drawn-art rigs, movements and layered scenes (2026-12-10, issue #16)

Status: approved 2026-12-10 (his "так", gate 2 of cycle 3). Source: interview round 4 and the
consumer's approved spec (its F21-F31) and ADR 009.

### F9. Rig-driven heroes

- A hero in `assets/v1.5` lists its own part ids and the points its movements turn around
  (neck, shoulders, hips, knees, and any extra point). A hero without the new fields is
  drawn as before (the five poses, the fixed part list).
- A rig may hold a part in place (a held prop) and may animate a part on its own (a tail),
  independent of the movement that is playing.

### F10. Movements as data

- A movement is a looped or one-shot set of per-part turns, lifts and sways over a few
  phases, written in the consumer's rig file and passed in `assets`; assembly interprets it.
- `walk` first (four phases, opposite legs and arms); then `wave`, `sit`, `carry`,
  `look_around`, `hands_on_hips`, `head_shake`. A quadruped rig has its own walk (four beats).
- `assembly capabilities --json` lists the movements it can interpret and the rig features
  (held part, own-animation part, quadruped); `assembly check` names a movement or a part a
  plan or assets ask for and assembly cannot draw, by id, before the render.

### F11. A hero crosses the frame

- An assets entry gives a hero's movement with start and end `where`, start time and length;
  the hero moves between the two while the movement plays. The plan's `shotplan` is unchanged.

### F12. Layered scenes and times of day

- A scene in `assets/v1.5` may list ordered layers (far to near, each a file on the frame
  canvas) and a flat still. With layers, camera moves shift each layer by depth (parallax);
  without, the still is used as today.
- A time of day is part of a scene's id; assembly does not interpret it.

### Acceptance criteria (cycle 3)

17. A reel with a drawn human rig walking in, speaking and walking out renders through
    assembly; the same assets render by the consumer's own renderer, and golden frames of
    the walk agree between the two within the tolerance.
18. An assets file without the new fields renders exactly as before (the cycle 1 and 2
    golden frames and records are unchanged).
19. A movement or part the engine cannot draw is named by `assembly check` before any render.
20. A layered scene under a camera move shows parallax; the same scene as a still does not.

### Constraints (cycle 3)

- Public repo: craft only. Generic sample rigs (CC0) made for this repo; none of a consumer's
  heroes, art or names.
- No new paid service; no network call in tests.
