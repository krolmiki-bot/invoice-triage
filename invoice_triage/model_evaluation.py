"""Opt-in measurement, isolated from the frozen rule-based results."""
from argparse import ArgumentParser
from datetime import date
import json
from math import isfinite
from pathlib import Path

from .evaluation import prepare_model_inputs, model_variants, render
from .llm import BudgetExceeded, enabled_model
from .paths import MODEL_CONFIG


def run(model, subset, output=Path("out")):
    root, cfg, categories = prepare_model_inputs(subset)
    report = {"date": str(date.today()), "subset": subset}
    try:
        results = model_variants(root, cfg, categories, model, subset)
        report.update(status="completed", results=results)
        table = render(results)
    except BudgetExceeded as exc:
        # Never present partial routing as a completed benchmark.
        report.update(status="budget_stopped", results=None, reason=str(exc))
        table = f"Model evaluation stopped: {exc}. No complete measurement.\n"
    report["usage"] = model.summary()
    output.mkdir(parents=True, exist_ok=True)
    stem = "model-evaluation-hard" if subset == "hard" else "model-evaluation"
    (output / f"{stem}.json").write_text(json.dumps(report, indent=2) + "\n")
    (output / f"{stem}.md").write_text(table)
    print(table)
    print(json.dumps(report["usage"], indent=2))
    return report


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--subset", choices=("all", "hard"), default="all")
    parser.add_argument("--max-usd", type=float, default=3)
    args = parser.parse_args()
    if not isfinite(args.max_usd) or args.max_usd < 0:
        parser.error("MAX_USD must be finite and nonnegative")
    settings = json.loads(MODEL_CONFIG.read_text())
    model = enabled_model(settings, max_usd=args.max_usd)
    if model is None:
        print("Model results: not yet measured (ANTHROPIC_API_KEY unavailable).")
        return 0
    report = run(model, args.subset)
    return 0 if report["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
