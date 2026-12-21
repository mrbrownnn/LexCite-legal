# Lệnh thường dùng. `make help` để xem danh sách.
SHELL := /bin/bash
PY ?= .venv/bin/python
COMPOSE ?= docker compose
# Dev trên máy: compose mở postgres ở 5433, redis ở 6380.
DEV_DATABASE_URL ?= postgresql://legal:legal@localhost:5433/legal
DEV_REDIS_URL ?= redis://localhost:6380/0

.PHONY: help dev up down logs seed-users graph-up graph-load graph-quality ingest ingest-pg eval eval-gate eval-candidates test lint fmt migrate jobs-daily alert-check \
        backup verify-backup restore models-up obs-up install e2e

help: ## Liệt kê các lệnh
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Tạo .venv và cài thư viện (Python + web)
	uv venv -p 3.12 .venv
	uv pip install -p $(PY) -e '.[dev]'
	cd apps/web && npm ci

dev: ## Postgres + Redis bằng compose, API (uvicorn --reload) và web (next dev) chạy trên máy
	$(COMPOSE) up -d --wait postgres redis
	DATABASE_URL=$(DEV_DATABASE_URL) $(PY) -m apps.api.migrate
	@trap 'kill 0' INT TERM EXIT; \
	DATABASE_URL=$(DEV_DATABASE_URL) REDIS_URL=$(DEV_REDIS_URL) \
	  $(PY) -m uvicorn apps.api.main:app --reload --port 8000 & \
	(cd apps/web && API_INTERNAL_URL=http://localhost:8000 npm run dev) & \
	wait

up: ## Chạy toàn bộ stack bằng compose (postgres, redis, api, web)
	$(COMPOSE) up -d --build

down: ## Dừng stack (giữ dữ liệu trong volume)
	$(COMPOSE) down

logs: ## Xem log api + web
	$(COMPOSE) logs -f api web

models-up: ## Bật TEI bge-m3 + bge-reranker-v2-m3 (profile models) và cho api dùng chúng
	EMBEDDER=tei RERANKER=tei $(COMPOSE) --profile models up -d --build

obs-up: ## Bật otel-collector + Jaeger + Prometheus + Grafana (profile observability) và cho api xuất span
	OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 $(COMPOSE) --profile observability up -d

seed-users: ## Tạo tài khoản test dev (*@example.com, mật khẩu MockTest@2026; chỉ chạy khi ENV=dev/test)
	$(PY) -m scripts.seed_dev_users

graph-up: ## Bật Neo4j (profile graph) tại http://localhost:7474
	$(COMPOSE) --profile graph up -d --wait neo4j

graph-load: ## Xuất corpus (CORPUS=data/corpus.real.json) ra CSV và nạp vào Neo4j
	$(PY) -m scripts.export_neo4j --corpus $(or $(CORPUS),data/corpus.real.json) --out data/neo4j/import
	$(COMPOSE) --profile graph exec -T neo4j cypher-shell -u neo4j -p $${NEO4J_PASSWORD:-legalgraph} -f /scripts/neo4j_load.cypher

graph-quality: ## Đo chất lượng topology graph bằng Cypher (cần make graph-up && make graph-load)
	$(PY) -m scripts.graph_quality --out eval/results/graph_topology.md

ingest: ## Dựng data/corpus.json từ data/manifest.jsonl
	$(PY) -m core.ingest.cli --manifest data/manifest.jsonl --out data/corpus.json

ingest-pg: ## Dựng corpus và nạp vào Postgres (DATABASE_URL, mặc định compose dev)
	DATABASE_URL=$${DATABASE_URL:-$(DEV_DATABASE_URL)} $(PY) -m core.ingest.cli --postgres

eval: ## Chạy bộ đánh giá truy xuất (offline)
	$(PY) -m eval.run

eval-gate: ## Đánh giá + thoát mã 1 nếu tụt dưới ngưỡng (CI)
	$(PY) -m eval.run --gate

eval-candidates: ## Xuất eval_candidates (phản hồi 👎) ra eval/datasets/feedback.draft.jsonl để duyệt tay
	DATABASE_URL=$${DATABASE_URL:-$(DEV_DATABASE_URL)} $(PY) -m eval.export_candidates $(ARGS)

e2e: ## E2E Playwright trên stack compose thật (E2E_BASE_URL mặc định http://localhost:3000)
	$(COMPOSE) up -d --build --wait
	cd e2e && npm ci --no-audit --no-fund && npx playwright install chromium && npx playwright test --project=chromium

test: ## Chạy test Python và web
	$(PY) -m pytest -q
	cd apps/web && npm test

lint: ## ruff + eslint
	.venv/bin/ruff check core apps eval scripts tests
	cd apps/web && npm run lint

fmt: ## Tự sửa lỗi lint/format Python
	.venv/bin/ruff check --fix core apps eval scripts tests
	.venv/bin/ruff format core apps eval scripts tests

migrate: ## Áp dụng db/migrations (DATABASE_URL, mặc định compose dev)
	DATABASE_URL=$${DATABASE_URL:-$(DEV_DATABASE_URL)} $(PY) -m apps.api.migrate

jobs-daily: ## Job cập nhật hằng ngày: crawl, nạp lại, Postgres, báo corpus:reload
	DATABASE_URL=$${DATABASE_URL:-$(DEV_DATABASE_URL)} REDIS_URL=$${REDIS_URL:-$(DEV_REDIS_URL)} \
	  $(PY) -m core.ingest.update_job

alert-check: ## Kiểm tra ngưỡng lỗi / p95 / chi phí LLM, cảnh báo Telegram
	DATABASE_URL=$${DATABASE_URL:-$(DEV_DATABASE_URL)} $(PY) scripts/alert_check.py

backup: ## pg_dump vào backups/ (giữ 7 bản) rồi diễn tập khôi phục
	scripts/backup.sh
	scripts/verify_backup.sh

verify-backup: ## Khôi phục bản dump mới nhất vào DB tạm và đếm dòng
	scripts/verify_backup.sh

restore: ## Khôi phục: make restore FILE=backups/legal-....dump
	@test -n "$(FILE)" || (echo "cần FILE=backups/<file>.dump" && exit 1)
	scripts/restore.sh "$(FILE)"
