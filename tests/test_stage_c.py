import ast
from decimal import Decimal
import json
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from invoice_triage.generator import generate
from invoice_triage.pdf_reader import read_pdf
from invoice_triage.pipeline import process_batch
from invoice_triage.registry import Registry
from invoice_triage.xml_reader import ReadError


def settings():
    cfg = json.loads(Path("config.json").read_text())
    return cfg, json.loads(Path(cfg["categories"]).read_text())


def test_easy_fields(tmp_path):
    cfg, _ = settings()
    generate(tmp_path, cfg, with_errors=False)
    folder = tmp_path / "measurement"
    for row in map(json.loads, (folder / "truth.jsonl").read_text().splitlines()):
        for file in row["files"]:
            if not file.endswith(".pdf"):
                continue
            inv = read_pdf(folder / file)
            for field in ("number", "issue_date", "seller_nip", "buyer_nip", "currency"):
                assert getattr(inv, field) == row[field]
                assert inv.confidence[field] == "high"
            for field in ("net", "vat", "gross"):
                assert getattr(inv, field) == Decimal(row[field])
                assert inv.confidence[field] == "high"
            assert inv.confidence["lines"] == "low"
            assert all(line.vat is None for line in inv.lines)


def write_custom(path, gross_label, conflict=False, blank=False):
    # Built-in Helvetica cannot represent Polish ł; use an embedded local font
    # from ReportLab's own distribution, portable across clean environments.
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import reportlab
    pdfmetrics.registerFont(TTFont("TestVera", str(Path(reportlab.__file__).parent / "fonts/Vera.ttf")))
    # drawString font defaults for the first page are set via Canvas initializer.
    doc = canvas.Canvas(str(path), initialFontName="TestVera")
    if not blank:
        # Reordered labelled fields; two independently labelled columns.
        for y, left, right in [
            (770, "Nabywca: TEST Buyer", "Sprzedawca: TEST Supplier"),
            (750, "Nabywca NIP: 9990001002", "Sprzedawca NIP: 9990000126"),
            (730, "Data wystawienia: 2026-09-08", "Numer faktury: TEST/CUSTOM"),
            (710, f"{gross_label}: 123.00 PLN", "Waluta: PLN"),
            (690, "Rodzaj: VAT", "Procedura VAT: none"),
        ]:
            doc.drawString(40, y, left)
            doc.drawString(310, y, right)
        for i, line in enumerate(["Item", "Qty Unit price Net VAT rate VAT amount",
                                  "Synthetic goods", "1 100.00 100.00 23 23.00",
                                  "Netto: 100.00 PLN", "VAT: 23.00 PLN"]):
            doc.drawString(40, 650-i*20, line)
        if conflict:
            doc.drawString(40, 500, "Brutto: 124.00 PLN")
    doc.showPage()
    doc.save()


@pytest.mark.parametrize("label", ["Razem do zapłaty", "Kwota brutto", "Do zapłaty", "Suma"])
def test_custom_layout(tmp_path, label):
    path = tmp_path / "custom.pdf"
    write_custom(path, label)
    inv = read_pdf(path)
    assert inv.gross == Decimal("123.00")
    assert inv.confidence["gross"] == "high"
    cfg, cats = settings()
    with Registry(tmp_path / "registry.sqlite") as registry:
        result = process_batch([path], "2026-09", registry, cfg, cats)
    assert result[0].ready, result[0].reasons


def test_uncertain_and_blank(tmp_path):
    cfg, cats = settings()
    conflict = tmp_path / "conflict.pdf"
    blank = tmp_path / "blank.pdf"
    write_custom(conflict, "Suma", conflict=True)
    write_custom(blank, "Suma", blank=True)
    assert read_pdf(conflict).confidence["gross"] == "low"
    assert read_pdf(conflict).gross is None
    with pytest.raises(ReadError, match="warstwy tekstowej"):
        read_pdf(blank)
    with Registry(tmp_path / "registry.sqlite") as registry:
        results = process_batch([conflict, blank], "2026-09", registry, cfg, cats)
    assert len(results) == 2 and all(not item.ready for item in results)
    assert any("kwoty brutto z PDF" in reason.message for item in results for reason in item.reasons)


def test_no_generator_import():
    tree = ast.parse(Path("invoice_triage/pdf_reader.py").read_text())
    assert not any("generator" in ast.unparse(node) for node in ast.walk(tree)
                   if isinstance(node, (ast.Import, ast.ImportFrom)))
