# 010 — Hivewood's switch to assembly

Status: accepted in gate 1 (round 2, answer 4).

**Decision.** Assembly rewrites the generic parts of Hivewood's renderer (rig, poses,
caption, audio, lip sync) without its heroes or scenes. Hivewood exports scenes as images,
writes its `assets.yaml` and renders reel 002 through assembly, keeping its own renderer as
fallback until 002 ships without failures. Hivewood's changes are its own tasks, in its own
window.

**Why.** Daily releases keep going while assembly is young; assembly never writes to
Hivewood.
