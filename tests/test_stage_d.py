import json
from dataclasses import asdict, replace
from pathlib import Path
import re

import pytest

from invoice_triage.categories import categorize
from invoice_triage.generator import generate
from invoice_triage.llm import Model
from invoice_triage.model_pdf import convert, read_model_pdf, pdf_text
from invoice_triage.paths import CONFIG, CONFIG_DIR, MODEL_CONFIG
from invoice_triage.pdf_reader import read_pdf
from invoice_triage.pipeline import process_batch
from invoice_triage.registry import Registry
from invoice_triage.xml_reader import read_xml

SETTINGS = json.loads(MODEL_CONFIG.read_text())


def response(value):
    return {"stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 5},
            "content": [{"type": "text", "text": json.dumps(value)}]}


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    root = tmp_path_factory.mktemp("model-fixtures")
    cfg = json.loads(CONFIG.read_text())
    generate(root, cfg)
    folder = root / "measurement"
    xml = folder / "invoice-001.xml"
    pdf = xml.with_suffix(".pdf")
    return xml, pdf, cfg, json.loads((CONFIG_DIR / cfg["categories"]).read_text())


@pytest.mark.parametrize("value,expected", [
    ({"category": "towary", "confidence": .9}, "towary"),
    ({"category": "outside", "confidence": 1}, "?"),
    ({"category": "towary", "confidence": .3}, "?"),
    ({"category": "towary", "confidence": True}, "?"),
])
def test_category_fallback(sample, value, expected):
    xml, _, _, cats = sample
    inv = read_xml(xml)
    inv = replace(inv, lines=(replace(inv.lines[0], description="unrecognized item"),))
    calls = []

    def fake(body):
        calls.append(body)
        return response(value)

    model = Model(SETTINGS, fake)
    assert categorize(inv, cats, model) == expected
    assert len(calls) == 1
    assert json.loads(calls[0]["messages"][0]["content"]) == {
        "description": "unrecognized item", "categories": cats["categories"]}
    assert model.summary()["reported_cost_usd"] > 0


def failing(_):
    raise OSError("synthetic failure")


def test_api_failure_queues_category(sample):
    xml, _, cfg, _ = sample
    with Registry(Path(":memory:")) as registry:
        result = process_batch([xml], cfg["measurement_month"], registry, cfg,
                               {"categories": ["other"], "keywords": {}},
                               model=Model(SETTINGS, failing))[0]
    assert result.category == "?"
    assert not result.ready
    assert "unknown_category" in {reason.code for reason in result.reasons}


def test_pdf_model_failure_queues(sample):
    _, pdf, cfg, cats = sample
    with Registry(Path(":memory:")) as registry:
        result = process_batch([pdf], cfg["measurement_month"], registry, cfg, cats,
                               model=Model(SETTINGS, failing))[0]
    assert not result.ready
    assert result.invoice is None
    assert result.reasons[0].code == "read_error"


def test_pdf_model_path_and_shared_checks(sample):
    xml, pdf, cfg, cats = sample
    inv = read_xml(xml)
    fields = {k: getattr(inv, k) for k in ("number", "issue_date", "seller", "seller_nip",
                                           "buyer", "buyer_nip", "currency", "kind")}
    fields.update({k: str(getattr(inv, k)) for k in ("net", "vat", "gross")})
    fields["lines"] = [{k: str(getattr(line, k)) for k in
                        ("number", "description", "quantity", "unit_price", "net", "vat", "rate")}
                       for line in inv.lines]
    fields["rate_totals"] = []
    fields["procedures"] = None
    calls = []

    def fake(body):
        calls.append(body)
        return response(fields)

    model = Model(SETTINGS, fake)
    parsed = read_model_pdf(pdf, model)
    assert parsed.number == inv.number
    assert parsed.gross == inv.gross
    assert calls[0]["output_config"]["format"]["type"] == "json_schema"
    assert json.loads(calls[0]["messages"][0]["content"]) == {"text": pdf_text(pdf)}
    fields["gross"] = "99999999999.99"
    assert convert(fields, pdf_text(pdf)).gross is None
    with Registry(Path(":memory:")) as registry:
        result = process_batch([pdf], cfg["measurement_month"], registry, cfg, cats, model=model)[0]
    assert not result.ready
    assert "uncertain_pdf" in {reason.code for reason in result.reasons}


def test_complete_model_output_can_pass_same_checks(sample):
    _, pdf, cfg, cats = sample
    inv = read_pdf(pdf)
    fields = asdict(inv)
    fields.pop("confidence")
    fields["rate_totals"] = [{"rate": rate, "net": str(net), "vat": str(fields["vat_by_field"][rate])}
                             for rate, net in fields.pop("net_by_field").items()]
    fields.pop("vat_by_field")
    fields["lines"] = [{k: str(v) if v is not None else None for k, v in line.items() if k != "procedure"}
                       for line in fields["lines"]]
    fields["procedures"] = list(fields["procedures"])
    for key in ("net", "vat", "gross"):
        fields[key] = str(fields[key])
    model = Model(SETTINGS, lambda body: response(fields))
    with Registry(Path(":memory:")) as registry:
        item = process_batch([pdf], cfg["measurement_month"], registry, cfg, cats, model=model)[0]
    assert item.ready
    assert item.invoice.gross == inv.gross
    # An amount present elsewhere in the text is not necessarily the gross;
    # the arithmetic checks must still catch this incorrect attribution.
    fields["gross"] = fields["net"]
    with Registry(Path(":memory:")) as registry:
        item = process_batch([pdf], cfg["measurement_month"], registry, cfg, cats, model=model)[0]
    assert not item.ready
    assert "bad_sum" in {r.code for r in item.reasons}


def test_truncated_or_malformed_model_response_queues(sample):
    _, pdf, cfg, cats = sample
    for value in ({"gross": "12"}, {"unexpected": None}):
        with Registry(Path(":memory:")) as registry:
            item = process_batch([pdf], cfg["measurement_month"], registry, cfg, cats,
                                 model=Model(SETTINGS, lambda body: response(value)))[0]
        assert not item.ready and item.invoice is None
    def truncated(body):
        result = response({})
        result["stop_reason"] = "max_tokens"
        return result
    with Registry(Path(":memory:")) as registry:
        item = process_batch([pdf], cfg["measurement_month"], registry, cfg, cats,
                             model=Model(SETTINGS, truncated))[0]
    assert not item.ready and item.invoice is None


def test_skills_reference_existing_files_and_make_targets():
    makefile = Path("Makefile").read_text()
    for skill in Path(".agents/skills").glob("*/SKILL.md"):
        content = skill.read_text()
        targets = re.findall(r"`make ([\w-]+)`", content)
        assert targets
        for target in targets:
            assert re.search(rf"^{target}:", makefile, re.M)
        files = re.findall(r"`((?:config|invoice_triage|tests|results)/[\w.-]+|[\w.-]+\.(?:json|md))`", content)
        assert files
        for name in files:
            assert Path(name).exists(), name
        assert (Path(".claude/skills") / skill.parent.name).resolve() == skill.parent.resolve()
    assert len(list(Path(".agents/skills").glob("*/SKILL.md"))) >= 2


def test_hard_only_run_and_estimate_are_isolated(monkeypatch, tmp_path):
    from invoice_triage import evaluation
    from invoice_triage.estimate import Estimator
    from invoice_triage.model_evaluation import run

    def unexpected(*args, **kwargs):
        pytest.fail("Hard-only run must not generate or evaluate other cohorts")

    monkeypatch.setattr(evaluation, "generate", unexpected)
    monkeypatch.setattr(evaluation, "evaluate", unexpected)
    monkeypatch.setattr(evaluation, "evaluate_easy", unexpected)
    calls = []

    def stub(body):
        calls.append(body)
        assert set(json.loads(body["messages"][0]["content"])) == {"text"}
        return response({})  # malformed on purpose; no fabricated extraction

    model = Model(SETTINGS, stub, max_usd=3)
    report = run(model, "hard", tmp_path)
    assert report["status"] == "completed"
    assert len(calls) == 30
    assert set(report["results"]) == {"Difficult PDF + model"}
    assert report["results"]["Difficult PDF + model"]["untouched"]["denominator"] == 30
    assert report["usage"]["calls"] == 30
    assert (tmp_path / "model-evaluation-hard.json").is_file()
    assert not (tmp_path / "model-evaluation.json").exists()

    root, cfg, cats = evaluation.prepare_model_inputs("hard")
    estimate = Estimator(SETTINGS, cats)
    evaluation.model_variants(root, cfg, cats, estimate, "hard")
    summary = estimate.summary()
    assert summary["pdf_calls"] == 30
    assert summary["total_calls"] == 150
    assert summary["cost_usd_estimated"] < 3


def test_budget_stops_whole_run_and_saves_usage(tmp_path):
    from invoice_triage.model_evaluation import run

    calls = []

    def stub(body):
        calls.append(body)
        return response({})  # $0.000105 per request at configured rates

    model = Model(SETTINGS, stub, max_usd=.00015)
    report = run(model, "hard", tmp_path)
    assert len(calls) == 2
    assert report["status"] == "budget_stopped"
    assert report["results"] is None
    assert report["usage"]["reported_cost_usd"] > .00015
    assert report["usage"]["calls"] == 2
    persisted = json.loads((tmp_path / "model-evaluation-hard.json").read_text())
    assert persisted == report
    assert "No complete measurement" in (tmp_path / "model-evaluation-hard.md").read_text()


def test_budget_reached_or_zero_prevents_next_call():
    from invoice_triage.llm import BudgetExceeded

    calls = []

    def stub(body):
        calls.append(body)
        return response({})

    zero = Model(SETTINGS, stub, max_usd=0)
    with pytest.raises(BudgetExceeded):
        zero.request("test", {}, {}, 1)
    assert len(calls) == 0

    exact = Model(SETTINGS, stub, max_usd=.000105)
    exact.request("test", {}, {}, 1)
    with pytest.raises(BudgetExceeded):
        exact.request("test", {}, {}, 1)
    assert len(calls) == 1


def test_budget_stop_propagates_through_category(sample):
    from invoice_triage.llm import BudgetExceeded

    xml, _, _, cats = sample
    inv = read_xml(xml)
    inv = replace(inv, lines=(replace(inv.lines[0], description="unknown"),))
    model = Model(SETTINGS, lambda body: response({"category": "towary", "confidence": .9}),
                  max_usd=.00001)
    with pytest.raises(BudgetExceeded):
        categorize(inv, cats, model)
