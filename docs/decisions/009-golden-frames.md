# 009 — Golden frames from generic samples

Status: accepted 2026-12-04 (gate 3).

**Options.** (a) Render chosen still frames from generic samples and compare pixels with a
small tolerance; (b) compare whole video hashes; (c) no visual tests.

**Decision.** (a). Samples are made for this repo (CC0); golden frames with a project's
heroes live in that project.

**Why.** Video hashes break on encoder changes; still frames catch camera and layout bugs
and stay cheap in CI. The public repo stays free of consumers' art.
