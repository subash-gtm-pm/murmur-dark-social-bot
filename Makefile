PYTHON := $(shell if [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo python3; fi)

.PHONY: help install demo eval test lint format ci api dashboard serve

help:
	@echo "Murmur — dark social attribution"
	@echo "  make install     editable install with dev and dashboard extras"
	@echo "  make demo        offline end-to-end synthetic book, eval, marts, write-back"
	@echo "  make eval        labelled-fixture accuracy and macro-F1"
	@echo "  make test        pytest"
	@echo "  make lint        ruff check and format check"
	@echo "  make ci          lint + test (what GitHub Actions runs)"
	@echo "  make api         FastAPI on :4317"
	@echo "  make dashboard   Streamlit on :4318"
	@echo "  make serve       demo, then API and dashboard together"

install:
	$(PYTHON) -m pip install -e ".[dev,dashboard]"

demo:
	$(PYTHON) -m murmur.demo

eval:
	$(PYTHON) -m murmur.eval

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .

format:
	$(PYTHON) -m ruff format .
	$(PYTHON) -m ruff check --fix .

ci: lint test

api:
	$(PYTHON) -m uvicorn murmur.api:app --host 0.0.0.0 --port 4317

dashboard:
	$(PYTHON) -m streamlit run streamlit_app/app.py --server.port 4318 --server.address 0.0.0.0 --server.headless true

serve:
	$(PYTHON) -m murmur.serve
