# 006 — Lip sync from the line audio

Status: accepted 2026-12-04 (gate 3).

**Options.** (a) Assembly computes mouth levels per frame from loudness; (b) each project
supplies mouth levels.

**Decision.** (a); a project may still supply levels per line, which then win.

**Why.** Hivewood already proved the loudness method; both consumers need it, so it belongs
in the shared step, not copied into each project.
