# Invoice Triage

A local invoice triage prototype for accounting teams: check monthly purchase
invoices, export clean records and explain why other documents need review.

```mermaid
flowchart LR
    A[Monthly documents] --> B[XML / PDF text readers]
    B --> C[Decimal checks + category rules]
    R[(Local SQLite registry)] <--> C
    C --> D[Ready CSV]
    C --> E[Exception CSV + reasons]
    T[Synthetic truth] -. evaluation only .-> F[Measured outcomes]
    D --> F
    E --> F
```

**0/50 bad XML and 0/30 bad easy PDFs marked ready · 100/150 XML untouched ·
45/78 easy and 0/30 difficult PDFs untouched.** Synthetic measurement only.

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
month. PDF text is extracted with field-level confidence; missing or uncertain values
are queued rather than guessed. An XML/PDF pair is recognized as a duplicate. These outputs do not
post transactions or establish tax compliance.

## How it works

- Decimal checks compare independent document and line totals, VAT rates and
  amounts, with a configurable PLN 0.01 absolute tolerance.
- The bounded XML reader rejects DTDs and entity declarations, disables external
  resource resolution and preserves missing values.
- PDF labels and value formats establish high, low or missing confidence.
  Ambiguities are not resolved by guessing. Declared line VAT and rate totals
  are cross-checked; required special-procedure annotations trigger review.
  Absence of annotations is accepted only with complete supported extraction.
- A SQLite registry detects repeated seller NIP + normalized invoice number
  across earlier months. Same-month reruns check the supplied batch afresh.
- `categories.json` defines a closed list and keyword rules. Unknown or
  conflicting categories produce `?` and go to review; a second example uses
  KPiR columns. `mapping.example.json` maps CSV headings to extracted fields.
- Seeded synthetic documents and truth are separate from the checking pipeline.
  Evaluation loads truth after routing; explicit cross-format pairs are
  then tested separately. The difficult PDF set is frozen by SHA-256.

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

C2 was developed after observing the aggregate C1 result, so its difficult
PDF result is weaker evidence than C1; it remains unchanged. Easy PDFs now
include declared line VAT, totals by rate, and applicable special procedure
annotations. Three good easy PDFs are queued because XML-only duplicate
context is processed before PDFs. No deliberately injected errors exist in the
difficult cohort (0/0 is not evidence of successful error detection).

Reproduce: `make eval` writes `results/evaluation.json` and
`results/evaluation.md`. XML-only documents and earlier-month XML provide
context for easy PDF alternatives; explicit XML/PDF pairs are measured
separately. Context documents do not enter the PDF denominator. The demo
deliberately supplies both representations together. The first C1 and C2
difficult aggregates are preserved separately in
`results/difficult-evaluation-c1.json` and `results/difficult-evaluation-c2.json`.
Subsequent invocations reuse them; an independent reviewer can delete the C2
aggregate in their own checkout to repeat that frozen-reader measurement.
To independently reproduce C1, use commit `e428edf`.
Do not tune on the held-out set.

Measured locally on an Apple Silicon Mac (2026-12-02).
The synthetic categories use recognizable keywords, not representative
business descriptions.

## Limits

- Synthetic data only; never submit these documents to a real accounting or
  tax system. Artificial NIPs are checksum-generated or intentionally invalid; they are not registry verified.
- No OCR for scans or photos. PDF labels, tables and layouts outside the
  supported patterns need manual review; no inferred line VAT. An absent
  procedure annotation is accepted only with complete supported text extraction;
  an invoice missing a legally required annotation can still be wrong.
- No KSeF API integration; files are local fixtures, not issued KSeF invoices.
- No VAT whitelist lookup or VAT deduction-limit verification.
- No tax advice, posting or AI yet. The rules cover only the supported synthetic
  invoice subset; line VAT must be present. Duplicate checks assume chronological
  processing of one monthly batch per client and a client-specific registry.
  Real-document use would require representative validation, access controls,
  privacy review and independent testing.

Code and synthetic fixtures: MIT. Built using coding agents; tested locally.
Independent review and live CI verification are pending.
