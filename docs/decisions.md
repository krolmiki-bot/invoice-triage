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
- [pypdf](https://github.com/py-pdf/pypdf/blob/main/LICENSE): BSD-3-Clause; test text-layer integrity, selected for later PDF reading.
- pytest: MIT; regression testing (installed package metadata).
- Ruff: MIT; linting (installed package metadata).

Versions and transitive dependencies are pinned in `requirements.txt`.
License claims checked against upstream documentation and installed package metadata.

Generated PDFs omit optional date metadata to avoid timestamp noise; the
page content, extracted text and truth were checked unchanged during the
initial freeze. The final frozen checksum is the one committed in this repo.
