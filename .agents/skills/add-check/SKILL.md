---
name: add-check
description: Add an invoice validation rule with synthetic error injection, paired tests, and a reproducible evaluation.
---

# Add a check

Use a disposable checkout for experiments; work only on synthetic inputs.

1. Read `AGENTS.md`, `invoice_triage/models.py`, `invoice_triage/rules.py` and `invoice_triage/generator.py`. Define the invariant and the Polish reason before writing code. Stop if it requires external tax information.
2. In the generator's injection function add a named bad-data mutation and include its name in the evaluation error list. Inject the new error from a separate sample pool or dedicated seed; preserve existing error assignments and the parity that selects PDF samples. Keep the unmodified good sample. Preserve original benchmark inputs for comparison; new errors imply a new benchmark version.
3. Add the rule to `invoice_triage/rules.py`. Use a stable reason code and a Polish sentence identifying the problem; do not read truth files in production code.
4. Add paired tests (known good and mutated bad) alongside `tests/test_stage_b.py`. Run `make test`. Existing benchmark regression tests may need a separate versioned benchmark for changed inputs; never silently weaken them.
5. Run `make eval`. Compare the contents of results/ against the previous version and explain every change, including error counts and denominators. Review `results/evaluation.md` for the new code; update the table in `README.md` for the new benchmark only after scope approval. Record regressions; never replace the original difficult PDF snapshots or tune against held-out data.
6. Verify the diff contains no credentials, customer data or changes to the frozen difficult assets. Report the command output and any mismatch. Do not commit exploratory changes or publish.
