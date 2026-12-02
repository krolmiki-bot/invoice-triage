"""Offline cost scenario using the same evaluation inputs and request shapes."""
from argparse import ArgumentParser
import json
from math import ceil
from pathlib import Path

from . import categories as cat
from .evaluation import prepare_model_inputs, model_variants
from .llm import ModelError, cost
from .model_pdf import SYSTEM as PDF_SYSTEM


def tokens(value):
    return ceil(len(json.dumps(value, ensure_ascii=False).encode("utf-8")) / 3)


class Estimator:
    def __init__(self, cfg, categories):
        self.cfg = cfg
        self.categories = categories
        self.pdf_calls = self.xml_category_calls = self.pdf_category_calls = 0
        self.input_tokens = self.output_tokens = 0

    def account(self, system, payload, schema, max_tokens):
        self.input_tokens += 100 + tokens(system) + tokens(payload) + tokens(schema)
        self.output_tokens += max_tokens

    def request(self, system, payload, schema, max_tokens):
        self.account(system, payload, schema, max_tokens)
        if system == PDF_SYSTEM:
            self.pdf_calls += 1
            # Scenario: four unresolved lines per extracted PDF, each with a
            # 120-character description. Actual model output is unknown.
            for _ in range(4):
                self.pdf_category_calls += 1
                self.account(cat.SYSTEM, {"description": "x" * 120,
                                          "categories": self.categories["categories"]},
                             cat.SCHEMA, cat.MAX_OUTPUT)
        else:
            self.xml_category_calls += 1
        # Never fabricate extracted invoice fields or call an API.
        raise ModelError("Estimate only")

    def summary(self):
        return {"estimate_only": True, "model": self.cfg["model"],
                "pdf_calls": self.pdf_calls, "xml_category_calls": self.xml_category_calls,
                "assumed_pdf_category_calls": self.pdf_category_calls,
                "total_calls": self.pdf_calls + self.xml_category_calls + self.pdf_category_calls,
                "call_limit": self.cfg["max_calls"],
                "input_tokens_estimated": self.input_tokens,
                "output_tokens_at_request_caps": self.output_tokens,
                "cost_usd_estimated": round(cost(self.cfg, self.input_tokens, self.output_tokens), 4),
                "method": "UTF-8 JSON bytes / 3 rounded up + 100 framing tokens per call; "
                          "maximum output tokens; four unresolved 120-character items per PDF; "
                          "XML category attempts observed with a refusing stub; before call limit",
                "pricing_date": self.cfg["pricing_date"], "pricing_source": self.cfg["pricing_source"]}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--subset", choices=("all", "hard"), default="all")
    subset = parser.parse_args().subset
    root, cfg, categories = prepare_model_inputs(subset)
    model = Estimator(json.loads(Path("model.example.json").read_text()), categories)
    model_variants(root, cfg, categories, model, subset)
    print(json.dumps({"subset": subset, **model.summary()}, indent=2))


if __name__ == "__main__":
    main()
