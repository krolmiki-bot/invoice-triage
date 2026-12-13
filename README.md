# Invoice Triage

A local tool for accounting offices that checks purchase invoices and separates ready records from those needing human review.

## The problem

Every month an accounting office receives a batch of XML and PDF invoices from a client.
Someone has to check amounts, tax IDs (NIP), duplicates and dates by hand.
A missed error can carry through into bookkeeping.

## The solution

Run the batch through local validation rules before booking anything.
Invoices that pass the supported checks go into a ready CSV; uncertain or invalid ones go into an exceptions CSV with reasons in Polish.
A person decides what to do with the exceptions; nothing is posted automatically.
In practice: instead of checking every invoice by eye, a person gets a short list of the doubtful ones, each with a reason in plain Polish (for example "seller's tax ID has an invalid checksum" or "the same invoice is already in this batch").

**Offline evaluation (synthetic invoices, `make eval`):** none of 80 deliberately broken invoices (50 XML, 30 easy PDF) was marked ready. Of the correct ones, 100 of 100 XML and 45 of 48 easy PDFs went straight through. On 30 harder, differently laid-out PDFs the tool cannot read the fields reliably yet, so all 30 go to a person (no broken invoices were injected there, so this says nothing about detection).

![Demo terminal with invoice totals and Polish exception reasons](docs/img/demo.png)

*Excerpt of the actual demo using synthetic invoices: ready records, exceptions and why checks flagged them.*

## Process: before and after

```mermaid
flowchart LR
    subgraph T["Today (manual)"]
        A1["Accountant opens each invoice"] --> A2["Accountant checks amounts, tax ID, duplicates, dates by hand"]
        A2 --> A3["Accountant books the invoices"]
    end
    subgraph R["With this repo"]
        B1["Tool reads XML / PDF batch"] --> B2["Tool runs local checks"]
        B2 --> B3["Ready CSV"]
        B2 --> B4["Exceptions CSV with reasons"]
        B4 --> B5{"Person decides on each exception"}
    end
```

| Step | Today | With this repo | Who decides |
|---|---|---|---|
| Read the batch | Person opens each invoice | Tool reads XML and text PDFs | Tool reads, person reviews output |
| Check amounts, tax ID, duplicates, dates | By eye | Local rules; failures get a reason in Polish | Rules flag, person judges |
| Sort the batch | Mentally or in a spreadsheet | Ready CSV and exceptions CSV | Rules propose the split |
| Handle doubtful invoices | Person investigates | Person works from the exceptions list | Person |
| Book | Person | Not done by the tool; nothing is posted automatically | Person |

## Quickstart

```sh
git clone <this repo> && cd invoice-triage
make quickstart      # setup (once), demo, evaluation
```

Measured 2026-12-12 on an Apple Silicon Mac: `git clone` + `make quickstart` took **8 s** (dependency download about 120 MB, no API key). It prints the triage of two monthly batches and the evaluation table. The steps one by one: `make setup`, `make demo`, `make eval`, `make test`.

Requirements: macOS or Linux, Python 3.11+.
Setup downloads pinned dependencies; use `make setup PYTHON=python3` to select another compatible interpreter.
After setup, demo, evaluation and tests run offline without an API key or paid service.
Inputs are regenerated under `out/generated/`.

## What it does

The demo routes two monthly batches for one fictional buyer exactly once per input.
`out/gotowe.csv` contains records passing supported checks; `out/wyjatki.csv`
lists document, supplier and Polish reasons for review, including prior-month
and cross-format duplicates. Neither output posts transactions.

![Exception CSV preview showing documents, suppliers and reasons](docs/img/exceptions.png)

*First five rows and selected columns from the real exception CSV generated with synthetic data.*

Regenerate both screenshots with `python3 scripts/screenshots.py` after setup (requires Chrome; set `CHROME_BIN` to its executable if needed).

## Who is this for

- Accounting offices sorting monthly purchase invoices before bookkeeping.
- Small-business accounting teams that want a separate queue for manual checks.
- Before real deployment, validate against representative invoices, adapt categories and CSV mapping, and address the security and integration gaps in [Limits](#limits).

## How it works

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

- Independent Decimal checks compare line and document amounts and VAT rates; an absolute tolerance avoids rounding false alarms.
- Bounded XML parsing rejects DTDs and entity declarations rather than resolving external resources.
- Local PDF extraction uses field confidence; missing or conflicting values go to review. Declared line VAT and rate totals are checked; absence of procedure annotations requires complete supported extraction.
- SQLite stores seller NIP + normalized invoice number across months; chronological processing and a client-specific registry are required.
- `config/categories.json` contains the closed list and keyword rules; unresolved lines may get an opt-in model proposal, but the local allowlist and confidence threshold enforce `?` for uncertain or invalid results.
- `config/categories.kpir.example.json` illustrates KPiR categories; `config/mapping.example.json` maps CSV headings. Synthetic truth is separate from routing, and difficult PDFs are frozen by SHA-256.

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

| Round | Easy PDF bad ready | Easy PDF good queued | Easy PDF untouched | Difficult PDF untouched |
|---|---:|---:|---:|---:|
| C1 (code e428edf) | 0/30 | 48/48 | 0/78 | 0/30 |
| C2 (code 829f05c) | 0/30 | 3/48 | 45/78 | 0/30 |

C2 followed observation of aggregate C1 results, so its difficult result is weaker evidence.
Three good easy PDFs are queued because XML-only duplicate context comes first.
No injected errors exist in the difficult cohort: 0/0 is not evidence of detection.

Reproduce: `make eval` writes `results/evaluation.json` and [results/evaluation.md](results/evaluation.md)
(full table, with detection per error type and field accuracy). XML-only and prior-month XML supply
context but do not enter PDF denominators; explicit cross-format pairs are measured separately. Demo supplies both representations.
The two difficult aggregates (`results/difficult-evaluation-c1.json`, `results/difficult-evaluation-c2.json`) are preserved.
An independent reviewer can delete the C2 snapshot in a separate checkout to remeasure;
C1 uses code `e428edf`. Never tune on the held-out set.
Measured on Apple Silicon Mac (2026-12-02); category keywords reflect synthetic descriptions.

| Variant | Measured results |
|---|---|
| With model (XML categories, easy and difficult PDF extraction) | Not yet measured |
| With model (30 difficult PDFs only) | Not yet measured |

`make eval-llm SUBSET=hard MAX_USD=3` measures the 30 difficult PDFs with the model; it needs an explicitly supplied ANTHROPIC_API_KEY.
`make cost-estimate SUBSET=hard` (offline) estimates **$2.26 USD** for them; this is not a measurement or a spending guarantee.
Commands, limits and estimation method: [docs/cost.md](docs/cost.md).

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
- **Checked by:** the unit tests, the stage gates and the reproducible results above. No person reviewed the code line by line. The live model path has not been run. GitHub Actions CI runs `make setup` and `make test` on every push to `main`.
