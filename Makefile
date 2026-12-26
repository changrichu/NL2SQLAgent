.PHONY: install install-dev run api ui test lint eval clean help

help:
	@echo "NL2SQLAgent — make targets:"
	@echo "  make install      - editable install (api+postgres+ui extras)"
	@echo "  make install-dev  - editable install with dev/test extras"
	@echo "  make api          - run FastAPI on :8000"
	@echo "  make ui           - run Streamlit on :8501"
	@echo "  make test         - run pytest"
	@echo "  make eval         - run offline eval golden set"
	@echo "  make lint         - ruff check"
	@echo "  make clean        - remove caches"

install:
	pip install -e ".[api,postgres,ui]"

install-dev:
	pip install -e ".[api,postgres,ui,dev]"

api:
	PYTHONPATH=src uvicorn askdata.main:app --host 0.0.0.0 --port 8000 --reload

ui:
	PYTHONPATH=src streamlit run src/askdata/web_ui/streamlit_app.py

test:
	PYTHONPATH=src pytest tests/ -v

eval:
	PYTHONPATH=src python scripts/run_eval.py --mode offline

lint:
	ruff check src/ tests/ scripts/ eval/

clean:
	rm -rf __pycache__ .pytest_cache .ruff_cache .mypy_cache
	find . -type d -name "__pycache__" -exec rm -rf {} +
