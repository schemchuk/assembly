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
