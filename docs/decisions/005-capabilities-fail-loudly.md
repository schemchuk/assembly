# 005 — Adapter capabilities; unsupported means fail

Status: accepted 2026-12-04 (gate 3).

**Options.** (a) Each adapter declares what it renders; the check refuses a plan asking for
more, by shot id and field; (b) map unsupported elements to the nearest supported one.

**Decision.** (a). `assembly capabilities --json` publishes the list.

**Why.** (b) is a quiet simplification, which the producer forbade. A declared list also
lets the director choose to avoid what an engine cannot do.
