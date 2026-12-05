# Model evaluation and cost estimate

`make eval-llm` requires an explicitly supplied ANTHROPIC_API_KEY environment
variable; without it, the command reports no measurement and exits successfully.
Results and API-reported token usage go to `out/model-evaluation.json` and
`out/model-evaluation.md`, never overwriting the frozen baseline.
`make eval-llm SUBSET=hard MAX_USD=3` isolates the 30 difficult PDFs;
its report uses `out/model-evaluation-hard.json` and the matching Markdown file.
Both variants stop on the next budget check or immediately after reported
usage exceeds MAX_USD (default $3); interrupted reports have no complete metrics.
This is a reactive limit, not a hard spending guarantee: one response may
overshoot it and failed calls may have unreported charges.
`make demo-llm` enables only category proposals, keeping local PDF rules.
`make cost-estimate` (offline) estimates **$8.52 USD** for the evaluation:
113 PDF requests plus a scenario of 452 unresolved line category requests,
236,840 estimated input tokens and 520,704 maximum output tokens in that
scenario. `make cost-estimate SUBSET=hard` estimates **$2.26 USD**:
30 PDF calls plus 120 hypothetical category calls, 62,408 input tokens
and 138,240 output tokens at the caps. Full evaluation needs a separately
approved higher limit if the default is insufficient. The estimator uses UTF-8 JSON bytes / 3, rounded up, plus 100
framing tokens per call; assumes four unresolved 120-character descriptions
per PDF and maximum output lengths. This is not a measurement or a spending
guarantee. Configuration, a 600-call ceiling and [dated pricing](https://platform.claude.com/docs/en/about-claude/pricing)
are in `config/model.example.json` (Claude Sonnet 4.6; 2026-12-02).
