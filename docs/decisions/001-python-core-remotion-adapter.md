# 001 — Python core, Remotion adapter inside

Status: accepted 2026-12-04 (his button).

**Options.** (a) Python CLI and contracts, Remotion project inside the repo driven as a
subprocess; (b) everything in TypeScript/Node.

**Decision.** (a).

**Why.** The director, producer and Hivewood are Python with uv; contracts are validated the
same way and the brain's shared code stays usable. Hivewood's `render.py` already proved the
Python-to-Remotion subprocess path. Remotion stays where it is strong: drawing frames.
