"""XML-only preliminary evaluation. Truth is loaded only after triage."""
import json
from pathlib import Path

from .generator import generate, ERRORS
from .pipeline import process_batch
from .registry import Registry


def evaluate(root, cfg, categories):
    registry_path = root / "evaluation.sqlite"
    registry_path.unlink(missing_ok=True)
    with Registry(registry_path) as registry:
        process_batch(list((root / "measurement-prior").glob("*.xml")),
                      cfg["measurement_prior_month"], registry, cfg, categories)
        outcomes = process_batch(list((root / "measurement").glob("*.xml")),
                                 cfg["measurement_month"], registry, cfg, categories)
    truth = {}
    pending = 0
    for line in (root / "measurement/truth.jsonl").read_text().splitlines():
        row = json.loads(line)
        for file, errors in row["file_errors"].items():
            if file.endswith(".xml"):
                truth[file] = (row["file_expected"][file], errors)
            elif "duplicate_xml_pdf" in errors:
                pending += 1
    assert set(truth) == {Path(x.file).name for x in outcomes}
    bad = good = false_ready = false_exception = ready = unknown_good = 0
    types = {code: {"detected": 0, "total": 0} for code in ERRORS}
    for item in outcomes:
        expected, errors = truth[Path(item.file).name]
        ready += item.ready
        codes = {reason.code for reason in item.reasons}
        if expected == "exception":
            bad += 1
            false_ready += item.ready
        else:
            good += 1
            false_exception += not item.ready
            unknown_good += "unknown_category" in codes
        for error in errors:
            types[error]["total"] += 1
            types[error]["detected"] += error in codes
    types["duplicate_xml_pdf"] = {"detected": None, "total": pending, "status": "PDF reading deferred to stage C"}

    def metric(n, denominator):
        return {"count": n, "denominator": denominator, "percent": round(100*n/denominator, 2) if denominator else None}

    return {"scope": "XML only; prior-month context excluded from denominator",
            "bad_in_ready": metric(false_ready, bad),
            "good_in_exceptions": metric(false_exception, good),
            "untouched": metric(ready, len(outcomes)),
            "good_unknown_category": metric(unknown_good, good),
            "errors": types}


def main():
    cfg = json.loads(Path("config.json").read_text())
    categories = json.loads(Path(cfg["categories"]).read_text())
    root = Path("out/generated")
    generate(root, cfg)
    results = evaluate(root, cfg, categories)
    output = Path("results")
    output.mkdir(exist_ok=True)
    (output / "xml-evaluation.json").write_text(json.dumps(results, indent=2) + "\n")
    print("Metric | Count | Percent")
    for key in ("bad_in_ready", "good_in_exceptions", "untouched", "good_unknown_category"):
        m = results[key]
        print(f"{key} | {m['count']}/{m['denominator']} | {m['percent']}%")
    print("Error | Detected / Total")
    for key, m in results["errors"].items():
        print(f"{key} | {m['detected'] if m['detected'] is not None else 'pending'}/{m['total']}")
    print("results/xml-evaluation.json")


if __name__ == "__main__":
    main()
