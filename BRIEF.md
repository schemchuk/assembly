# Assembly: brief

Written 2026-12-04 in a director session, from Volodymyr's answers and the producer's
agreement, so every session knows the intent in advance. Gate 1 (interview) is open:
`docs/00-interview.md`. Everything below is intent until he closes the gate with "так".

## Why it exists

The director turns a script into a shot plan (`shotplan/v1`, stage and camera terms, no
pixels) and renders nothing. Hivewood and the beekeeper factory each render with their own
Remotion project, from their own timeline, one fixed frame per scene. A plan only becomes a
better video when something renders it shot by shot. Assembly is that step: plan to video,
one adapter per engine, shared by every project of the studio (director ADR 009).

## What he chose (round 1, 2026-12-04)

1. **Scope:** assembly takes a shot plan and the project's assets (heroes, scenes, ready
   voice audio and sounds) and builds the video: shots, camera moves, transitions,
   subtitles. Voice, texts and publishing stay in the projects and postpilot.
2. **Assets:** a versioned contract `assets/v1`. The project describes its heroes (poses,
   rig), scenes and audio as files in its own folder; assembly reads them, copies nothing
   and keeps no heroes.
3. **Delivery:** like the director: a live clone `~/.local/share/assembly` on `main`, run as
   a CLI, the contract major pinned by the consumer, golden-frame render tests before merge.
4. **First engine and first consumer:** he asked to agree it with the producer first.

## The producer's agreement (2026-12-04)

The producer leads the team and the order follows its needs. Asked by the director, it
agreed with 1-4 and added:

- **Engine and order:** Remotion 2D first, grown from Hivewood's renderer; Hivewood reel 002
  first, the beekeeper factory second; 3D and paid engines later as new adapters, a paid one
  only through a proposal to him. Check Remotion's licence for commercial use at gate 1.
- **Contracts v1 leave room** for the producer's own channels (its market cards, the
  drafted wild-survival-tales channel): aspect and resolution from the plan or a profile
  (also 16:9), long duration (5-50 min), a narration track that drives the cuts, still and
  clip assets, captions word by word. **Code v1 covers only the Hivewood path**; narrated
  stills and 16:9 long renders come next, before its first channel reaches gate 4 (not
  before late January 2027); generation adapters (TTS, music, image to video, free and
  licensed only) after that.
- **Each asset names its source, licence (commercial use yes / no) and `ai_generated`**; an
  asset without a licence is refused. The AI flag is carried through to postpilot.
- **A render record per output**, next to the video in the consumer's folder, readable with
  `--json`: project, plan id and hash, contract versions, asset hashes, engine and version,
  output hash, render id; duration, aspect, resolution, fps; wall-clock minutes and machine;
  cost in EUR (0 now); failures (stage, shot id, reason, retries, release blocked); which
  assets are AI-generated or third-party with their licences. The plan id flows plan ->
  render record -> postpilot release -> `stats/v1` `plan_id`.
- **Golden frames in this repo come only from generic sample assets**; golden tests with
  a project's heroes live in that project.
- **Order:** assembly gates 1-4 now; the director's T15 (reel 002 as `script/v1` plus a
  checked plan) alongside, as assembly's first real input; the director's T08-T11 after.
- **Must not:** write, change, shorten or translate any words (lines, subtitles, titles), or
  read the brain; keep or copy heroes; publish or call platforms; decide format, style,
  title or cover; quietly simplify a plan it cannot render (fail, naming the shot id);
  spend money or use a tool without commercial rights without his "так"; drop the AI flag,
  strip a watermark, clone a real person's voice, take footage without a recorded licence;
  put assets, renders or anything personal in its repo; change contracts it does not own
  (`shotplan` is the director's, `stats` and `findings` the producer's); block Hivewood's
  daily release (one render at a time, timeouts; it reads the live checkouts of his
  projects and never writes to them).

## Process

Built by the brain's gates: `docs/00-interview.md` .. `docs/03-tasks.md`, then code. Its own
window and checkout; the director does not run these gates from its repo.
