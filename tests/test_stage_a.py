import ast
from decimal import Decimal
import json
from pathlib import Path

from lxml import etree
import pytest
from pypdf import PdfReader

from invoice_triage.demo import display
from invoice_triage.generator import folder_digest, generate
from invoice_triage.schema import load_schema
from invoice_triage.xml_reader import ReadError, read_xml


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    root = tmp_path_factory.mktemp("generated")
    counts = generate(root, with_errors=False)
    return root, counts


def rows(folder):
    return [json.loads(line) for line in (folder / "truth.jsonl").read_text().splitlines()]


def check_nip(nip):
    return (len(nip) == 10 and nip.startswith("999") and nip.isdecimal() and
            sum(int(x) * w for x, w in zip(nip[:9], [6, 5, 7, 2, 3, 4, 5, 6, 7])) % 11 == int(nip[-1]))


def test_repeatable(generated, tmp_path):
    root, counts = generated
    assert generate(tmp_path, with_errors=False) == counts
    assert folder_digest(root, {".xml", ".jsonl"}) == folder_digest(tmp_path, {".xml", ".jsonl"})
    assert folder_digest(root) == folder_digest(tmp_path)


def test_counts(generated):
    root, counts = generated
    assert counts == [("demo/2026-10", 40, 20), ("demo/2026-11", 40, 20), ("measurement", 150, 75)]
    assert len(list(root.rglob("*.xml"))) == 230
    assert len(list(root.rglob("*.pdf"))) == 115


def test_xml_matches_truth(generated):
    root, _ = generated
    count = 0
    rates = set()
    buyer_ids = set()
    for manifest in root.rglob("truth.jsonl"):
        for truth in rows(manifest.parent):
            inv = read_xml(manifest.parent / truth["files"][0])
            for key in ("number", "issue_date", "seller", "seller_nip", "buyer", "buyer_nip", "currency", "kind"):
                assert getattr(inv, key) == truth[key], key
            for key in ("net", "vat", "gross"):
                assert getattr(inv, key) == Decimal(truth[key]), key
            assert check_nip(inv.seller_nip) and check_nip(inv.buyer_nip)
            buyer_ids.add(inv.buyer_nip)
            assert not inv.procedures
            assert len(inv.lines) == len(truth["lines"])
            for line, expected in zip(inv.lines, truth["lines"]):
                for key in ("number", "description", "rate"):
                    assert getattr(line, key) == expected[key]
                for key in ("quantity", "unit_price", "net", "vat"):
                    assert getattr(line, key) == Decimal(expected[key])
                rates.add(line.rate)
            assert inv.net + inv.vat == inv.gross
            count += 1
    assert count == 230
    assert rates == {"23", "8", "5", "0 KR"}
    assert len(buyer_ids) == 1


def test_official_schema(generated):
    schema = load_schema()
    if schema is None:
        pytest.skip("Official FA(3) XSD not cached; run make schema (network opt-in)")
    root, _ = generated
    for path in root.rglob("*.xml"):
        schema.assertValid(etree.parse(str(path)))


@pytest.mark.parametrize("declaration", [
    '<!DOCTYPE Faktura>',
    '<!DOCTYPE Faktura SYSTEM "urn:synthetic-fixture">',
    '<!DOCTYPE Faktura [<!ENTITY sample "synthetic">]>',
])
def test_reject_dtd(generated, tmp_path, declaration):
    sample = next(generated[0].rglob("*.xml")).read_text()
    # Harmless declarations exercise the fail-closed policy.
    sample = sample.replace("?>", "?>\n" + declaration, 1)
    target = tmp_path / "declared.xml"
    target.write_text(sample)
    with pytest.raises(ReadError, match="DOCTYPE|encj"):
        read_xml(target)


def test_reject_dtd_utf16(tmp_path):
    target = tmp_path / "declared.xml"
    target.write_bytes('<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE Faktura><Faktura/>'.encode("utf-16"))
    with pytest.raises(ReadError, match="DOCTYPE"):
        read_xml(target)


@pytest.mark.parametrize("namespace", ["", "urn:variant", "urn:another"])
def test_namespace_variants(generated, tmp_path, namespace):
    original = next(generated[0].rglob("*.xml"))
    tree = etree.parse(str(original))
    for el in tree.iter():
        el.tag = f"{{{namespace}}}{etree.QName(el).localname}" if namespace else etree.QName(el).localname
    # Serialize a new root without stale default namespace declarations.
    root = etree.Element(tree.getroot().tag, nsmap={"alt": namespace} if namespace else None)
    for el in tree.getroot():
        root.append(el)
    etree.cleanup_namespaces(root)
    target = tmp_path / "variant.xml"
    target.write_bytes(etree.tostring(root))
    assert read_xml(target) == read_xml(original)


def test_special_and_types(generated, tmp_path):
    original = next(generated[0].rglob("*.xml"))
    tree = etree.parse(str(original))
    fa = tree.xpath("//*[local-name()='Fa']")[0]
    kind = fa.xpath("./*[local-name()='RodzajFaktury']")[0]
    etree.SubElement(fa, "P_13_7").text = "100.00"
    fa.xpath(".//*[local-name()='P_18A']")[0].text = "1"
    target = tmp_path / "special.xml"
    kind.text = "KOR"
    tree.write(str(target))
    inv = read_xml(target)
    assert inv.is_correction and not inv.is_advance
    assert inv.unsupported_procedures and {"P_13_7", "P_18A"} <= set(inv.procedures)
    assert inv.gross == read_xml(original).gross
    kind.text = "ZAL"
    tree.write(str(target))
    assert read_xml(target).is_advance


def test_missing_values_and_duplicate(tmp_path):
    target = tmp_path / "partial.xml"
    target.write_text("<Faktura><Fa><P_15>5.00</P_15></Fa></Faktura>")
    inv = read_xml(target)
    assert inv.gross == Decimal("5.00") and inv.net is None and inv.issue_date is None
    target.write_text("<Faktura><Fa><P_13_1>10</P_13_1><P_15>12.30</P_15></Fa></Faktura>")
    assert read_xml(target).vat is None
    target.write_text("<Faktura><Fa><P_15>5</P_15><P_15>6</P_15></Fa></Faktura>")
    with pytest.raises(ReadError, match="Powtórzone"):
        read_xml(target)


def test_demo_small(generated, tmp_path, capsys):
    paths = sorted(generated[0].rglob("*.xml"))[:2]
    bad = tmp_path / "bad.xml"
    bad.write_text("<invalid/>")
    assert display([*paths, bad]) == (3, 2)
    output = capsys.readouterr().out
    assert "READ ERROR" in output and "Input documents: 3" in output and "Read documents: 2" in output


def test_frozen_set():
    folder = Path("data/hard")
    expected = Path("data/hard.sha256").read_text().strip()
    assert folder_digest(folder) == expected
    assert len(list(folder.glob("*.pdf"))) == len(rows(folder)) == 30


def test_reader_isolation():
    # Inspect reader-side literals and imports for direct coupling to held-out assets.
    for source in Path("invoice_triage").rglob("*.py"):
        if source.name == "generator.py":
            continue
        tree = ast.parse(source.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert not any(token in node.value.lower() for token in
                               ("data/hard", "hard.sha256", "hard-"))
                assert node.value.lower() not in {"columns", "ledger", "boxed"}
            if isinstance(node, ast.ImportFrom) and node.module and node.module.endswith("generator"):
                assert source.name in {"demo.py", "evaluation.py"}
                assert set(x.name for x in node.names) <= {"generate", "ERRORS"}


def test_pdf_text_layer(generated):
    # Integrity check only: no PDF field extraction rules or measurement.
    for folder in [m.parent for m in generated[0].rglob("truth.jsonl")] + [Path("data/hard")]:
        for row in rows(folder):
            for filename in row["files"]:
                if filename.endswith(".pdf"):
                    reader = PdfReader(folder / filename)
                    assert len(reader.pages) == 1
                    text = reader.pages[0].extract_text()
                    assert "SYNTHETIC" in text
                    for key in ("number", "seller_nip", "buyer_nip", "issue_date", "net", "vat", "gross"):
                        assert row[key] in text, (filename, key)


def test_external_entity_to_local_file_is_rejected_without_leak(tmp_path):
    from invoice_triage.xml_reader import ReadError, read_xml

    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET-MARKER-42", encoding="utf-8")
    sample = tmp_path / "evil.xml"
    sample.write_text(
        '<?xml version="1.0"?>\n'
        f'<!DOCTYPE Faktura [<!ENTITY e SYSTEM "{secret.as_uri()}">]>\n'
        "<Faktura><Fa><P_2>&e;</P_2></Fa></Faktura>\n",
        encoding="utf-8",
    )
    try:
        result = read_xml(sample)
    except ReadError as error:
        assert "SECRET-MARKER-42" not in str(error)
        assert "DOCTYPE" in str(error) or "encj" in str(error)
    else:
        raise AssertionError(f"external entity accepted: {result!r}")
