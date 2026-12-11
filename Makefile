.PHONY: help install lock check gates golden evals test ci templates tdd-pdf

PY      ?= python3
DPF     ?= $(PY) -m dpf
PRODUCT ?= --all
UV_COMPILE ?= uv pip compile --universal --python-version 3.10 --generate-hashes --custom-compile-command "make lock"

help: ## list targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

install: ## install dpf (editable) with test dependencies, pinned by .github/requirements/dev.txt (as CI does)
	$(PY) -m pip install --require-hashes -r .github/requirements/dev.txt
	$(PY) -m pip install --no-deps -e .

lock: ## re-pin the hash-locked .github/requirements/*.txt (needs uv); add --upgrade to move versions
	$(UV_COMPILE) pyproject.toml --extra dev -o .github/requirements/dev.txt
	$(UV_COMPILE) .github/requirements/dbt.in -o .github/requirements/dbt.txt
	$(UV_COMPILE) .github/requirements/templates.in -o .github/requirements/templates.txt

check: ## framework validation and lint, then every gate up to G3 for every product
	$(DPF) check $(PRODUCT) --gate G3

gates: ## G4 too (fails until deployed-run evidence exists for the current build)
	$(DPF) check $(PRODUCT) --gate G4

golden: ## regenerate every golden copy, alternative engines included (review the diff!)
	$(DPF) generate --all --update-golden

evals: ## behavioural evals in tests/evals/
	$(DPF) eval

test: ## unit and contract tests
	$(PY) -m pytest

ci: check evals test ## everything CI runs
	$(DPF) generate --all --check --no-write

templates: ## render the Define-stage PDFs and worked examples (needs .github/requirements/templates.txt)
	$(PY) framework/templates/src/render.py

SPEC ?= examples/sales_performance/specs/tdd/spec.md
tdd-pdf: ## render a Markdown TDD v2 specification into a rich executive PDF (SPEC=path/to/spec.md)
	$(PY) framework/templates/src/render_tdd_pdf.py "$(SPEC)"
