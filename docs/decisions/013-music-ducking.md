# 013 — Ducking is computed from the timeline, not from loudness

Status: accepted 2026-12-10 (gate 3, cycle 2).

**Options.** (a) Gain envelope built from the timeline's voice windows (every line's first
and last frame): the bed drops by `duck_db` while a line plays, with a fixed attack and
release; (b) a side-chain compressor in ffmpeg reacting to the voice's loudness; (c) the
consumer pre-mixes the bed.

**Decision.** (a), in the audio stage of the engine script. Defaults: `gain` -18 dB, duck
a further -10 dB, attack 0.15 s, release 0.5 s, 0.5 s fade in and out at the bed's ends;
all overridable in the `music` entry (assets/v1.4).

**Why.** The windows are already known from `assembly.timing`, so the envelope is a pure
function of the timeline: the same plan and assets give the same audio bytes (T10 holds)
and the bed ducks exactly where the voice is, also under a quiet line a loudness trigger
could miss. A side-chain is tuned by ear and varies with the audio decoder.
