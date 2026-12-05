---
name: configure-office
description: Adapt the closed category list and CSV headings to an accounting office using the KPiR example and verify the offline demo.
---

# Configure an office

1. Read `config/config.json`, `config/categories.json`, `config/categories.kpir.example.json` and `config/mapping.example.json`. Agree the allowed categories, keywords and CSV headings; use only synthetic data.
2. In a disposable checkout set the categories path in config/config.json to categories.kpir.example.json (or create a separate client file in config/ based on it); the `categories` and `mapping` paths are relative to config/. Keywords must map only to listed categories. Leave unmatched descriptions unresolved.
3. Copy config/mapping.example.json to a separate office mapping in config/ and select it in config/config.json. Map CSV headings to existing invoice attributes or file/category, not new inferred fields. For example, change kategoria to kolumna KPiR.
4. Run `make demo`. Inspect the header and category values in out/gotowe.csv, and verify the exceptions in out/wyjatki.csv. Check total inputs = ready + exceptions and every ready category belongs to the selected list.
5. Run `make test` using the original benchmark configuration after restoring config/config.json; never replace the benchmark or frozen difficult PDFs with office-specific results. Report the changed configuration and observed output. Do not send files to any accounting service.
