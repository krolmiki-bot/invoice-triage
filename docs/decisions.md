# Design decisions

| Decision | Rationale and trade-off |
|---|---|
| Decimal arithmetic and fixed seed | Avoid floating point errors and reproduce XML/truth bytes. VAT is rounded per line; this is a synthetic convention, not a tax rule. |
| Use declared summary amounts | Compare independent `P_15` with net and VAT later; no repair or inferred gross during extraction. Missing tax in a positive-rate bucket stays unknown. |
| Local-name traversal within expected parents | Tolerate namespace variants without mixing seller, buyer and correction identities. This is not full schema validation. |
| Reject DTD and entity nodes, disable resolution and bound input | Fail closed without loading external resources. This is a narrow XML defense, not a complete security audit. |
| Domestic zero rate | FA(3) uses `0 KR` and `P_13_6_1` for domestic zero-rate sales; these are normal supported fixtures. Other nonzero special buckets and affirmative procedure annotations are preserved as flags, not interpreted for tax treatment. |
| Cache the official XSD locally | No clear redistribution terms found for the CRD schema files; fetch only on request, do not bundle them or claim they are MIT. The four-file dependency closure is resolved locally without a network request during tests. |
| Freeze held-out PDF fixtures | The PDF layouts differ from easy fixtures; hash includes names and contents, including truth. The isolation test guards direct reader references, not semantic leakage. |
| Synthetic IDs | Construct values under the artificial 999 prefix with valid checksums, never copy from a registry. No registry lookup; checksum alone cannot prove an identifier unassigned. |
| Ignore generated data and local registry | Keep public history small and prevent runtime state from becoming a committed artifact. |

## Dependencies

- [lxml](https://github.com/lxml/lxml/blob/master/LICENSE.txt): BSD-3-Clause; XML extraction and XSD validation.
- [ReportLab](https://docs.reportlab.com/developerfaqs/): BSD; local PDF generation.
- [pypdf](https://github.com/py-pdf/pypdf/blob/main/LICENSE): BSD-3-Clause; local PDF text-layer extraction and integrity tests.
- pytest: MIT; regression testing (installed package metadata).
- Ruff: MIT; linting (installed package metadata).

Versions and transitive dependencies are pinned in `requirements.txt`.
License claims checked against upstream documentation and installed package metadata.

Generated PDFs omit optional date metadata to avoid timestamp noise; the
page content, extracted text and truth were checked unchanged during the
initial freeze. The final frozen checksum is the one committed in this repo.

## Triage decisions

| Decision | Rationale and trade-off |
|---|---|
| Configurable absolute tolerance (PLN 0.01) | Allow one cent of difference; a greater difference queues the document. No adjustment of extracted amounts. |
| Seller NIP + normalized invoice number | Strip spaces/hyphens from NIP, collapse whitespace and casefold the number. This is deliberately conservative; distinct numbering conventions can collide. |
| Chronological, one batch per month per client | Store observed valid identities, even when another check fails. Earlier months count as history; same-month identities are recomputed in memory on each full rerun. Do not share the registry across clients or process partial batches independently. |
| Unknown category = ? | Only configured categories are allowed; ambiguous or unmatched descriptions go to review. |
| Separate per-file truth from routing | The evaluator can count specific error detection without allowing rule code to read injected labels or generated filenames. |
| PDF confidence per field | Explicit unambiguous label and valid format = high; conflicting or invalid = low; absent = missing. Low/missing required fields queue the invoice rather than guessing. |
| Independent line amounts | PDF line VAT cannot be reconstructed from rate and called evidence. Missing line VAT and undeclared procedure status both require review. Missing amounts do not count as detected monetary discrepancies. |
| Held-out measurement | Commit reader and routing before first measurement. Preserve the first difficult PDF aggregate; never tune on its layouts or scores. |
| Map output columns and neutralize formula prefixes | A client can rename/select output fields; CSV strings starting with formula characters receive an apostrophe for safer spreadsheet viewing. |
