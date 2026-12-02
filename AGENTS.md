# Coding agent instructions

Run from the repository root with Python 3.11.

- `make setup`: install pinned dependencies in the project virtual environment.
- `make generate`: rebuild synthetic demo and measurement fixtures in `out/generated/`.
- `make demo`: offline triage, SQLite registry and CSV outputs for two demo months.
- `make eval`: regenerate and measure the XML batch with prior-month context; writes reproducible JSON.
- `make test`: offline regression tests; optional cached schema validation.
- `make schema`: explicitly fetch the official FA(3) XSD and its dependencies.
- `.venv/bin/ruff check .`: lint.

## Boundaries

Use only synthetic data; never submit these fixtures to an accounting or tax system.
Never commit credentials, real invoices, personal information or private traces.
The held-out PDFs and truth in `data/hard/` are frozen by `data/hard.sha256`.
Do not alter them, read their layouts to design extraction rules, or couple
production readers to their names, templates or truth. Normal generation must
not touch them. Keep tests offline; schema retrieval is opt-in.

## Changes

Add a focused regression test, then run the full suite. Keep extracted values
separate from validation decisions. Preserve missing fields and explicit
read failures. Report only reproducible measurements. Do not add paid API
calls or publish artifacts without explicit permission.

Rules and registry must never consume truth or identify invoices by filename.
Evaluation may load truth only after routing. Keep PDF reading deferred until its stage.
