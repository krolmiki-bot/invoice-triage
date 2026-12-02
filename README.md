# Invoice Triage

A local invoice triage prototype for accounting teams: check monthly purchase
invoices, export clean records and explain why other documents need review.

```mermaid
flowchart LR
    A[Monthly documents] --> B[Bounded XML reader]
    B --> C[Decimal checks + category rules]
    R[(Local SQLite registry)] <--> C
    C --> D[Ready CSV]
    C --> E[Exception CSV + reasons]
    A -->|PDF reader pending| E
    T[Synthetic truth] -. evaluation only .-> F[Measured outcomes]
    D --> F
    E --> F
```

**0/50 bad XML documents marked ready · 0/100 good XML documents
unnecessarily queued · 100/150 documents untouched (66.67%).**
Synthetic measurement only; PDF extraction is not yet implemented.

## Quickstart

```sh
make setup
make demo
make eval
```

Python 3.11 required. Setup downloads pinned dependencies. Demo, evaluation
and `make test` run locally afterward without a network connection, API key
or paid service. Run time for the demo is below one minute on the measured
machine. Inputs are regenerated under `out/generated/`.

## What it does

The demo processes two monthly batches for one fictional buyer. Every supplied
XML or PDF is routed exactly once. `out/gotowe.csv` contains records that pass
the supported checks; `out/wyjatki.csv` lists the file, invoice number, supplier
and Polish reasons for review, including duplicate invoices from the prior
month. Unsupported PDFs are queued rather than guessed. These outputs do not
post transactions or establish tax compliance.

## How it works

- Decimal checks compare independent document and line totals, VAT rates and
  amounts, with a configurable PLN 0.01 absolute tolerance.
- The bounded XML reader rejects DTDs and entity declarations, disables external
  resource resolution and preserves missing values.
- A SQLite registry detects repeated seller NIP + normalized invoice number
  across earlier months. Same-month reruns check the supplied batch afresh.
- `categories.json` defines a closed list and keyword rules. Unknown or
  conflicting categories produce `?` and go to review; a second example uses
  KPiR columns. `mapping.example.json` maps CSV headings to extracted fields.
- Seeded synthetic documents and truth are separate from the checking pipeline.
  Evaluation loads truth only after processing. The difficult PDF set is
  frozen by SHA-256.

FA(3) is the official structured invoice template from February 2026.
The [official XSD](https://crd.gov.pl/wzor/2025/06/25/13775/schemat.xsd)
and its dependencies are not redistributed: their redistribution terms were
not confirmed. Run `make schema` once (network required), then `make test`
to validate the error-free baseline XML locally. Deliberately malformed fixtures
are tested separately. Without the cached files, the schema
test explicitly skips; all other tests still run.

According to the [Ministry of Finance schedule](https://podatki.gov.pl/aktualnosci/ostatni-etap-wdrozenia-ksef-zmiany-od-1-stycznia-2027-r)
(checked 2026-12-02), mandatory KSeF issuance began on 1 February 2026
for taxpayers with 2024 VAT-inclusive sales above PLN 200 million,
followed by most remaining taxpayers on 1 April 2026. The transition
for the smallest businesses (monthly invoiced sales up to PLN 10,000 gross)
and certain cash-register invoices ends on 1 January 2027.
Statutory exceptions still apply; this is context, not tax advice.

## Results

| Metric (XML measurement only) | Observed |
|---|---:|
| Bad documents in ready | 0/50 (0%) |
| Good documents unnecessarily queued | 0/100 (0%) |
| Untouched (ready / all) | 100/150 (66.67%) |
| Good documents with unknown category | 0/100 (0%) |
| Wrong total, invalid NIP, same-batch duplicate, previous-month duplicate | 5/5 each |
| Missing/out-of-period date, wrong buyer, wrong VAT, special procedure, foreign currency | 5/5 each |
| Corrections routed to review | 5/5 |
| XML/PDF duplicate identification | Not measured (5 designated PDF cases) |

Reproduce: `make eval` writes `results/xml-evaluation.json`. A separate prior
month supplies context for the duplicate test and is excluded from the 150
XML denominator. Easy PDF alternatives are not counted in this XML measurement.
ZIP-like batches are not supported; the demo explicitly processes local XML
and PDF files, and queues every PDF as unsupported.
Measured locally on an Apple Silicon Mac (2026-12-02). The synthetic categories
use recognizable keywords, not representative business descriptions.

## Limits

- Synthetic data only; never submit these documents to a real accounting or
  tax system. Artificial NIPs are checksum-generated or intentionally invalid; they are not registry verified.
- No OCR for scans or photos, no PDF field reader or confidence scoring yet.
- No KSeF API integration; files are local fixtures, not issued KSeF invoices.
- No VAT whitelist lookup or VAT deduction-limit verification.
- No tax advice, posting or AI yet. The rules cover only the supported synthetic
  invoice subset; line VAT must be present. Duplicate checks assume chronological
  processing of one monthly batch per client and a client-specific registry.
  Real-document use would require representative validation, access controls,
  privacy review and independent testing.

Code and synthetic fixtures: MIT. Built using coding agents; tested locally.
Independent review and live CI verification are pending.
