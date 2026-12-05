# STATUS

Handoff for the next session (updated 2026-12-05).

- **Gate:** 5, code. Tasks in `docs/03-tasks.md` (T01-T11).
- **Done:** T01 (scaffold, CLI, hygiene, CI) PR #1; T02 (`assets/v1` schema, loader
  `assembly.assets.load`, samples in `schema/samples/`) PR #2.
- **Repo:** public, `schemchuk/assembly` (producer's rule: craft only, no assets, renders or
  anything personal; `tests/test_hygiene.py` guards it, deny list `tests/hygiene_deny.txt`).
- **Next step:** T03 (`render/v1` record), branch `feat/T03-render-v1`, in a new window.
- **Notes:** samples validate with `check_files=False` (no media yet); generic sample
  files come with the golden-frame task. `setup-uv` has no moving major tag: pin full
  versions. Merge PRs without asking him; only the agreed cases (rules: git.md) need his OK.
