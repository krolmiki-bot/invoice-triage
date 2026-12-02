"""Explicit opt-in transport, strict JSON responses and token accounting."""
import json
import os
from math import isfinite
from urllib.request import Request, urlopen


class ModelError(Exception):
    pass


class BudgetExceeded(Exception):
    """Stop the evaluation, not just the current invoice."""


def cost(cfg, input_tokens, output_tokens):
    return (input_tokens * cfg["input_usd_per_million"] +
            output_tokens * cfg["output_usd_per_million"]) / 1_000_000


class Model:
    def __init__(self, cfg, transport, *, max_usd=None):
        if max_usd is not None and (not isfinite(max_usd) or max_usd < 0):
            raise ValueError("MAX_USD must be finite and nonnegative")
        self.max_usd = max_usd
        self.cfg = cfg
        self.transport = transport
        self.calls = 0
        self.input_tokens = self.output_tokens = self.failures = 0

    def request(self, system, payload, schema, max_tokens):
        if self.max_usd is not None and self.reported_cost >= self.max_usd:
            raise BudgetExceeded("Reported API cost reached MAX_USD")
        if self.calls >= self.cfg["max_calls"]:
            raise ModelError("Call limit reached")
        self.calls += 1
        body = {
            "model": self.cfg["model"], "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            "output_config": {"format": {"type": "json_schema", "schema": schema}},
        }
        try:
            response = self.transport(body)
            usage = response["usage"]
            self.input_tokens += usage["input_tokens"]
            self.output_tokens += usage["output_tokens"]
            if self.max_usd is not None and self.reported_cost > self.max_usd:
                raise BudgetExceeded("Reported API cost exceeded MAX_USD")
            if response["stop_reason"] != "end_turn":
                raise ValueError("Incomplete response")
            return json.loads("".join(b["text"] for b in response["content"] if b["type"] == "text"))
        except BudgetExceeded:
            raise
        except Exception:
            self.failures += 1
            raise ModelError("Model response unavailable") from None

    @property
    def reported_cost(self):
        return cost(self.cfg, self.input_tokens, self.output_tokens)

    def summary(self):
        return {"model": self.cfg["model"], "calls": self.calls, "failures": self.failures,
                "reported_input_tokens": self.input_tokens, "reported_output_tokens": self.output_tokens,
                "reported_cost_usd": self.reported_cost, "max_usd": self.max_usd,
                "pricing_date": self.cfg["pricing_date"], "pricing_source": self.cfg["pricing_source"]}


def enabled_model(cfg, *, max_usd=None):
    """Only explicit CLI opt-in calls this; offline paths never inspect credentials."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None

    def transport(body):
        request = Request("https://api.anthropic.com/v1/messages",
                          data=json.dumps(body).encode(),
                          headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                                   "content-type": "application/json"}, method="POST")
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read(2_000_000))

    return Model(cfg, transport, max_usd=max_usd)


def object_schema(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}
