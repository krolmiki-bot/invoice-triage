PYTHON ?= python3.11
PY := .venv/bin/python
export PIP_CACHE_DIR := $(CURDIR)/.cache/pip
.PHONY: setup demo test generate schema
setup:
	$(PYTHON) -m venv .venv
	$(PY) -m pip install -r requirements.txt
generate:
	$(PY) -m invoice_triage.generator
demo:
	$(PY) -m invoice_triage.demo
test:
	$(PY) -m pytest -q -rs --basetemp=.cache/pytest-tmp
schema:
	$(PY) -m invoice_triage.schema
.PHONY: eval
eval:
	$(PY) -m invoice_triage.evaluation
.PHONY: eval-llm cost-estimate
eval-llm:
	$(PY) -m invoice_triage.model_evaluation
cost-estimate:
	$(PY) -m invoice_triage.estimate
.PHONY: demo-llm
demo-llm:
	$(PY) -m invoice_triage.demo --model-category
