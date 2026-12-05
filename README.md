# Invoice Triage

A local invoice triage prototype for accounting offices: check monthly purchase
invoices, export clean records and explain why other documents need review.

**Wrong invoices marked ready to post: 0 of 50 bad XML files and 0 of 30 bad easy PDFs.**
"Untouched" means a correct invoice went through with no human step: 100 of 150 XML files,
45 of 78 easy PDFs and 0 of 30 difficult (scanned-style) PDFs, which all go to the review queue.
Synthetic invoices only; the model path is not measured (see Results).

```mermaid
flowchart LR
    A[Monthly documents] --> B[XML / PDF text readers]
    A -. opt-in PDF text .-> M[Model JSON extraction]
    M --> C
    C -. unresolved descriptions .-> K[Model category proposals]
    K --> C
    B --> C[Decimal checks + category rules]
    R[(Local SQLite registry)] <--> C
    C --> D[Ready CSV]
    C --> E[Exception CSV + reasons]
    T[Synthetic truth] -. evaluation only .-> F[Measured outcomes]
    D --> F
    E --> F
```

## Quickstart

```sh
make setup
make demo
make eval
```

Python 3.11 required. Setup downloads pinned dependencies. Demo, evaluation
and `make test` run locally afterward without a network connection, API key
or paid service. The demo runs in under one minute on the measured machine. Inputs are regenerated under `out/generated/`.

## What it does

The demo routes two monthly batches for one fictional buyer exactly once per input.
`out/gotowe.csv` contains records passing supported checks; `out/wyjatki.csv`
lists document, supplier and Polish reasons for review, including prior-month
and cross-format duplicates. Neither output posts transactions.

## How it works

- Independent Decimal checks compare line and document amounts and VAT rates; an absolute tolerance avoids rounding false alarms.
- Bounded XML parsing rejects DTDs and entity declarations rather than resolving external resources.
- Local PDF extraction uses field confidence; missing or conflicting values go to review. Declared line VAT and rate totals are checked; absence of procedure annotations requires complete supported extraction.
- SQLite stores seller NIP + normalized invoice number across months; chronological processing and a client-specific registry are required.
- `categories.json` contains the closed list and keyword rules; unresolved lines may get an opt-in model proposal, but the local allowlist and confidence threshold enforce `?` for uncertain or invalid results.
- `categories.kpir.example.json` illustrates KPiR categories; `mapping.example.json` maps CSV headings. Synthetic truth is separate from routing, and difficult PDFs are frozen by SHA-256.

FA(3) is the official structured invoice template from February 2026.
The [official XSD](https://crd.gov.pl/wzor/2025/06/25/13775/schemat.xsd)
is not redistributed (terms not confirmed). Run `make schema` to fetch it
(network required); `make test` checks error-free XML against cached XSD or explicitly skips that test.

[Ministry of Finance schedule](https://podatki.gov.pl/aktualnosci/ostatni-etap-wdrozenia-ksef-zmiany-od-1-stycznia-2027-r)
(checked 2026-12-02): KSeF issuance began 1 February 2026 for taxpayers with
2024 VAT-inclusive sales above PLN 200 million, then most others 1 April 2026.
The transition for monthly invoiced sales up to PLN 10,000 gross and certain
cash-register invoices ends 1 January 2027; statutory exceptions apply.

## Results

| Metric | XML | Easy PDF | Difficult PDF C1 (e428edf) | Difficult PDF C2 |
|---|---:|---:|---:|---:|
| Bad documents in ready | 0/50 (0.0%) | 0/30 (0.0%) | 0/0 (n/a) | 0/0 (n/a) |
| Good documents unnecessarily queued | 0/100 (0.0%) | 3/48 (6.25%) | 30/30 (100.0%) | 30/30 (100.0%) |
| Untouched | 100/150 (66.67%) | 45/78 (57.69%) | 0/30 (0.0%) | 0/30 (0.0%) |
| Detected: bad_sum | 5/5 | 2/2 | 0/0 | 0/0 |
| Detected: bad_nip | 5/5 | 3/3 | 0/0 | 0/0 |
| Detected: duplicate_batch | 5/5 | 2/2 | 0/0 | 0/0 |
| Detected: duplicate_previous | 5/5 | 3/3 | 0/0 | 0/0 |
| Detected: duplicate_xml_pdf | 0/0 | 5/5 | 0/0 | 0/0 |
| Detected: bad_date | 5/5 | 3/3 | 0/0 | 0/0 |
| Detected: wrong_buyer | 5/5 | 2/2 | 0/0 | 0/0 |
| Detected: bad_vat | 5/5 | 3/3 | 0/0 | 0/0 |
| Detected: unsupported_procedure | 5/5 | 2/2 | 0/0 | 0/0 |
| Detected: foreign_currency | 5/5 | 3/3 | 0/0 | 0/0 |
| Detected: correction | 5/5 | 2/2 | 0/0 | 0/0 |
| Field accuracy: number | 150/150 (100.0%) | 78/78 (100.0%) | 0/30 (0.0%) | 0/30 (0.0%) |
| Field accuracy: issue_date | 150/150 (100.0%) | 78/78 (100.0%) | 0/30 (0.0%) | 0/30 (0.0%) |
| Field accuracy: seller_nip | 150/150 (100.0%) | 78/78 (100.0%) | 10/30 (33.33%) | 10/30 (33.33%) |
| Field accuracy: buyer_nip | 150/150 (100.0%) | 78/78 (100.0%) | 10/30 (33.33%) | 10/30 (33.33%) |
| Field accuracy: net | 150/150 (100.0%) | 78/78 (100.0%) | 0/30 (0.0%) | 0/30 (0.0%) |
| Field accuracy: vat | 150/150 (100.0%) | 78/78 (100.0%) | 0/30 (0.0%) | 0/30 (0.0%) |
| Field accuracy: gross | 150/150 (100.0%) | 78/78 (100.0%) | 10/30 (33.33%) | 10/30 (33.33%) |
| Field accuracy: currency | 150/150 (100.0%) | 78/78 (100.0%) | 30/30 (100.0%) | 30/30 (100.0%) |

| Round | Easy PDF bad ready | Easy PDF good queued | Easy PDF untouched | Difficult PDF untouched |
|---|---:|---:|---:|---:|
| C1 (code e428edf) | 0/30 | 48/48 | 0/78 | 0/30 |
| C2 (code 829f05c) | 0/30 | 3/48 | 45/78 | 0/30 |

C2 followed observation of aggregate C1 results, so its difficult result is weaker evidence.
Three good easy PDFs are queued because XML-only duplicate context comes first.
No injected errors exist in the difficult cohort: 0/0 is not evidence of detection.

Reproduce: `make eval` writes `results/evaluation.json` and `results/evaluation.md`.
XML-only and prior-month XML supply context but do not enter PDF denominators;
explicit cross-format pairs are measured separately. Demo supplies both representations.
The two difficult aggregates (`results/difficult-evaluation-c1.json`, `results/difficult-evaluation-c2.json`) are preserved.
An independent reviewer can delete the C2 snapshot in a separate checkout to remeasure;
C1 uses code `e428edf`. Never tune on the held-out set.
Measured on Apple Silicon Mac (2026-12-02); category keywords reflect synthetic descriptions.

| Variant | Measured results |
|---|---|
| With model (XML categories, easy and difficult PDF extraction) | Not yet measured |
| With model (30 difficult PDFs only) | Not yet measured |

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
are in `model.example.json` (Claude Sonnet 4.6; 2026-12-02).

## Data and AI

Default commands send nothing off-device after setup. Explicit model commands
send PDF text or unresolved item descriptions and the allowed category list
to the API provider. All bundled examples are synthetic; for real client
documents an accounting office needs a data processing agreement with the
provider and a privacy/security review before enabling this path.

## Working with agents

- `add-check`: invoke the skill to add a rule, synthetic error and paired tests.
- `configure-office`: invoke the skill to adapt categories and CSV mapping.
- `exception-explainer`: ask the agent to read the demo exceptions and draft
  a Polish client message in out/wiadomosc-do-klienta.md; it sends nothing.

## Limits

- Synthetic data only; never submit these documents to a real accounting or
  tax system. Artificial NIPs are checksum-generated or intentionally invalid, not registry verified.
- No OCR for scans or photos. PDF labels, tables and layouts outside the
  supported patterns need manual review; no inferred line VAT. An absent
  procedure annotation is accepted only with complete supported text extraction;
  an invoice missing a legally required annotation can still be wrong.
- No KSeF API integration; files are local fixtures, not issued KSeF invoices.
- No VAT whitelist lookup or VAT deduction-limit verification.
- No tax advice or posting. The rules cover only the supported synthetic
  invoice subset; line VAT must be present. Duplicate checks assume chronological
  processing of one monthly batch per client and a client-specific registry.
  Difficult PDFs remain 0/30 untouched; no injected errors in that cohort.
- The model path is tested with a stub, not a live API. Literal text matching
  cannot establish correct field attribution; model confidence is not calibrated.
  Real-document use would require representative validation, access controls,
  privacy review and independent testing.

Code and synthetic fixtures: MIT (bundled font: SIL OFL).

## Who did what

- **The owner (a person):** chose the task, wrote the acceptance criteria and the limits (synthetic invoices only, no paid calls without a go-ahead), and accepted each build stage.
- **AI agents (coding agents):** wrote the code, the tests, the invoice generator and the documentation; separate agent reviews checked each stage.
- **Checked by:** the unit tests, the stage gates and the reproducible results above. No person reviewed the code line by line. The live model path has not been run, and hosted CI has not run yet because the repo is not published.
