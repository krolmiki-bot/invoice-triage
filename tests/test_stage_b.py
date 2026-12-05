import csv
from dataclasses import replace
from decimal import Decimal
import json

import pytest

from invoice_triage.categories import allowed_category, categorize
from invoice_triage.evaluation import evaluate
from invoice_triage.generator import generate, ERRORS, folder_digest
from invoice_triage.paths import CONFIG, CONFIG_DIR
from invoice_triage.pipeline import process_batch, write_outputs
from invoice_triage.registry import Registry
from invoice_triage.rules import validate
from invoice_triage.xml_reader import read_xml


@pytest.fixture(scope="module")
def fixtures(tmp_path_factory):
    root = tmp_path_factory.mktemp("stage-b")
    config = json.loads(CONFIG.read_text())
    categories = json.loads((CONFIG_DIR / config["categories"]).read_text())
    generate(root, config)
    return root, config, categories


def manifest(folder):
    return [json.loads(line) for line in (folder / "truth.jsonl").read_text().splitlines()]


@pytest.fixture
def good(fixtures):
    root, config, _ = fixtures
    row = next(r for r in manifest(root / "measurement") if not r["errors"])
    return read_xml(root / "measurement" / row["files"][0]), config


def codes(inv, config):
    return {r.code for r in validate(inv, config["measurement_month"], config["buyer_nip"], Decimal(config["tolerance"]))}


@pytest.mark.parametrize(("field", "value", "code"), [
    ("gross", Decimal("0"), "bad_sum"),
    ("seller_nip", "9990000000", "bad_nip"),
    ("issue_date", None, "bad_date"),
    ("issue_date", "2026-10-01", "bad_date"),
    ("issue_date", "2026-09-31", "bad_date"),
    ("buyer_nip", "9990000000", "wrong_buyer"),
    ("procedures", ("P_18A",), "unsupported_procedure"),
    ("currency", "EUR", "foreign_currency"),
    ("kind", "KOR", "correction"),
    ("kind", "KOR_ZAL", "correction"),
    ("kind", "ZAL", "unsupported_kind"),
    ("number", None, "missing_number"),
    ("net", None, "bad_sum"),
    ("lines", (), "bad_sum"),
])
def test_rule_clean_and_mutated(good, field, value, code):
    invoice, config = good
    assert codes(invoice, config) == set()
    assert code in codes(replace(invoice, **{field: value}), config)


def test_line_and_money_tolerance(good):
    invoice, config = good
    assert not codes(replace(invoice, gross=invoice.gross + Decimal(".01")), config)
    assert "bad_sum" in codes(replace(invoice, gross=invoice.gross + Decimal(".02")), config)
    line = invoice.lines[0]
    assert "bad_sum" in codes(replace(invoice, lines=(replace(line, net=line.net + 1), *invoice.lines[1:])), config)
    assert "bad_vat" in codes(replace(invoice, lines=(replace(line, vat=line.vat + 1), *invoice.lines[1:])), config)
    assert "bad_vat" in codes(replace(invoice, lines=(replace(line, rate="unknown"), *invoice.lines[1:])), config)


def test_closed_categories(good, fixtures):
    invoice, _ = good
    _, _, categories = fixtures
    assert categorize(invoice, categories) in categories["categories"]
    assert allowed_category("not on list", categories) == "?"
    assert categorize(replace(invoice, lines=(replace(invoice.lines[0], description="unknown"),)), categories) == "?"
    bad_config = {"categories": ["allowed"], "keywords": {"not allowed": ["goods"]}}
    assert categorize(replace(invoice, lines=(replace(invoice.lines[0], description="goods"),)), bad_config) == "?"


def test_measurement_and_reproduction(fixtures, tmp_path):
    root, config, categories = fixtures
    assert len(manifest(root / "measurement")) >= 150
    assert generate(tmp_path, config) == generate(root, config)
    assert folder_digest(root, {".xml", ".pdf", ".jsonl"}) == folder_digest(tmp_path, {".xml", ".pdf", ".jsonl"})
    result = evaluate(root, config, categories)
    assert result == evaluate(root, config, categories)
    assert result["bad_in_ready"]["denominator"] >= 40
    assert result["bad_in_ready"]["count"] == 0
    for error in ERRORS:
        counts = result["errors"][error]
        if error != "duplicate_xml_pdf":
            assert counts["total"] >= 3
            assert counts["detected"] == counts["total"]


def test_registry_and_counts(fixtures, tmp_path):
    root, cfg, cats = fixtures
    months = cfg["demo_months"]
    paths = [sorted((root / "demo" / month).glob("*.xml")) for month in months]
    registry_file = tmp_path / "registry.sqlite"
    with Registry(registry_file) as registry:
        first = process_batch(paths[0], months[0], registry, cfg, cats)
        assert any("duplicate_batch" in {r.code for r in item.reasons} for item in first)
        assert not any("duplicate_previous" in {r.code for r in item.reasons} for item in first)
    with Registry(registry_file) as registry:
        second = process_batch(paths[1], months[1], registry, cfg, cats)
        assert any("duplicate_previous" in {r.code for r in item.reasons} for item in second)
        assert first == process_batch(paths[0], months[0], registry, cfg, cats)
        assert second == process_batch(paths[1], months[1], registry, cfg, cats)
        bad = tmp_path / "invalid.xml"
        bad.write_text("<not-an-invoice/>")
        pdf = next((root / "demo" / months[1]).glob("*.pdf"))
        extras = process_batch([bad, pdf], months[1], registry, cfg, cats)
        assert not extras[0].ready and extras[0].reasons
        assert len(extras) == 2 and extras[1].invoice is not None
    all_outcomes = first + second + extras
    mapping = json.loads((CONFIG_DIR / cfg["mapping"]).read_text())
    write_outputs(all_outcomes, mapping, tmp_path)
    with (tmp_path / "gotowe.csv").open() as file:
        ready = list(csv.DictReader(file))
    with (tmp_path / "wyjatki.csv").open() as file:
        exceptions = list(csv.DictReader(file))
    assert len(paths[0]) + len(paths[1]) + 2 == len(ready) + len(exceptions)
    assert all(row["powody"].endswith(".") for row in exceptions)
    assert all(row["kategoria"] in cats["categories"] for row in ready)


def test_duplicate_xml_pdf(fixtures, tmp_path):
    root, cfg, cats = fixtures
    month = cfg["measurement_month"]
    folder = root / "measurement"
    row = next(row for row in manifest(folder) if "duplicate_xml_pdf" in row["errors"])
    with Registry(tmp_path / "registry.sqlite") as registry:
        result = process_batch([folder / name for name in row["files"]], month, registry, cfg, cats)
    assert result[0].ready
    assert "duplicate_xml_pdf" in {r.code for r in result[1].reasons}


def test_unknown_category_is_queued(fixtures, tmp_path):
    root, cfg, _ = fixtures
    folder = root / "measurement"
    row = next(row for row in manifest(folder) if not row["errors"])
    with Registry(tmp_path / "registry.sqlite") as registry:
        result = process_batch([folder / row["files"][0]], cfg["measurement_month"], registry,
                               cfg, {"categories": ["other"], "keywords": {}})
    assert result[0].category == "?"
    assert not result[0].ready
    assert {reason.code for reason in result[0].reasons} == {"unknown_category"}


def test_rules_do_not_need_generator_truth(fixtures, tmp_path):
    root, cfg, cats = fixtures
    folder = root / "measurement"
    row = next(row for row in manifest(folder) if not row["errors"])
    renamed = tmp_path / "ordinary.xml"
    renamed.write_bytes((folder / row["files"][0]).read_bytes())
    with Registry(tmp_path / "registry.sqlite") as registry:
        result = process_batch([renamed], cfg["measurement_month"], registry, cfg, cats)
    assert result[0].ready
