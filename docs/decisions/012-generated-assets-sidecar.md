# 012 — A generated file carries its provenance in a sidecar

Status: accepted 2026-12-10 (gate 3, cycle 2).

**Options.** (a) `<name>.gen.json` next to each generated WAV, in the consumer's assets
folder, plus the usual `source` / `licence` / `commercial` / `ai_generated` fields in the
consumer's `assets.yaml`; (b) assembly rewrites the consumer's `assets.yaml`; (c) one ledger
file for the whole project.

**Decision.** (a). The sidecar holds source `elevenlabs`, model id, prompt, parameters
(duration, loop, brief), the account's plan, date, credits used, output SHA-256 and the
licence read from the plan's terms. The command prints the `sounds:` / `music:` YAML entry;
the consumer adds it (assembly never rewrites a consumer's file). The loader refuses an
entry with `ai_generated: false` whose file has a sidecar, and a generated entry without
one. The sound id is the key: an id whose WAV and sidecar exist and match the prompt is
reused, never generated again; a changed prompt needs `--force`.

**Why.** Provenance must travel with the file and survive a copy; spec AC 12 wants every
generated file in the record with the licence; the record only reads sidecars. Rewriting
YAML would lose the consumer's comments and break "assembly writes only what it is asked".
