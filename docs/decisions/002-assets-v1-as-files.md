# 002 — `assets/v1`: assets as files, described by one YAML

Status: accepted 2026-12-04 (gate 3).

**Options.** (a) A versioned YAML of files (SVG heroes with fixed part ids and rig numbers,
scene images, voice lines with text and audio, sounds), each with source and licence;
(b) project React components as plug-ins (rejected in round 1); (c) a folder convention
without a manifest.

**Decision.** (a). Licence fields are required; no licence or no commercial use refuses the
asset. Paths stay inside the project folder.

**Why.** Both consumers already draw heroes as SVG with the same part ids and a rig, so the
contract follows proven practice. A manifest makes licences and the AI flag explicit and
checkable; a folder convention would hide them.
