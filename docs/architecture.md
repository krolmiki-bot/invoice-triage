# Architecture

Seeded synthetic invoice record → XML FA(3) + optional PDF → batch truth JSONL.
XML input → bounded local parser → immutable extraction record → terminal table.

| Module | Responsibility |
|---|---|
| `generator.py` | Seeded data, identifier checksums, decimal arithmetic, XML and PDF fixture rendering. |
| `models.py` | Extraction record and line items; procedure and invoice type hints. |
| `xml_reader.py` | Local-name extraction within expected parent nodes, duplicate-field rejection, no entity resolution, missing values. |
| `demo.py` | Counts every input and reports extraction errors without making accounting decisions. |
| `schema.py` | Opt-in download and local resolution of the official schema dependencies. |
| `tests/test_stage_a.py` | Reproduction, truth matching, schema, extraction guards, held-out integrity and text-layer tests. |

The generator writes one truth row per logical invoice. Paths in `files` are
relative to the truth file directory; XML and PDF in the same row depict the
same logical invoice. `error_kind` is null for the baseline; named mutations
will be added at the next stage. Data is regenerated under ignored `out/`.
Frozen PDF assets are independent of the ordinary generator run.

For validation, consume the extracted fields rather than generator truth.
`P_15` is kept independently of the total of the declared net and VAT buckets.
Individual line amounts, rate fields and procedure indicators are available
for future checks. Missing values are not invented; malformed or ambiguous
XML raises `ReadError`. A future queue must distinguish extraction from
validation, track every physical input and preserve the batch month.
