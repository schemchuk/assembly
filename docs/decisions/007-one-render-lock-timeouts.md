# 007 — One render per machine, every stage bounded

Status: accepted 2026-12-04 (gate 3).

**Options.** (a) An OS file lock plus per-stage timeouts, a busy call refused by default;
(b) a queue service; (c) no lock.

**Decision.** (a). `--wait` lets a caller wait; a timeout kills the render tree and writes
the failure.

**Why.** His PC renders for several projects; Hivewood's daily release must never hang
behind another render. A lock file needs no service to run.
