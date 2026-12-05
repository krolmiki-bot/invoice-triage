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
| Independent line amounts and rate summaries | PDF line VAT cannot be reconstructed from rate and called evidence. The easy synthetic layout includes declared line VAT and separate declared net/VAT totals per rate; both are compared against line and document amounts. Missing or ambiguous evidence requires review, not an invented value. |
| Procedure annotations | Article 106e(1), points 9–14 and 16–19, and Article 106e(2)–(3) of the [Polish VAT Act, official consolidated text](https://isap.sejm.gov.pl/isap.nsf/download.xsp/WDU20250000775/T/D20250775L.pdf) specify invoice details, rate totals and applicable special annotations. A recognized annotation is flagged; absence is treated as high confidence only when the supported fields and rate table are fully read and text has no replacement glyphs. This is an assumption of document completeness, not proof of legal compliance or absence of a procedure that should have been declared. Explicit unknown procedure labels go to review. |
| Polish PDF glyph coverage | Bundle [Lato Regular](https://github.com/google/fonts/tree/main/ofl/lato) under SIL OFL 1.1 with the original license in data/fonts/OFL.txt; it preserves Polish annotations in offline generated PDFs. SHA-256 d636e4683231f931eda222d588e944d082bfd3bdba02f928bee461c0f185b251. |
| Held-out measurement | Commit reader and routing before first measurement. Preserve the first difficult PDF aggregate. C2 fixes the easy layout and reader after observing C1 aggregate; its held-out result is weaker evidence than C1. Do not tune on difficult layouts or per-file outcomes. |
| Map output columns and neutralize formula prefixes | A client can rename/select output fields; CSV strings starting with formula characters receive an apostrophe for safer spreadsheet viewing. |

## Model proposals

The optional synchronous Messages API uses a JSON schema and an injected
transport. Closed-list category membership and a configurable self-reported
confidence threshold are enforced locally; mixed categories remain unresolved.
PDF fields missing literal support are dropped, not reconstructed. Literal
presence alone does not prove semantic attribution, and the model can miss a
procedure annotation. Measure on synthetic fixtures before considering use.

The dated pricing and call ceiling live in config/model.example.json. The offline
estimator uses actual PDF prompt lengths plus a scenario of unresolved lines
and maximum output sizes, not a tokenizer or a hard cost guarantee. Token
usage returned by the provider is accounted for; failed or interrupted calls
may have unreported charges. No automatic retries. Structured output contract:
https://platform.claude.com/docs/en/build-with-claude/structured-outputs
