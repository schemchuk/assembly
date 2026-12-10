# 011 — Generation is its own step, the render stays offline

Status: accepted 2026-12-10 (gate 3, cycle 2).

**Options.** (a) `assembly sfx` and `assembly music` are separate commands that run before a
render and leave files in the consumer's assets folder; (b) `assembly render` calls the
generator itself when a sound or the bed is missing; (c) a service that generates on demand.

**Decision.** (a). A render never touches the network and never needs the key. A missing
generated sound falls back to the sound the consumer named as `fallback`; a missing bed
means no music. Both are listed in the record.

**Why.** The render is byte-deterministic (T10) and bounded by timeouts (ADR 007);
generation is neither: it is random, slow, metered and can fail. Keeping it out of the
render means a failure of ElevenLabs cannot fail or delay the daily release, tests never
need the network, and the key sits only in the step that spends credits. "Never fails
because generation failed" then holds by construction.
