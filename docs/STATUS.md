# STATUS

Handoff for the next session (updated 2026-12-05).

- **Gate:** 5, code. Tasks in `docs/03-tasks.md` (T01-T11).
- **Done:** T01 (scaffold, CLI, hygiene, CI) PR #1; T02 (`assets/v1` schema, loader
  `assembly.assets.load`, samples in `schema/samples/`) PR #2; T03 (`render/v1` schema,
  `assembly.record` writer/reader, `assembly record <video> [--json]`, sample records) PR #3;
  T04 (`assembly.plan.load`, `assembly check`, `assembly capabilities`) PR #4.
- **Repo:** public, `schemchuk/assembly` (producer's rule: craft only, no assets, renders or
  anything personal; `tests/test_hygiene.py` guards it, deny list `tests/hygiene_deny.txt`).
- **Next step:** T05 (timing and lip sync), branch `feat/T05-timing-lipsync`.
  The director's clone: `~/.local/share/director`, or `ASSEMBLY_DIRECTOR` (CI checks it
  out into `.director`).
- **Notes:** samples validate with `check_files=False` (no media yet); generic sample
  files come with the golden-frame task. `setup-uv` has no moving major tag: pin full
  versions. Plan `sound` text maps to a sound id (lower case, `-`).
  Record: `third_party` means licence is not `own`; `machine` is the host name,
  written only into the consumer's folder. Merge PRs without asking him; only the agreed cases (rules: git.md) need his OK.
