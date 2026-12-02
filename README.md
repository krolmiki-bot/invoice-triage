# Invoice Triage

A local invoice extraction prototype for accounting teams: generate synthetic
monthly purchase invoices and read the structured XML into a reviewable table.

```mermaid
flowchart LR
    A[Seeded synthetic invoices] --> B[FA3 XML]
    A --> C[Text-layer PDFs]
    A --> D[Truth JSONL]
    B --> E[Bounded XML reader]
    E --> F[Terminal review table]
    C -. held out for future PDF reading .-> G[Separate PDF evaluation]
```

**80/80 demo XML documents read · 230/230 generated XML records match truth ·
30 frozen held-out PDFs.** Reproduce below.

## Quickstart

```sh
make setup
make demo
make test
```

Python 3.11 required. Setup downloads pinned dependencies. Demo and tests
run locally afterward without a network connection, API key or paid service.
The demo generates the input files under `out/generated/`.

## What it does

The demo reads two monthly batches for one fictional buyer. It displays the
invoice number, supplier, tax ID, net amount, VAT, gross amount and invoice
type. It counts successful reads and reports extraction errors. It does not
yet determine whether documents are ready for bookkeeping.

## How it works

- The configured seed drives XML, PDF and truth generation; XML and JSONL
  are repeatable byte for byte.
- Decimal arithmetic keeps monetary values separate from binary floating point.
- XML is read by local element name within its expected parent. DTDs and
  entity declarations are rejected and external resource resolution is disabled.
- Gross is read from `P_15`, independently of the net and VAT summary buckets.
- Held-out PDF layouts and truth are frozen by SHA-256 before PDF reader development.

FA(3) is the official structured invoice template from February 2026.
The [official XSD](https://crd.gov.pl/wzor/2025/06/25/13775/schemat.xsd)
and its dependencies are not redistributed: their redistribution terms were
not confirmed. Run `make schema` once (network required), then `make test`
to validate every generated XML locally. Without the cached files, the schema
test explicitly skips; all other tests still run.

According to the [Ministry of Finance schedule](https://podatki.gov.pl/aktualnosci/ostatni-etap-wdrozenia-ksef-zmiany-od-1-stycznia-2027-r)
(checked 2026-12-02), mandatory KSeF issuance began on 1 February 2026
for taxpayers with 2024 VAT-inclusive sales above PLN 200 million,
followed by most remaining taxpayers on 1 April 2026. The transition
for the smallest businesses (monthly invoiced sales up to PLN 10,000 gross)
and certain cash-register invoices ends on 1 January 2027.
Statutory exceptions still apply; this is context, not tax advice.

## Results

| Metric | Observed | Reproduce |
|---|---:|---|
| Demo XML read | 80/80 | `make demo` |
| Measurement invoice records | 150 | `make generate` |
| XML records matching all tested truth fields | 230/230 | `.venv/bin/python -m pytest -q tests/test_stage_a.py::test_xml_matches_truth` |
| XML documents passing official XSD | 230/230 | `make schema && make test` (cached XSD) |
| Easy text-layer PDFs generated | 115 | `make generate` |
| Frozen held-out PDFs | 30 | `.venv/bin/python -m pytest -q tests/test_stage_a.py::test_frozen_set` |
| Demo wall time | 0.18 s | `time make demo` |

Measured locally on an Apple Silicon Mac (2026-12-02); timings vary by machine.
The XML total includes the demo and measurement batches. Each easy PDF is an
alternate representation of the same invoice, not an additional unique invoice.
The tests verify deliberate DTD rejection; checks, exception routing, duplicate
tracking and PDF extraction accuracy are future stages, not measured here.

## Limits

- Synthetic data only; never submit these documents to a real accounting or
  tax system. Artificial NIPs have valid checksums but are not registry verified.
- No OCR for scans or photos, no PDF field reader or confidence scoring yet.
- No KSeF API integration; files are local fixtures, not issued KSeF invoices.
- No VAT whitelist lookup or VAT deduction-limit verification.
- No accounting validation, tax advice, posting, duplicate registry or AI yet.
  Real-document use would require representative validation, access controls,
  privacy review and independent testing.

Code and synthetic fixtures: MIT. Built using coding agents; tested locally.
Independent review and live CI verification are pending.
