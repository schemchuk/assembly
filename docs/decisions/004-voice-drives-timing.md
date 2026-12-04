# 004 — Voice drives timing

Status: accepted 2026-12-04 (his button).

**Options.** (a) Real line audio sets the length of shots with lines, silent shots keep
the plan's length, changes recorded; (b) the plan's lengths rule, a line that does not fit
fails; (c) the director plans from real durations (needs a change to `script/v1`).

**Decision.** (a). If the total leaves the planned length by more than the style tolerance
(default 15%), the render fails naming the shot.

**Why.** Voice cannot be cut (no word changes); stretching a shot keeps every planned shot,
size and move, so the plan is not simplified. Every change is visible in the record, and
the director can learn from it. (c) stays open as a later proposal to the director.
