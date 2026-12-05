# STATUS

Handoff for the next session (updated 2026-12-05).

- **Gate:** 5, code. Tasks in `docs/03-tasks.md` (T01-T11).
- **Done:** T01 (scaffold, CLI `--version`, hygiene test, CI), PR #1.
- **Repo:** public, `schemchuk/assembly` (producer's rule: craft only, no assets, renders or
  anything personal; `tests/test_hygiene.py` guards it, deny list `tests/hygiene_deny.txt`).
- **Next step:** T02 (`assets/v1` contract and loader), branch `feat/T02-assets-v1`, in a
  new window.
- **Carry into T02:** CI warns that `actions/checkout@v4` and `gitleaks-action@v2` run on
  deprecated Node 20; bump `checkout` (and `setup-uv`) to their Node 24 majors.
