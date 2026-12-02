"""Opt-in measurement, isolated from the frozen rule-based results."""
from datetime import date
import json
from pathlib import Path

from .evaluation import prepare_model_inputs, model_variants, render
from .llm import enabled_model


def main():
    settings = json.loads(Path("model.example.json").read_text())
    model = enabled_model(settings)
    if model is None:
        print("Model results: not yet measured (ANTHROPIC_API_KEY unavailable).")
        return
    root, cfg, categories = prepare_model_inputs()
    results = model_variants(root, cfg, categories, model)
    table = render(results)
    report = {"date": str(date.today()), "results": results, "usage": model.summary()}
    Path("out/model-evaluation.json").write_text(json.dumps(report, indent=2) + "\n")
    Path("out/model-evaluation.md").write_text(table)
    print(table)
    print(json.dumps(report["usage"], indent=2))


if __name__ == "__main__":
    main()
