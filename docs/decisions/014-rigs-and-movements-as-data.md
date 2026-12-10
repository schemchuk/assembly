# 014 — Rigs and movements are data the consumer passes, not code assembly owns

Status: accepted 2026-12-10 (gate 3, cycle 3).

**Options.** (a) The engine knows each hero kind (human, quadruped) and its movements in
code; (b) the consumer passes parts, points and movement phases in `assets`, the engine
interprets them; (c) the consumer renders hero frames itself and assembly only composes.

**Decision.** (b). `assets/v1.5` carries `hero.parts`, `hero.points`, `hero.moves`; the engine
has one interpreter (an eased blend of phases, looped) and a few rig features (held part,
own-animation part, quadruped phases).

**Why.** A new movement or hero is then a data change in the consumer, and the consumer's own
render reads the same numbers, so the two renderers cannot drift (golden frames compare
them). (a) puts a consumer's art decisions into a public, generic repo; (c) loses the
camera, transitions and the record. Heroes without the new fields keep today's path, so
cycle 1 and 2 stay valid.
