# Coding agent instructions

Run from the repository root with Python 3.11. Configuration lives in `config/`;
the `categories` and `mapping` paths in `config/config.json` are relative to that directory.

- `make setup`: install pinned dependencies in the project virtual environment.
- `make generate`: rebuild synthetic demo and measurement fixtures in `out/generated/`.
- `make demo`: offline triage, SQLite registry and CSV outputs for two demo months.
- `make eval`: measure XML and easy PDFs with prior-month context; report the frozen C1 and C2 difficult PDF measurements; writes JSON and Markdown.
- `make test`: offline regression tests; optional cached schema validation.
- `make schema`: explicitly fetch the official FA(3) XSD and its dependencies.
- `.venv/bin/ruff check .`: lint.

## Boundaries

Use only synthetic data; never submit these fixtures to an accounting or tax system.
Never commit credentials, real invoices, personal information or private traces.
The held-out PDFs and truth in `data/hard/` are frozen by `data/hard.sha256`.
Never tune extraction rules against them. Commit extraction rules before the
first held-out measurement. Do not alter them, inspect their layouts for tuning, or couple
production readers to their names, templates or truth. Normal generation must
not touch them. Keep tests offline; schema retrieval is opt-in.

## Changes

Add a focused regression test, then run the full suite. Keep extracted values
separate from validation decisions. Preserve missing fields and explicit
read failures. Report only reproducible measurements. Do not add paid API
calls or publish artifacts without explicit permission.

Rules and registry must never consume truth or identify invoices by filename.
Evaluation may load truth only after routing; explicit paired scenarios may then be assembled without passing truth to the pipeline.

## Optional model and agents

- `make eval-llm`: explicitly opt in to the model variant using ANTHROPIC_API_KEY;
  without it the command reports not measured. Never run it with a key without
  authorization. Its output stays in out/, separate from baseline results.
- `make cost-estimate`: offline token/cost scenario; no API connection.
  Use `SUBSET=hard` with either evaluation or estimate for only the 30 difficult PDFs.
  Model evaluation defaults to a reactive reported-cost limit of `MAX_USD=3`;
  an interrupted run records usage, not complete metrics.
- `add-check`: add validation with paired synthetic tests and versioned results.
- `configure-office`: use a closed category list and custom CSV mapping.
- `exception-explainer`: draft a Polish exception message from out/wyjatki.csv;
  write only out/wiadomosc-do-klienta.md and never send it.
- `make demo-llm`: explicit opt-in for category proposals only, retaining local PDF rules.
