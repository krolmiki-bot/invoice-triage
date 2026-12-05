# Architecture

Seeded synthetic data → XML FA(3) + optional PDF → separate truth JSONL.
Explicit monthly input → bounded XML or PDF text reader → immutable extraction record →
checks, closed-list categorization and duplicate registry → ready or exception CSV.
Unsupported formats produce an explicit exception. Evaluation reads truth only
after routing documents.

| Module | Responsibility |
|---|---|
| `generator.py` | Seeded fixtures, named errors, XML/PDF rendering, truth metadata. |
| `models.py` | Immutable extraction record and line items. |
| `xml_reader.py` | Safe bounded extraction, missing values and procedure flags. |
| `pdf_reader.py` | Label and format-based PDF extraction with field confidence; no inference of missing line VAT. |
| `rules.py` | Independent monetary, identifier, date, type, VAT and buyer checks. |
| `categories.py` | Closed-list keyword proposals; uncertainty stays unknown. |
| `registry.py` | SQLite identities by month, persisted after a batch. |
| `pipeline.py` | One outcome per input; reasons, duplicate checks and mapped CSV. |
| `demo.py` | Two-month run, summary and CSV paths. |
| `evaluation.py` | Separate XML, easy PDF and frozen held-out PDF metrics; JSON and Markdown results. |
| `paths.py` | Location of the files in `config/`. |
| `schema.py` | Opt-in official schema download and local dependency resolution. |

The truth row identifies one generated XML record and optionally its PDF
alternative. `errors` and `expected` describe the injected scenario;
`file_errors` and `file_expected` give the per-physical-file labels. In an
explicit cross-format pair, the XML is the first representation and the PDF
is the duplicate; other easy PDF alternatives can be measured separately.
Prior-month and batch duplicates copy the invoice identity; the synthetic
prior-month duplicate uses a current-period date to isolate the identity check.
The frozen PDF fixtures and truth are unchanged from stage A.

Default generation includes errors. Baseline tests call generation with
`with_errors=False` to exercise valid XML and official schema conformance.
The generators' outputs go under ignored `out/`. This includes SQLite files;
the measured JSON contains aggregate counts only.

## Explicit model variant

The offline demo and baseline evaluation never inspect API credentials.
The separate model evaluation passes an injected client to the same batch
pipeline. XML extraction is unchanged; an independent PDF text-to-JSON
reader is selected for PDF inputs. Unknown line categories may be proposed
by the client using only the item description and the configured category list.
The same local checks decide routing. Unavailable or incomplete API responses
fail closed; model output is not a posting instruction. Model measurements
and reported token usage are written separately under out/.
