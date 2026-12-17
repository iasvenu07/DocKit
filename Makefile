.PHONY: setup run test lint benchmark benchmark-container
setup:
	python -m pip install -r requirements.txt
	cd web && npm ci && npx playwright install chromium
run:
	docker compose up --build
test:
	python -m pytest
lint:
	ruff check app tests
	mypy app
	cd web && npm run lint && npx tsc
benchmark-container:
	docker compose exec -T worker python - < tests/benchmark.py
benchmark:
	python -m tests.benchmark
