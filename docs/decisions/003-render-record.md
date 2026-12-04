# 003 — Render record `render/v1` next to the video

Status: accepted 2026-12-04 (gate 3).

**Options.** (a) A JSON file `<video>.render.json` with a schema, written on success and
failure; (b) a central database in assembly; (c) a log line only.

**Decision.** (a), with every field the producer asked for (spec F4).

**Why.** The record travels with the video to postpilot without a shared store; assembly
keeps nothing personal; a schema lets postpilot and the producer read it safely.
