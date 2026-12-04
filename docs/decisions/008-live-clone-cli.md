# 008 — Live clone and CLI, like the director

Status: accepted in gate 1 (round 1, answer 4).

**Decision.** `~/.local/share/assembly` on `main`, run with `uv run --project`; the engine's
Node dependencies installed by `assembly setup` from a pinned lockfile; consumers pin
contract majors only.

**Why.** One copy for every project; fixes reach all at once; contract majors protect them.
