"""Measure routing and field accuracy without feeding truth into rules."""
from decimal import Decimal
import json
from pathlib import Path

from .generator import generate, ERRORS
from .paths import CONFIG, CONFIG_DIR
from .pipeline import process_batch
from .registry import Registry

FIELDS = ("number", "issue_date", "seller_nip", "buyer_nip", "net", "vat", "gross", "currency")


def metric(n, denominator):
    return {"count": n, "denominator": denominator,
            "percent": round(100*n/denominator, 2) if denominator else None}


def load_truth(folder):
    return [json.loads(line) for line in (folder / "truth.jsonl").read_text().splitlines()]


def score(outcomes, rows):
    truth = {file: row for row in rows for file in row["files"]}
    assert len(outcomes) == len({Path(item.file).name for item in outcomes})
    bad = good = false_ready = false_exception = ready = 0
    types = {error: {"detected": 0, "total": 0} for error in ERRORS}
    fields = {field: 0 for field in FIELDS}
    for item in outcomes:
        file = Path(item.file).name
        row = truth[file]
        errors = row.get("file_errors", {}).get(file, row.get("errors", []))
        expected = row.get("file_expected", {}).get(file, row.get("expected", "exception" if errors else "ready"))
        ready += item.ready
        if expected == "exception":
            bad += 1
            false_ready += item.ready
        else:
            good += 1
            false_exception += not item.ready
        codes = {reason.code for reason in item.reasons}
        for error in errors:
            counts = types.setdefault(error, {"detected": 0, "total": 0})
            counts["total"] += 1
            counts["detected"] += error in codes
        for field in FIELDS:
            if item.invoice is None:
                continue
            value = getattr(item.invoice, field)
            expected_value = row.get(field)
            if field in {"net", "vat", "gross"} and expected_value is not None:
                expected_value = Decimal(expected_value)
            # Missing truth is correct only when the reader did not invent a value.
            fields[field] += value == expected_value
    return {"bad_in_ready": metric(false_ready, bad),
            "good_in_exceptions": metric(false_exception, good),
            "untouched": metric(ready, len(outcomes)),
            "errors": types,
            "fields": {field: metric(count, len(outcomes)) for field, count in fields.items()}}


def evaluate(root, cfg, categories, *, model=None):
    """XML baseline, for backward-compatible stage B tests."""
    with Registry(Path(":memory:")) as registry:
        process_batch(list((root / "measurement-prior").glob("*.xml")),
                      cfg["measurement_prior_month"], registry, cfg, categories, model=model)
        outcomes = process_batch(list((root / "measurement").glob("*.xml")),
                                 cfg["measurement_month"], registry, cfg, categories, model=model)
    return score(outcomes, load_truth(root / "measurement"))


def evaluate_easy(root, cfg, categories, *, model=None):
    folder = root / "measurement"
    pdfs = sorted(folder.glob("*.pdf"))
    # Use each PDF in place of its XML, and retain XML-only documents as context.
    pdf_stems = {path.stem for path in pdfs}
    context = [path for path in folder.glob("*.xml") if path.stem not in pdf_stems]
    with Registry(Path(":memory:")) as registry:
        process_batch(list((root / "measurement-prior").glob("*.xml")),
                      cfg["measurement_prior_month"], registry, cfg, categories, model=model)
        batch = process_batch(context + pdfs, cfg["measurement_month"], registry, cfg, categories, model=model)
    outcomes = {Path(item.file).name: item for item in batch if item.file.endswith(".pdf")}
    rows = load_truth(folder)
    # The designated paired scenarios have two inputs, unlike ordinary alternatives.
    # Truth selects only the scenario assembly; the pipeline never receives labels.
    for row in rows:
        for file, errors in row["file_errors"].items():
            if file.endswith(".pdf") and "duplicate_xml_pdf" in errors:
                with Registry(Path(":memory:")) as registry:
                    pair = process_batch([folder / name for name in row["files"]],
                                         cfg["measurement_month"], registry, cfg, categories, model=model)
                outcomes[file] = next(item for item in pair if item.file.endswith(".pdf"))
    assert set(outcomes) == {path.name for path in pdfs}
    return score(list(outcomes.values()), rows)


def evaluate_difficult(folder, cfg, categories, *, model=None):
    with Registry(Path(":memory:")) as registry:
        outcomes = process_batch(list(folder.glob("*.pdf")), cfg["measurement_month"], registry, cfg, categories, model=model)
    return score(outcomes, load_truth(folder))


def render(results):
    groups = tuple(results)
    lines = ["| Metric | " + " | ".join(groups) + " |", "|---|" + "---:|" * len(groups)]
    def fmt(m):
        return f"{m['count']}/{m['denominator']} ({m['percent']}%)" if m["denominator"] else "0/0 (n/a)"
    for key, title in (("bad_in_ready", "Bad documents in ready"), ("good_in_exceptions", "Good documents unnecessarily queued"),
                       ("untouched", "Untouched")):
        lines.append("| " + title + " | " + " | ".join(fmt(results[g][key]) for g in groups) + " |")
    for error in ERRORS:
        values = [results[g]["errors"].get(error, {"detected": 0, "total": 0}) for g in groups]
        lines.append(f"| Detected: {error} | " + " | ".join(f"{v['detected']}/{v['total']}" for v in values) + " |")
    for field in FIELDS:
        lines.append(f"| Field accuracy: {field} | " + " | ".join(fmt(results[g]["fields"][field]) for g in groups) + " |")
    return "\n".join(lines) + "\n"


def prepare_model_inputs(subset="all"):
    cfg = json.loads(CONFIG.read_text())
    categories = json.loads((CONFIG_DIR / cfg["categories"]).read_text())
    root = Path("out/generated")
    if subset == "all":
        generate(root, cfg)
    elif subset != "hard":
        raise ValueError("Unknown evaluation subset")
    return root, cfg, categories


def model_variants(root, cfg, categories, model, subset="all"):
    if subset == "hard":
        return {"Difficult PDF + model": evaluate_difficult(Path("data/hard"), cfg, categories, model=model)}
    if subset != "all":
        raise ValueError("Unknown evaluation subset")
    return {"XML + model category": evaluate(root, cfg, categories, model=model),
            "Easy PDF + model": evaluate_easy(root, cfg, categories, model=model),
            "Difficult PDF + model": evaluate_difficult(Path("data/hard"), cfg, categories, model=model)}


def main():
    cfg = json.loads(CONFIG.read_text())
    categories = json.loads((CONFIG_DIR / cfg["categories"]).read_text())
    root = Path("out/generated")
    generate(root, cfg)
    output = Path("results")
    output.mkdir(exist_ok=True)
    # Stage C measures the held-out set once; subsequent commands replay its
    # aggregate snapshot without reopening documents. Independent reviewers can
    # explicitly remeasure by removing the snapshot in their own checkout.
    snapshot = output / "difficult-evaluation-c2.json"
    if snapshot.exists():
        difficult = json.loads(snapshot.read_text())
    else:
        difficult = evaluate_difficult(Path("data/hard"), cfg, categories)
        snapshot.write_text(json.dumps(difficult, indent=2) + "\n")
    results = {"XML": evaluate(root, cfg, categories), "Easy PDF": evaluate_easy(root, cfg, categories),
               "Difficult PDF C1 (e428edf)": json.loads((output / "difficult-evaluation-c1.json").read_text()),
               "Difficult PDF C2": difficult}
    (output / "evaluation.json").write_text(json.dumps(results, indent=2) + "\n")
    table = render(results)
    (output / "evaluation.md").write_text(table)
    print(table)


if __name__ == "__main__":
    main()
