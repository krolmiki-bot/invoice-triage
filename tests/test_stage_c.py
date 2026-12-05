import ast
from decimal import Decimal
import json
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from invoice_triage.generator import generate
from invoice_triage.evaluation import evaluate_easy
from invoice_triage.paths import CONFIG, CONFIG_DIR
from invoice_triage.pdf_reader import read_pdf
from invoice_triage.pipeline import process_batch
from invoice_triage.registry import Registry
from invoice_triage.xml_reader import ReadError


def settings():
    cfg = json.loads(CONFIG.read_text())
    return cfg, json.loads((CONFIG_DIR / cfg["categories"]).read_text())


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
            assert inv.confidence["lines"] == "high"
            assert inv.confidence["rate_totals"] == "high"
            assert inv.confidence["procedures"] == "high"
            for line, expected in zip(inv.lines, row["lines"], strict=True):
                assert line.vat == Decimal(expected["vat"])
                assert line.net == Decimal(expected["net"])
                assert line.rate == expected["rate"]


def write_custom(path, gross_label, conflict=False, blank=False, annotation=None, rate_total="23.00"):
    # Use the bundled, licensed font with Polish glyph coverage.
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    pdfmetrics.registerFont(TTFont("TestLato", str(Path("data/fonts/Lato-Regular.ttf"))))
    # drawString font defaults for the first page are set via Canvas initializer.
    doc = canvas.Canvas(str(path), initialFontName="TestLato")
    if not blank:
        # Reordered labelled fields; two independently labelled columns.
        for y, left, right in [
            (770, "Nabywca: TEST Buyer", "Sprzedawca: TEST Supplier"),
            (750, "Nabywca NIP: 9990001002", "Sprzedawca NIP: 9990000126"),
            (730, "Data wystawienia: 2026-09-08", "Numer faktury: TEST/CUSTOM"),
            (710, f"{gross_label}: 123.00 PLN", "Waluta: PLN"),
            (690, "Rodzaj: VAT", annotation or ""),
        ]:
            doc.drawString(40, y, left)
            doc.drawString(310, y, right)
        for i, line in enumerate(["Item", "Qty Unit price Net VAT rate VAT amount",
                                  "Synthetic goods", "1 100.00 100.00 23 23.00",
                                  "Netto: 100.00 PLN", "VAT: 23.00 PLN", f"Stawka 23: Netto 100.00 VAT {rate_total}"]):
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

@pytest.mark.parametrize("annotation", ["mechanizm podzielonej płatności", "odwrotne obciążenie", "procedura marży"])
def test_special_annotation(tmp_path, annotation):
    path = tmp_path / "special.pdf"
    write_custom(path, "Suma", annotation=annotation)
    cfg, cats = settings()
    with Registry(tmp_path / "registry.sqlite") as registry:
        result = process_batch([path], "2026-09", registry, cfg, cats)[0]
    assert result.invoice.confidence["procedures"] == "high"
    assert "unsupported_procedure" in {reason.code for reason in result.reasons}


def test_rate_summary_discrepancy(tmp_path):
    path = tmp_path / "bad-rate-total.pdf"
    write_custom(path, "Suma", rate_total="24.00")
    cfg, cats = settings()
    with Registry(tmp_path / "registry.sqlite") as registry:
        result = process_batch([path], "2026-09", registry, cfg, cats)[0]
    assert "bad_vat" in {reason.code for reason in result.reasons}


def test_easy_routing_targets(tmp_path):
    cfg, cats = settings()
    generate(tmp_path, cfg)
    result = evaluate_easy(tmp_path, cfg, cats)
    assert result["bad_in_ready"]["count"] == 0
    assert result["good_in_exceptions"]["percent"] <= 20
    for code in ("bad_vat", "unsupported_procedure"):
        metric = result["errors"][code]
        assert metric["detected"] == metric["total"] > 0
