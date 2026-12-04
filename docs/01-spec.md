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

- Writing or editing words (lines, subtitles, titles), voice, music or covers.
- Choosing format, style, title or cover; direction itself (the director's job).
- Publishing or calling any platform (postpilot's job); sending messages (the projects'
  bots).
- Reading the brain; keeping heroes or copying assets.
- In v1 code: 16:9 long narrated renders, stills and clips, 3D, paid engines, generation
  (TTS, music, image to video). They come next, in that order.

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

## Open for gate 3 (architecture)

- Language and layout of the CLI around the Remotion project; how a consumer passes paths.
- Shape of `assets/v1` and the render record schema.
- How Hivewood's renderer code moves into the adapter without its heroes.
- How golden frames are compared (tolerance) and where samples live.
- How the "one render at a time" lock and timeouts work on his PC.
