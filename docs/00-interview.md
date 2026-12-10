# 00 — Interview

Questions and Volodymyr's answers that define goals, constraints and scope.
Each round: max 5-6 questions, closed by a summary he confirms.

## Round 0 — intent (2026-12-04)

See BRIEF.md: his round 1 choices and the producer's agreement.

## Round 1 (2026-12-04, asked in the director's window)

Questions asked, each with a recommendation:

1. **Scope.** Picture by the plan (shots, camera, transitions, subtitles over the project's
   assets and ready audio), everything from plan to file (voice, sounds, cover too), or
   only a translator of the plan into each project's own engine?
2. **First engine and first consumer.** Remotion 2D from Hivewood's renderer, Hivewood
   first; both projects at once; or straight to 3D?
3. **Assets.** A versioned assets contract, or the project's own React components as
   plug-ins?
4. **Delivery.** Live clone + CLI like the director, or a version pinned in each project?

Answers:

1. Picture by the plan (recommended).
2. Not answered: he asked to agree it with the producer first. The producer agreed with the
   recommendation and added conditions (BRIEF.md, "The producer's agreement"). Open: his
   confirmation.
3. A versioned assets contract (recommended).
4. Like the director (recommended).

Open for round 2: his confirmation of 2 with the producer's additions; the room v1
contracts leave for the producer's channels (16:9, long, narration-driven) while v1 code
covers only Hivewood; how a render failure reaches him or the project's bot; Remotion's
licence for commercial use.

Settled before round 2 (2026-12-04): **repo** `schemchuk/assembly`, **public**, like the
director. He created it and asked to agree visibility with the producer; the producer's rule
(its CLAUDE.md: "Public repository: craft only") fits, since assembly keeps no assets,
renders or anything personal. Anything private a consumer needs stays in that consumer.

## Round 2 (2026-12-04, in assembly's own window)

Checked before asking: **Remotion's licence** (github.com/remotion-dev/remotion LICENSE.md):
free for an individual, a for-profit company with up to 3 employees, or a non-profit; a
bigger company needs a paid Company License. He is an individual, so commercial use is free
now; if that changes, a paid licence goes to him as a proposal.

Questions asked, each with a recommendation:

1. **Engine and order** with the producer's additions: Remotion 2D grown from Hivewood's
   renderer, Hivewood reel 002 first, the beekeeper factory second, 3D and paid engines
   later (paid only by a proposal)?
2. **v1 scope:** contracts leave room for the producer's channels (16:9, 5-50 min, narration
   drives cuts, word-by-word captions), code v1 covers only the Hivewood path?
3. **Failures:** how does a failed render reach him: through the calling project's bot,
   the producer's bot, or assembly's own bot?
4. **Hivewood's switch:** keep Hivewood's own renderer as a fallback until reel 002 ships
   through assembly without failures, or replace it at once?

Answers (all as recommended):

1. Yes, as agreed with the producer.
2. Yes: wide contracts, narrow code v1; the rest next, before late January 2027.
3. Through the calling project's bot. Assembly exits non-zero and writes the render record
   (stage, shot id, reason); it sends no messages itself.
4. Hivewood's renderer stays as a fallback until reel 002 ships through assembly without
   failures; then Hivewood retires it in its own window.

## Summary for gate 1 (confirmed by his "так", 2026-12-04)

1. Assembly renders a `shotplan/v1` into a video over a project's assets and ready audio:
   shots, camera moves, transitions, subtitles. Words, voice, publishing stay outside.
2. Assets come through a versioned contract `assets/v1` read from the project's folder;
   every asset names source, licence and `ai_generated`; no licence, no render.
3. Delivered like the director: live clone `~/.local/share/assembly`, CLI, contract major
   pinned by the consumer, golden-frame tests from generic samples before merge.
4. First engine Remotion 2D (free for him as an individual), grown from Hivewood's renderer.
5. First consumer Hivewood reel 002, then the beekeeper factory; 3D and paid engines later,
   paid only by his "так".
6. Contracts v1 leave room for 16:9, long, narrated, word-captioned videos; code v1 covers
   only Hivewood; the rest before late January 2027.
7. Every output gets a render record (`--json`) next to the video; the plan id flows to
   postpilot and `stats/v1`.
8. A failure exits non-zero, names the shot id in the record, and reaches him through the
   calling project's bot. A plan it cannot render fails; it is never quietly simplified.
9. Hivewood keeps its own renderer as a fallback until reel 002 ships cleanly.
10. Never: write or change words, keep heroes, publish, spend money, drop the AI flag,
    change contracts it does not own, block Hivewood's daily release.

## Round 3 — generated sound and music (2026-12-10, issue #15; heads-up issue #16)

Why a new round: the spec lists generation (TTS, music) as work after v1, and the producer
now asks for it (issue #15): sound effects and music through ElevenLabs. A big change, so the
gates run again for this cycle. Checked before asking: he moved the ElevenLabs account to a
paid plan (Starter) on 2026-12-10; the terms of the plan for commercial use are to be read
and recorded when the licence field is written. The API key is in his `.env` (git-ignored).

Questions asked, each with a recommendation:

1. **Scope:** `assembly sfx` and `assembly music` in one cycle, or sfx first?
2. **Licence:** until the account has a commercial licence, only recorded fixtures?
3. **API key:** only in the consumer's `.env`, spending in the render record?
4. **Music under voice:** ducking by assembly in the audio track (`assets/v1.4`), no music
   in the shot plan unless one bed is not enough?
5. **Generation failure:** the render does not fail; it falls back to the consumer's own
   sounds and no music, and the record names it?
6. **Issue #16** (Hivewood's drawn-art track): not built now, only kept in mind for the rig
   and layer formats until Hivewood closes its spec?

Answers (all as recommended, with one change to 2):

1. Together, as two tasks (sfx first: it replaces Hivewood's nine synthesized sounds).
2. The paid plan is in place, so real generation for published videos is allowed once the
   key is in the consumer's `.env`. Tests and CI still use recorded fixtures and never call
   the API.
3. Yes: key only in `.env`, credits per render into the record.
4. Yes: assembly ducks the bed in the audio track; `shotplan` is touched only if needed.
5. Yes, as a named exception to "never quietly simplify": always visible in the record.
6. Yes: not built now, kept in mind.

## Summary for gate 1, cycle 2 (generated sound and music; confirmed by his "так", 2026-12-10)

1. `assembly sfx`: a prompt (plan `sound` text or a consumer's sound list) becomes a WAV in
   the consumer's assets folder, with duration and loop options; a made sound is kept and
   reused by id, never generated twice.
2. `assembly music`: one instrumental bed per video from a brief (mood, tempo, length of the
   video), optional cue points, ducked under the voice by assembly.
3. Contract `assets/v1.4` gets a `music` entry; every generated file records source
   `elevenlabs`, model, prompt, account plan, date and licence, and keeps `ai_generated`.
4. Only `sound-effects` and `music` skills of `elevenlabs/skills` (MIT) are vendored, pinned
   to a commit, after the usual safety check; no voice cloning, no dubbing.
5. The key lives only in the consumer's `.env`; credits used go into the render record.
6. A generation failure never fails a render: fallback to the consumer's own sounds and no
   music, named in the record.
7. Tests and CI use recorded fixtures only; real calls happen in the consumer's runs.
8. `shotplan` (the director's) changes only through a PR there, if one bed is not enough.
9. Accepted when a Hivewood reel renders with its nine sounds made by `assembly sfx` and a
   music bed under the voice, the record lists every generated file with its licence, and
   the daily release runs on time.
10. Issue #16 (drawn art) is not in this cycle; its rig and layer needs are kept in mind.

## Round 4 — drawn-art rigs and layered scenes (2026-12-10, issue #16)

Why a new round: the first consumer opened a new art track (hand-drawn vector heroes that
walk, layered 9:16 locations in four times of day; its own spec and ADRs are approved there).
Assembly's rig format (a fixed list of part ids, five poses, one flat scene image) cannot
carry it. Issue #16 was a heads-up; the producer now asks for the work, in the order the
consumer's pilot needs.

Questions to him at gate 1, each with a recommendation (answers to be written here):

1. Is the format change in scope for assembly, or does the consumer keep its own renderer for
   the drawn style? Recommend: in scope. Two renderers drifting apart was the reason for
   `assembly` in the first place; the consumer's own render stays the fallback and both read
   the same numbers.
2. Rigs list their own part ids in `assets/v1.5` (today a fixed list). Recommend: yes; a
   consumer without the new fields renders as before.
3. Movements (`walk`, then `wave`, `sit`, `carry`, `look_around`, `hands_on_hips`,
   `head_shake`) as data: per part, per phase, in the consumer's rig file, not in assembly's
   code. Recommend: yes; assembly keeps only the interpreter and golden frames.
4. A hero may cross the frame during a shot (walk in, walk out). Recommend: an entry in
   assets with start and end `where` and timing; the director's `shotplan` does not change.
5. Scenes as ordered layers with a flat still as the fallback; layers feed parallax.
   Recommend: yes, parallax strength is a profile number, default small.
6. Order: the pilot (one human rig, one location) first and his look; special rigs (a held
   prop and a tail; a four-legged rig) last, after his word on the pilot. Recommend: yes.

## Summary for gate 1, cycle 3 (drawn-art rigs and layered scenes; confirmed by his "так", 2026-12-10)

Answers as recommended above; he approved all gates of cycle 3 on 2026-12-10.
