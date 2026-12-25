# Lệnh thường dùng. `make help` để xem danh sách.
SHELL := /bin/bash
PY ?= .venv/bin/python
COMPOSE ?= docker compose
# Dev trên máy: compose mở postgres ở 5433, redis ở 6380.
DEV_DATABASE_URL ?= postgresql://legal:legal@localhost:5433/legal
DEV_REDIS_URL ?= redis://localhost:6380/0
PROD_COMPOSE ?= $(COMPOSE) -f docker-compose.yml -f docker-compose.prod.yml

.PHONY: ci-remote corpus-real up-real help dev up down logs seed-users graph-up graph-load graph-quality ingest ingest-pg eval eval-gate eval-candidates test lint fmt migrate \
        jobs-daily jobs-billing corpus-update load-corpus prod-up prod-load-corpus alert-check \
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

ci-remote: ## Chạy CI trên GitHub Actions cho branch hiện tại (đã push) và chờ kết quả, không chạy test ở máy
	@b=$$(git branch --show-current); \
	git push -q -u origin "$$b" && \
	gh workflow run ci.yml --ref "$$b" && sleep 8 && \
	id=$$(gh run list --workflow ci.yml --branch "$$b" --limit 1 --json databaseId -q '.[0].databaseId') && \
	gh run watch "$$id" --exit-status || { gh run view "$$id" --log-failed | tail -80; exit 1; }

graph-quality: ## Đo chất lượng topology graph bằng Cypher (cần make graph-up && make graph-load)
	$(PY) -m scripts.graph_quality --out eval/results/graph_topology.md

ingest: ## Dựng data/corpus.json từ data/manifest.jsonl
	$(PY) -m core.ingest.cli --manifest data/manifest.jsonl --out data/corpus.json

corpus-real: ## Tải văn bản thật từ vbpl.vn theo data/manifest.real.jsonl (tôn trọng robots.txt, ~10 phút) rồi dựng data/corpus.real.json
	$(PY) -m core.ingest.crawl --manifest data/manifest.real.jsonl
	$(PY) -m core.ingest.cli --manifest data/manifest.real.jsonl --out data/corpus.real.json

up-real: ## Chạy stack với corpus thật (cần make corpus-real trước)
	@test -f data/corpus.real.json || { echo "Thiếu data/corpus.real.json: chạy make corpus-real trước"; exit 1; }
	docker compose -f docker-compose.yml -f docker-compose.real.yml up --build -d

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

jobs-daily: ## Job nghiệp vụ hằng ngày (apps/api/jobs.py daily): nhắc gia hạn, hết hạn, dọn dữ liệu, báo điều khoản
	DATABASE_URL=$${DATABASE_URL:-$(DEV_DATABASE_URL)} REDIS_URL=$${REDIS_URL:-$(DEV_REDIS_URL)} \
	  $(PY) -m apps.api.jobs daily

jobs-billing: ## Job thanh toán (mỗi 5 phút): đối soát đơn PayOS/VNPay + phát hành hóa đơn
	DATABASE_URL=$${DATABASE_URL:-$(DEV_DATABASE_URL)} REDIS_URL=$${REDIS_URL:-$(DEV_REDIS_URL)} \
	  $(PY) -m apps.api.jobs billing

corpus-update: ## Cập nhật corpus: crawl theo manifest, dựng lại, nạp Postgres, báo corpus:reload
	DATABASE_URL=$${DATABASE_URL:-$(DEV_DATABASE_URL)} REDIS_URL=$${REDIS_URL:-$(DEV_REDIS_URL)} \
	  $(PY) -m core.ingest.update_job

load-corpus: ## Nạp corpus JSON vào Postgres (CORPUS=data/corpus.real.json; idempotent, xóa văn bản đã gỡ)
	DATABASE_URL=$${DATABASE_URL:-$(DEV_DATABASE_URL)} REDIS_URL=$${REDIS_URL:-$(DEV_REDIS_URL)} \
	  $(PY) -m scripts.load_corpus --corpus $(or $(CORPUS),data/corpus.real.json) $(LOAD_ARGS)

prod-up: ## Production: stack + TEI, kho văn bản từ Postgres (docker-compose.prod.yml)
	$(PROD_COMPOSE) up -d --wait

prod-load-corpus: ## Production: nạp ./data/<CORPUS_FILE> (mặc định corpus.real.json) vào Postgres bằng image api
	$(PROD_COMPOSE) --profile tools run --rm loader

alert-check: ## Kiểm tra lỗi / p95 / chi phí LLM / job / thanh toán / ghi trễ / backup, báo Telegram + email
	DATABASE_URL=$${DATABASE_URL:-$(DEV_DATABASE_URL)} REDIS_URL=$${REDIS_URL:-$(DEV_REDIS_URL)} \
	  $(PY) scripts/alert_check.py

backup: ## pg_dump (mã hóa + đẩy off-site nếu cấu hình) rồi diễn tập khôi phục
	scripts/backup.sh
	scripts/verify_backup.sh

verify-backup: ## Khôi phục bản mới nhất (VERIFY_FROM_REMOTE=1: tải từ off-site) vào DB tạm, kiểm tra
	scripts/verify_backup.sh

restore: ## Khôi phục: make restore FILE=backups/legal-....dump
	@test -n "$(FILE)" || (echo "cần FILE=backups/<file>.dump" && exit 1)
	scripts/restore.sh "$(FILE)"
