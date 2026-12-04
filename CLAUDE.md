# Assembly

Read BRIEF.md (Volodymyr's intent and the producer's agreement) and docs/STATUS.md (where we
are) before anything else.

Uses Volodymyr's brain: his rules for coding agents come into every Claude Code session from
the brain plugin. Agents without the plugin read `~/.local/share/brain/rules/*.md` at session
start. This file holds project facts only; where it says more than the brain, this file wins.

## Process
Built by the gates of the brain (`docs/00-interview.md` .. `docs/03-tasks.md`). No code and
no stack choice before gate 3. Task branches: `feat/<task-id>-<slug>`.

## Neighbours
- `../producer`: leads the team, assembly included; the order of work follows its needs.
- `../director`: writes the `shotplan` assembly renders; the contract is the director's.
- `../postpilot`: publishes what assembly renders. Not an assembly concern.
- `../../../hivewood`: first consumer (reel 002); `../../../beekeeper-ai-integrator`: second.
  Read their live checkouts, never write to them from here.
- Assembly stays generic: no heroes, worlds or casts of any consumer project in here.
