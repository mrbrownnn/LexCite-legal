# Vận hành

Tài liệu cho người triển khai và trực hệ thống. Lệnh tắt nằm trong `Makefile` (`make help`).

## 1. Môi trường

| | dev | staging | prod |
|---|---|---|---|
| Chạy ở đâu | máy lập trình viên | 1 VPS, `docker compose` | VPS/VM riêng, `docker compose` (hoặc nhiều replica sau load balancer) |
| Cách khởi động | `make dev` (Postgres + Redis + Neo4j bằng compose, API `uvicorn --reload`, web `next dev`) hoặc `make up` | tự động khi push `main` | `workflow_dispatch` + người duyệt |
| Embedding / rerank | `EMBEDDER=hashing`, `RERANKER=lexical` (giả lập, không cần GPU) | `make models-up` (TEI bge-m3 + bge-reranker-v2-m3) | TEI (CPU, hoặc GPU với image `ghcr.io/huggingface/text-embeddings-inference:<gpu-tag>`) |
| LLM | `LLM_PROVIDER=offline` | `anthropic`, khóa riêng của staging, trần chi phí thấp | `anthropic`, khóa production |
| Thanh toán / hóa đơn / email | `mock` / `mock` / `console` | PayOS + VNPay sandbox, Stripe test, SePay eInvoice sandbox / Resend (tên miền phụ) | PayOS + VNPay + Stripe live, SePay eInvoice / Resend (mục 13) |
| `COOKIE_SECURE` | `false` | `true` | `true` |
| Dữ liệu | corpus demo (`tests/fixtures`) | bản sao kho văn bản production, **không** có dữ liệu người dùng thật | thật |
| Kho văn bản | file `data/corpus.json` trong bộ nhớ | như prod | Postgres (`CORPUS_SOURCE=postgres`, `RETRIEVER=postgres`), `docker-compose.prod.yml` (mục 5.1) |
| Knowledge graph | Neo4j; api tự đồng bộ từ file corpus lúc khởi động | như prod | Neo4j (`GRAPH_STORE=neo4j`), nạp bằng `loader` (mục 5.2) |
| `NEO4J_PASSWORD` | mặc định `legalgraph` | đặt riêng | bắt buộc đặt riêng: compose và api từ chối chạy nếu thiếu hoặc dùng giá trị mặc định |

Cổng trên máy khi chạy compose: Postgres **5433**, Redis **6380**, Neo4j 7474 (giao diện) và 7687 (bolt), API 8000,
web 3000 (tránh đụng Postgres/Redis cài sẵn). Neo4j chỉ mở trên `127.0.0.1`; production không mở 7474.
Biến môi trường: xem `.env.example` (mọi biến đều có chú thích). `.env` không bao giờ được commit; trên máy chủ đặt ở
`/srv/legalrag/.env`, quyền `600`, chủ sở hữu là user chạy docker.

## 2. Luồng triển khai

```
PR ──► CI (ruff, pytest với Postgres+Redis thật, ingest, eval --gate, web lint/test/build, audit phụ thuộc)
merge main ──► Deploy: build image api + web ──► push GHCR (tag = sha commit, và :main)
           ──► staging: ssh -> docker compose pull && up -d --no-build ──► kiểm tra /api/healthz
thủ công   ──► Actions > Deploy > Run workflow (image_tag = sha đã chạy ổn ở staging)
           ──► environment "production" chờ người duyệt ──► backup DB ──► pull + up -d ──► healthz
```

Chuẩn bị máy chủ (một lần): cài Docker; `git clone` repo vào `/srv/legalrag` (chỉ cần `docker-compose.yml`,
`docker-compose.prod.yml`, `scripts/`, `ops/systemd/`, `.env`); `docker login ghcr.io` bằng token chỉ có quyền
`read:packages`; tạo user deploy và thêm public key. Trong `/srv/legalrag/.env` đặt
`NEO4J_PASSWORD` và `COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml` để mọi lệnh `docker compose` (deploy, cron, systemd) dùng cấu hình
production; rồi nạp kho văn bản lần đầu (mục 5.1).

Đường dẫn kiểm tra sức khỏe: API trả `GET /healthz` (sống) và `GET /readyz` (DB + Redis + kho văn bản đã nạp + `graph`: Neo4j
trả lời và có đủ mọi văn bản trong kho; 503 nếu thiếu một mục); web chuyển tiếp chúng thành `/api/healthz`, `/api/readyz` (`apps/web/next.config.ts`) — workflow deploy và dịch vụ
uptime gọi qua tên miền web.

Secrets GitHub (Settings > Environments, chỉ ghi tên, không bao giờ ghi giá trị vào repo):
`STAGING_SSH_KEY`, `STAGING_SSH_HOST`, `STAGING_SSH_USER`, `STAGING_SSH_KNOWN_HOSTS`, `PROD_SSH_KEY`, `PROD_SSH_HOST`,
`PROD_SSH_USER`, `PROD_SSH_KNOWN_HOSTS`; biến `STAGING_URL`, `PRODUCTION_URL`. Nạp corpus tự động (mục 5.1): biến
`CORPUS_RUNNER`, `CORPUS_LOAD_MODE`; chế độ `direct` thêm secret `PROD_DATABASE_URL`, `PROD_REDIS_URL`, `PROD_TEI_EMBED_URL`,
`PROD_NEO4J_URI`, `PROD_NEO4J_PASSWORD` (`PROD_NEO4J_USER` nếu khác `neo4j`). Environment `production` bật
**Required reviewers** và chỉ cho branch `main`.

Quay lui (rollback) phiên bản: chạy lại workflow production với `image_tag` của bản trước. Image cũ vẫn còn trên GHCR.

## 3. Migration và quay lui

- Migration là file SQL đánh số trong `db/migrations/` (`001_init.sql`, `002_...sql`), áp dụng bằng
  `python -m apps.api.migrate` (container api chạy lệnh này trước uvicorn). Bảng `schema_migrations` ghi file đã áp dụng;
  advisory lock đảm bảo nhiều replica khởi động cùng lúc không chạy trùng. Mỗi file chạy trong một transaction.
- **Chỉ tiến, không lùi.** Không viết migration "down". Thay vào đó mọi migration phải **tương thích ngược với bản
  code đang chạy** (expand → migrate → contract):
  1. *expand*: thêm cột/bảng mới (cho phép NULL hoặc có DEFAULT), không đổi tên, không xóa;
  2. triển khai code đọc/ghi cả hai dạng; backfill dữ liệu bằng job riêng;
  3. *contract*: ở một bản phát hành sau, xóa cột cũ.
  Nhờ vậy quay lui code (chạy image cũ) luôn an toàn với schema mới.
  **Ngoại lệ:** `014_drop_legal_edges.sql` xóa bảng `legal_edges` mà bản trước còn đọc. Quay lui qua mốc này phải khôi phục
  bản sao lưu chụp trước triển khai (mục 4).
- Tạo index trên bảng lớn bằng `CREATE INDEX CONCURRENTLY` trong file migration riêng (không trong transaction).
- Khi một migration hỏng dữ liệu: dừng api → khôi phục bản sao lưu tự động chụp ngay trước triển khai (xem mục 4) →
  chạy image cũ.

## 4. Sao lưu và diễn tập khôi phục

- `make backup` = `scripts/backup.sh` (pg_dump định dạng custom vào `backups/<db>-YYYYmmdd-HHMMSS.dump`, quyền 600,
  giữ 7 bản mới nhất, chỉnh bằng `BACKUP_KEEP`) rồi `scripts/verify_backup.sh`.
- **Sao lưu ra ngoài máy chủ (mã hóa)**: đặt `BACKUP_REMOTE` thì `backup.sh` mã hóa bản dump rồi đẩy lên object storage
  khác nhà cung cấp/vùng với máy chủ, và xóa bản off-site cũ hơn `BACKUP_REMOTE_KEEP_DAYS` (30; nên bật thêm lifecycle
  của bucket). Không có khóa mã hóa thì script dừng, không bao giờ đẩy bản rõ.

  | Biến | Ý nghĩa |
  |---|---|
  | `BACKUP_REMOTE` | `s3://bucket/prefix` (aws cli; S3-compatible như R2/B2/MinIO: `AWS_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION`) hoặc `remote:path` của rclone (`RCLONE_CONFIG_<REMOTE>_*` hoặc `rclone.conf`) |
  | `BACKUP_AGE_RECIPIENTS` | khóa công khai [age](https://age-encryption.org) (phân cách dấu phẩy) — khuyên dùng: máy chủ chỉ giữ khóa công khai, khóa bí mật (`BACKUP_AGE_IDENTITY`, file) cất ngoài máy chủ |
  | `BACKUP_PASSPHRASE` | hoặc mật khẩu gpg đối xứng (AES256). Đơn giản hơn, cho phép diễn tập off-site ngay trên máy chủ; mất máy chủ = lộ mật khẩu |
  | `BACKUP_REMOTE_KEEP_DAYS` | số ngày giữ bản off-site (30; `0` = không xóa) |
  | `VERIFY_MIN_ROWS` | số dòng tối thiểu khi diễn tập, mặc định `legal_documents=1 legal_chunks=1 plans=1` |

  Cất mật khẩu/khóa bí mật ở trình quản lý mật khẩu của nhóm (không chỉ trên máy chủ): mất khóa = mất bản sao lưu.
- **Diễn tập khôi phục**: `scripts/verify_backup.sh [FILE]` (FILE `.dump`, `.dump.gpg` hoặc `.dump.age`) nạp bản sao lưu
  vào database tạm, kiểm tra đủ bảng và số dòng tối thiểu, rồi xóa DB tạm; `VERIFY_FROM_REMOTE=1` tải bản off-site mới nhất,
  giải mã rồi kiểm tra — chứng minh bản ngoài máy chủ dùng được. Thành công ghi `backups/.last_verify_ok`, backup ghi
  `backups/.last_backup`; `alert_check.py` báo khi một trong hai cũ hơn 26 giờ. Mã thoát khác 0 = bản sao lưu hỏng.
- **Lịch (systemd, khuyên dùng)** — các unit trong `ops/systemd/`:

  ```
  sudo install -d -m 700 /etc/legalrag && sudo install -m 600 /dev/null /etc/legalrag/backup.env   # điền biến ở trên
  sudo cp ops/systemd/legalrag-* /etc/systemd/system/ && sudo systemctl daemon-reload
  sudo systemctl enable --now legalrag-backup.timer legalrag-verify-remote.timer
  systemctl list-timers 'legalrag-*'; journalctl -u legalrag-backup.service -n 50
  ```

  `legalrag-backup.timer`: 02:15 hằng đêm (backup + diễn tập bản vừa tạo); `legalrag-verify-remote.timer`: Chủ nhật 03:30
  diễn tập từ bản off-site. Unit lỗi gọi `legalrag-alert.service` (`OnFailure=`). Cài `gpg` hoặc `age`, và `aws` hoặc
  `rclone` trên máy chủ. Chỉnh `User=` cho đúng user deploy. Không dùng systemd thì cron tương đương:
  `15 2 * * * cd /srv/legalrag && set -a && . /etc/legalrag/backup.env && make backup >> /var/log/legalrag-backup.log 2>&1`.
  Workflow deploy production chụp thêm một bản trước mỗi lần triển khai.
- Khôi phục thật: `docker compose stop api` → `make restore FILE=backups/....dump` (nạp vào `<db>_restore`, kiểm tra,
  hỏi xác nhận, rồi đổi tên `<db>` → `<db>_old_<ts>` và `<db>_restore` → `<db>`) → `docker compose start api`.
  DB cũ được giữ để so sánh; xóa tay khi chắc chắn.
- Các script tự chọn cách chạy: biến `PG_CONTAINER` (docker exec), service compose `postgres` đang chạy, hoặc binary
  trên máy với biến libpq (`PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`, `PGDATABASE`).
- Redis chỉ chứa dữ liệu tạm (rate limit, hạn mức trong ngày, cache): không cần sao lưu; bật AOF để giữ qua khởi động lại.
- Neo4j không cần sao lưu: graph dựng lại được từ corpus (mục 5.2). Quyết định duyệt cạnh nằm ở bảng Postgres
  `legal_edge_reviews` nên có trong bản sao lưu Postgres.
- Khóa JWT (`JWT_KEYS_DIR`, volume `jwtkeys`) sao lưu riêng, mã hóa (mất khóa = mọi người phải đăng nhập lại, không mất dữ liệu).

## 5. Dữ liệu pháp luật

- `make ingest` dựng `data/corpus.json`; `make ingest-pg` nạp Postgres và Neo4j (idempotent: chạy lại chỉ cập nhật, chỉ embed
  chunk đổi nội dung, xóa chunk không còn).
- Cập nhật corpus `make corpus-update` (`core/ingest/update_job.py`; khác `make jobs-daily` là job nghiệp vụ
  `apps/api/jobs.py daily`): tải lại theo manifest (`core/ingest/crawl.py`: tôn trọng
  robots.txt, giãn cách ≥ 3 giây, ETag/Last-Modified) → dựng lại toàn bộ corpus + graph + hiệu lực → so sánh với bản trước
  → nạp Postgres và Neo4j → nếu có thay đổi: `SADD corpus:changed <doc_id...>` (TTL 7 ngày) và `PUBLISH corpus:reload
  {"doc_ids": [...], "provision_ids": [...], "removed_docs": [...], "at": ...}`. API nghe kênh `corpus:reload` để nạp lại
  corpus và xóa semantic cache theo doc_id; danh sách `provision_ids` dùng để báo người theo dõi điều khoản.
  Cron gợi ý: `30 1 * * *`.
- **Trước khi thêm nguồn crawl mới, đọc điều khoản sử dụng của trang.** Ưu tiên vbpl.vn và Công báo; không crawl trang
  tổng hợp thương mại khi chưa có thỏa thuận.
- Cạnh graph không chắc chắn: `python -m core.ingest.cli --confirm-edges` gửi một batch tới model nhỏ (Message Batches,
  rẻ hơn 50%) lúc nạp; không có lệnh gọi LLM nào cho graph lúc người dùng hỏi. Mỗi lần nạp lớn, lấy mẫu 50 cạnh kiểm tra
  tay; quyết định duyệt trên trang quản trị lưu ở bảng `legal_edge_reviews` và được áp lại mỗi lần nạp graph.
- PDF scan: `core/ingest/ocr.py` (cài `.[ocr]` + Tesseract `vie`), văn bản OCR được gắn cờ `ocr` và giao diện cảnh báo.
- Đổi embedder (hashing → TEI, hoặc đổi model) phải nạp lại toàn bộ vector: `make load-corpus LOAD_ARGS=--reembed`
  (`load_corpus_to_postgres(..., reembed=True)`).

### 5.1 Production với corpus thật (Postgres + Neo4j + TEI)

Production không dùng corpus demo trong image: `docker-compose.prod.yml` đặt `CORPUS_SOURCE=postgres`, `RETRIEVER=postgres`,
`GRAPH_STORE=neo4j`, `EMBEDDER=tei`, `RERANKER=tei`, bật `tei-embed` (bge-m3) và `tei-rerank` (bge-reranker-v2-m3) có healthcheck và giới hạn
CPU/RAM, chỉ mở cổng trên `127.0.0.1`. Image api vẫn chứa corpus demo (dev/CI/e2e) nhưng bỏ qua khi
`CORPUS_SOURCE=postgres`; build không có nó bằng `--build-arg DEMO_CORPUS=0`. Máy CPU: tối thiểu 8 vCPU / 16 GB RAM.

Trước khi khởi động, đặt `NEO4J_PASSWORD` (`openssl rand -hex 24`), `PROMPT_CANARY` (ít nhất 16 ký tự ngẫu nhiên), `BILLING_PROVIDER=stripe` và
`EINVOICE_PROVIDER=sepay` (hoặc `none` nếu chưa phát hành hóa đơn) trong `.env` trên máy chủ; xem mục 13.

```
# 1. Corpus thật (dựng trên máy truy cập được vbpl.vn: make corpus-update, hoặc artifact corpus-real-* của workflow
#    Corpus update) chép lên máy chủ: /srv/legalrag/data/corpus.real.json
# 2. Bật stack production (lần đầu TEI tải model ~3 GB vào volume tei-models)
make prod-up                       # = docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --wait
# 3. Nạp vào Postgres và Neo4j (migration -> upsert văn bản/chunk/Điều -> embed qua TEI -> xóa văn bản đã gỡ -> đồng bộ
#    graph -> corpus:reload)
make prod-load-corpus              # CORPUS_FILE=<tên file trong ./data> nếu khác corpus.real.json
# 4. Kiểm tra: corpus=true và graph=true, rồi hỏi thử
curl -fsS http://127.0.0.1:8000/readyz
```

`scripts/load_corpus.py` (`make load-corpus CORPUS=...` khi chạy ngoài compose) idempotent: chạy lại chỉ embed chunk mới
hoặc đổi nội dung; in một dòng JSON thống kê (`loaded`, `totals`, `diff`). Chặn nạp khi corpus có ít hơn `--min-docs` văn
bản hoặc sẽ xóa hơn 20% văn bản đang có (`--max-removed-ratio`, ghi đè bằng `--force`) — corpus dựng hỏng vì lỗi mạng không
xóa sạch production. Kho rỗng hoặc Neo4j thiếu văn bản thì `/readyz` trả 503 và log api báo cần nạp. Job `apps/api/jobs.py daily` đọc kho từ
Postgres khi `CORPUS_SOURCE=postgres` (email điều khoản theo dõi).

**Tự động sau khi merge PR cập nhật corpus** — workflow `Corpus load` (`.github/workflows/corpus-load.yml`) chạy khi
`data/manifest.real.jsonl` đổi trên `main` (hoặc chạy tay, có tùy chọn `reembed`), trên self-hosted runner `CORPUS_RUNNER`
(GitHub-hosted runner bị vbpl.vn chặn), trong environment `production` (chờ người duyệt): dựng lại corpus, eval gate offline,
rồi nạp:

| `CORPUS_LOAD_MODE` | Cách nạp | Secret cần |
|---|---|---|
| `ssh` (mặc định) | `scp` corpus lên `/srv/legalrag/data/`, chạy service `loader` bằng đúng image api đang chạy, TEI trong mạng compose | `PROD_SSH_KEY`, `PROD_SSH_HOST`, `PROD_SSH_USER`, `PROD_SSH_KNOWN_HOSTS` |
| `direct` | runner kết nối thẳng DB/Neo4j/Redis/TEI (VPN, mạng nội bộ) | `PROD_DATABASE_URL`, `PROD_REDIS_URL`, `PROD_TEI_EMBED_URL`, `PROD_NEO4J_URI`, `PROD_NEO4J_PASSWORD` (`PROD_NEO4J_USER` nếu khác `neo4j`) |

Workflow không chạy migration (`--no-migrate`): schema do lần deploy api quản lý. Không đặt `CORPUS_RUNNER` thì workflow bỏ qua.

**Kiểm chứng tại chỗ không cần TEI**: tạo DB riêng (`CREATE DATABASE legal_prod_test` trên Postgres dev cổng 5433, không
đụng DB `legal` đang dùng) và một Neo4j riêng (đặt `NEO4J_URI`; loader xóa khỏi graph những văn bản không có trong corpus đang nạp),
nạp `DATABASE_URL=postgresql://legal:legal@localhost:5433/legal_prod_test EMBEDDER=hashing make
load-corpus LOAD_ARGS=--no-notify` (87 văn bản, 25 816 chunk, ~1,5 phút; chạy lại: 0 chunk embed, diff rỗng), rồi chạy API
với `CORPUS_SOURCE=postgres RETRIEVER=postgres GRAPH_STORE=neo4j EMBEDDER=hashing RERANKER=st` trỏ vào DB đó và hỏi qua `/api/v1/guest/...`.
`EMBEDDER=st` (bge-m3 trong tiến trình, cùng không gian vector với TEI bge-m3) cũng dùng được nhưng embed 25 816 chunk trên
laptop mất hơn một giờ; embedder lúc nạp và lúc chạy API phải giống nhau. Xóa DB thử khi xong.

### 5.2 Knowledge graph trên Neo4j

Neo4j giữ cấu trúc văn bản và cạnh pháp lý (sửa đổi, thay thế, bãi bỏ, hướng dẫn, dẫn chiếu, định nghĩa); Postgres giữ
nội dung, embedding và quyết định duyệt cạnh (`legal_edge_reviews`). Trên corpus 111 văn bản: 18.455 cạnh pháp lý và 21 cạnh
chờ duyệt.

| Biến | Ý nghĩa |
|---|---|
| `GRAPH_STORE` | `neo4j` (compose đặt sẵn; bắt buộc khi `CORPUS_SOURCE=postgres`) hoặc `memory` (test, eval, chạy lẻ) |
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_DATABASE` | mặc định `bolt://localhost:7687`, `neo4j`, `neo4j`; trong compose là `bolt://neo4j:7687` |
| `NEO4J_PASSWORD` | tối thiểu 8 ký tự, bắt buộc đặt riêng ở production |

- **Nạp.** `CORPUS_SOURCE=file`: api đồng bộ graph lúc khởi động. `CORPUS_SOURCE=postgres`: `make prod-load-corpus` nạp cả
  Postgres và Neo4j; `/readyz` báo `graph=false` cho tới khi Neo4j có đủ mọi văn bản trong kho. Chỉ văn bản có phần graph
  thay đổi mới được ghi lại. Đo trên laptop với corpus 111 văn bản: nạp lần đầu khoảng 18 giây, nạp lại khi không đổi 0,4 giây,
  truy vấn mở rộng p50 1,6 ms và p95 4,5 ms.
- **Bộ nhớ.** Heap 512 MB và page cache 256 MB (`docker-compose.yml`); đo sau khi nạp corpus 111 văn bản, container dùng
  khoảng 0,9 GB. Production giới hạn 1,5 GB; corpus lớn hơn nhiều thì tăng cả heap, page cache và giới hạn này.
- **Neo4j ngừng hoạt động.** Câu hỏi trả sự kiện `error` sau khoảng 7 giây và lượt hỏi được hoàn lại; `/readyz` trả 503 với
  `graph=false`, `/healthz` vẫn 200. Khi Neo4j chạy lại, api tự kết nối lại, không cần khởi động lại. Nếu api khởi động lúc
  Neo4j chưa chạy thì api thoát và Docker khởi động lại nó cho tới khi kết nối được. Xử lý: `docker compose ps neo4j`,
  `docker compose logs --tail 50 neo4j`, `docker compose up -d neo4j`.
- **Mất hoặc hỏng dữ liệu Neo4j.** Không cần bản sao lưu: dừng api và neo4j, xóa volume `legalrag_neo4jdata`, bật lại rồi nạp
  (`make prod-load-corpus`; với `CORPUS_SOURCE=file` chỉ cần khởi động api).
- **Đổi mật khẩu.** `NEO4J_AUTH` chỉ có tác dụng khi volume được tạo lần đầu; sửa `.env` sau đó không đổi mật khẩu trong
  database, khiến neo4j không qua được healthcheck. Đổi trong database trước bằng `cypher-shell -d system` với lệnh
  `ALTER CURRENT USER SET PASSWORD FROM '<cũ>' TO '<mới>'`, rồi sửa `.env` và chạy `docker compose up -d`.
  Lỡ sửa `.env` trước: đặt lại mật khẩu cũ trong `.env`, chạy `docker compose up -d neo4j`, rồi làm theo thứ tự trên
  (healthcheck sai mật khẩu liên tục khiến Neo4j tạm khóa đăng nhập).
- **Kiểm tra chất lượng.** `make graph-quality` chạy các truy vấn Cypher trên Neo4j đang chạy.

**Nâng cấp từ bản còn bảng `legal_edges`:**

1. Trên máy chủ, cập nhật `docker-compose.yml` và `docker-compose.prod.yml` (workflow deploy không cập nhật hai file này), đặt
   `NEO4J_PASSWORD` trong `.env`. Làm bước này trước khi deploy: api bản mới không khởi động được nếu thiếu Neo4j.
   Nếu từng bật profile `graph` cũ thì volume `neo4jdata` còn giữ mật khẩu cũ: dùng lại mật khẩu đó hoặc xóa volume.
2. Deploy. Migration `014_drop_legal_edges.sql` xóa bảng `legal_edges`; quyết định duyệt cạnh được giữ lại.
3. Chạy `make prod-load-corpus`. Trước khi bước này xong, `/readyz` trả 503 và câu trả lời không có phần mở rộng bằng graph.
4. Kiểm tra `/readyz` có `graph=true`.


## 6. Giám sát và cảnh báo

### 6.1 Khối AI: trace, metric, log, rag_traces

- **Trace (OpenTelemetry)** — `core/telemetry.py`. Span gốc `HTTP <method> <route>` (ObservabilityMiddleware) → `rag.answer`
  → các bước `rag.understand`, `rag.cache`, `rag.retrieve` (`rag.lookup`, `rag.hybrid` › `rag.bm25` / `rag.dense` /
  `rag.fusion`, `rag.graph_expand`, `rag.rerank`), `rag.sufficiency`, `rag.generate`, `rag.verify_citations`, `rag.fallback`.
  Span LLM mang thuộc tính GenAI (`gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`,
  `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`, `gen_ai.server.time_to_first_token`) cùng
  `llm.cost_usd`, `llm.effort`, `llm.outcome` (ok/refused/error), `llm.refusal`, `llm.provider_failover`.
  **Không có nội dung**: câu hỏi chỉ ghi `rag.question.sha256` + `rag.question.length`; `TRACE_CONTENT=true` (chỉ dev) mới
  ghi nguyên văn, và collector trong `ops/` vẫn xóa thuộc tính này. Xuất OTLP/HTTP khi đặt `OTEL_EXPORTER_OTLP_ENDPOINT`;
  không đặt thì span chỉ dùng để sinh trace id. Trace id có trong header `X-Trace-Id`, sự kiện SSE `final`/`error`
  (`trace_id`), log JSON và `rag_traces.trace_id`.
- **Metric (Prometheus)** — `GET /metrics` (Bearer `METRICS_TOKEN`, hoặc chỉ mạng nội bộ khi không đặt). API chạy một
  tiến trình uvicorn; nếu tăng `--workers` phải bật chế độ multiprocess của prometheus_client.

  | Metric | Nhãn | Ý nghĩa |
  |---|---|---|
  | `http_requests_total`, `http_request_duration_seconds` | method, route (template), status | lưu lượng, lỗi, độ trễ |
  | `rag_stage_duration_seconds` | stage | độ trễ từng bước RAG |
  | `rag_answers_total` | status, lang | tỷ lệ ok / no_basis / refused / llm_unavailable / blocked / error |
  | `rag_citation_verification_total` | outcome (verified, partial, regenerated_*, unchecked) | kiểm chứng trích dẫn |
  | `rag_citation_unsupported_sentences_total` | | số câu không được nguồn hỗ trợ |
  | `rag_model_fallback_total` | outcome (accepted, rejected, error) | sinh lại bằng model dự phòng |
  | `rag_semantic_cache_requests_total` | result (hit, miss) | tỷ lệ trúng semantic cache |
  | `rag_rerank_top_score` (histogram 0..1) | | theo dõi trôi ngưỡng `MIN_RERANK_SCORE` |
  | `llm_tokens_total` | model, purpose, type (input, output, cache_read, cache_write) | token |
  | `llm_cost_usd_total` | model, purpose | chi phí; so với gauge `llm_daily_cost_cap_usd` |
  | `llm_requests_total`, `llm_request_duration_seconds` | model, purpose, outcome | lệnh gọi LLM |
  | `llm_time_to_first_token_seconds` | model | TTFT |
  | `llm_provider_failover_total` | purpose | chuyển sang nhà cung cấp dự phòng |
  | `rate_limit_rejections_total` | route | 429 `rate_limited` |
  | `quota_exhausted_total` | | 429 `quota_exceeded` |
  | `job_duration_seconds`, `job_runs_total`, `job_last_success_timestamp_seconds`, `job_last_duration_seconds` | job | tác vụ nền (`chat_answer`) và job cron (`jobs_daily`, ghi qua Redis `metrics:jobs`) |
  | `background_tasks_in_progress`, `http_requests_in_progress`, `rag_traces_saved_total` | | |

- **Log JSON** — `apps/api/logging_setup.py` (stdlib, không thư viện ngoài). `LOG_FORMAT=json` (mặc định ở staging/prod):
  mỗi dòng `{ts, level, logger, msg, trace_id, span_id, route, method, status, duration_ms, org}`; `org` là hash 12 ký tự
  của org_id, không ghi org_id/user_id thô; thông điệp và traceback qua `apps/api/pii.mask_pii`. Log truy cập do
  middleware ghi (logger `api.access`), log truy cập của uvicorn tắt ở chế độ json.
- **rag_traces** (migration `005_rag_traces.sql`, RLS theo tổ chức) — một dòng cho mỗi câu trả lời được lấy mẫu: thời gian
  từng bước, chunk đã truy xuất + điểm, model, chi phí, token, trạng thái, tóm tắt kiểm chứng, fallback, trace id, phản hồi
  người dùng. Lấy mẫu 100% khi lỗi / `no_basis` / `refused` / `llm_unavailable` / `blocked` / `partially_verified`, còn lại
  `RAG_TRACE_SAMPLE_RATE` (10%). Câu không được lấy mẫu giữ tạm 24 giờ trong Redis; người dùng bấm 👎 thì được ghi
  (`sample_reason = feedback`). Job hằng ngày xóa dòng cũ hơn `RAG_TRACE_RETENTION_DAYS` (30). Trang `/admin/ai` và
  `GET /api/v1/admin/ai/overview`, `/admin/ai/traces/{id}` đọc bảng này.
- **Ngăn xếp quan sát** — `make obs-up` (= `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 docker compose --profile
  observability up -d`): otel-collector (`ops/observability/otel-collector.yaml`) → Jaeger (`127.0.0.1:16686`),
  Prometheus (`127.0.0.1:9090`, giữ 30 ngày, luật cảnh báo `ops/observability/alerts.yml`), Grafana (`127.0.0.1:3001`,
  mật khẩu `GRAFANA_ADMIN_PASSWORD`, datasource + dashboard "Legal RAG — AI block" được provision sẵn). Các cổng chỉ mở trên
  localhost: truy cập qua SSH tunnel. Prometheus gọi `api:8000/metrics` trong mạng compose (nội bộ, không cần token).
- **Luật cảnh báo Prometheus**: `ApiHighErrorRate` (5xx > 5%), `AnswerLatencyP95High` (p95 trả lời > 15 s), `RagStageSlow`,
  `RateLimitSurge`, `LlmCostNearDailyCap` (chi phí 24h > 80% `llm_daily_cost_cap_usd`), `CitationVerificationFailureSpike`
  (> 30%), `ModelFallbackSpike` (> 20%), `LlmProviderFailover`, `LlmRefusalOrErrorSpike`, `NoBasisRateHigh` (> 40%),
  `DailyJobStale`. Chưa có Alertmanager: xem cảnh báo trong Prometheus/Grafana, hoặc nối Alertmanager → Telegram khi cần;
  `scripts/alert_check.py` (bên dưới) vẫn là kênh báo động chính.

### 6.2 Lỗi, uptime, cron cảnh báo

- **Sentry** — chỉ API, chỉ bật khi đặt `SENTRY_DSN` (`apps/api/sentry.py`): lỗi chưa bắt và trace hiệu năng lấy mẫu
  `SENTRY_TRACES_SAMPLE_RATE` (mặc định 0.05); `SENTRY_ENVIRONMENT` (mặc định theo `ENV`), `SENTRY_RELEASE` (nên đặt git SHA
  lúc build). Không gửi PII: `send_default_pii=False`, không gửi thân request (câu hỏi, mật khẩu), query string, cookie,
  header xác thực/IP, biến cục bộ trong stack frame; email/SĐT/CCCD trong message và breadcrumb bị che bằng
  `apps/api/pii.py`. **Web (Next.js) chưa có Sentry**: lỗi phía trình duyệt/SSR chỉ thấy qua log container `web`.
- **Uptime**: dịch vụ ngoài (UptimeRobot, Better Stack...) gọi `GET /api/healthz` (sống) và `/api/readyz` (DB + Redis + kho văn bản + Neo4j)
  mỗi phút, báo khi 2 lần liên tiếp lỗi. API phục vụ `/healthz` và `/readyz`; `/api/healthz`, `/api/readyz` là rewrite
  của web (`apps/web/next.config.ts`), nên kiểm tra qua domain web đo được cả web lẫn API. Gọi thẳng API thì dùng `/healthz`.
- **Ngưỡng** — `scripts/alert_check.py` chạy mỗi 5 phút trong container api (`legalrag-alert.timer`, hoặc cron
  `*/5 * * * * cd /srv/legalrag && docker compose exec -T api python scripts/alert_check.py`), đọc `usage_events` và bộ
  đếm Redis `metrics:errors:<YYYYMMDDHH>` (API INCR khi trả 5xx):

  | Chỉ số | Mặc định | Biến |
  |---|---|---|
  | Tỷ lệ câu hỏi lỗi trong 15 phút (khi ≥ 20 câu) | > 5% | `ALERT_ERROR_RATE`, `ALERT_MIN_REQUESTS` |
  | p95 độ trễ trả lời | > 15 s | `ALERT_P95_MS` |
  | Lỗi 5xx trong giờ hiện tại | > 50 | `ALERT_ERRORS_PER_HOUR` |
  | Chi phí LLM từ 00:00 (giờ VN) | > 80% `LLM_DAILY_COST_CAP_USD` | `ALERT_COST_USD` |

  Job, thanh toán, ghi trễ, sao lưu (cùng script):

  | Chỉ số | Mặc định | Biến |
  |---|---|---|
  | Job cron (`metrics:jobs` trong Redis) lỗi ở lần chạy cuối hoặc quá hạn | `jobs_billing` 30 phút, `jobs_daily` 26 giờ; chưa từng chạy chỉ báo khi `ENV=prod` | `ALERT_JOBS` (`tên=phút,...`) |
  | Đơn thanh toán `failed` trong cửa sổ | ≥ 3 trong 6 giờ | `ALERT_FAILED_ORDERS`, `ALERT_BILLING_HOURS` |
  | Hóa đơn điện tử `failed` | ≥ 1 | `ALERT_FAILED_INVOICES` |
  | Webhook/IPN thanh toán trả ≥ 400 (bộ đếm `metrics:webhook_errors:<YYYYMMDDHH>`) | ≥ 5 | `ALERT_WEBHOOK_ERRORS` |
  | Stream ghi trễ `wb:events` tồn đọng / thông điệp cũ nhất chờ / `:dead` tăng | > 5000 / > 10 phút / tăng bất kỳ | `ALERT_WB_BACKLOG`, `ALERT_WB_MAX_AGE_MINUTES` |
  | `backups/.last_backup`, `.last_verify_ok` quá cũ (khi đặt `ALERT_BACKUP_DIR`; prod compose mount `./backups` vào `/app/backups`) | > 26 giờ | `ALERT_BACKUP_MAX_AGE_HOURS` |

  Nơi nhận (đặt trong `/srv/legalrag/.env`, container api đọc): Telegram — `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` (tạo bot
  bằng @BotFather, thêm bot vào nhóm trực, lấy chat id qua `getUpdates`); email — `ALERT_EMAIL_TO` (phân cách dấu phẩy), gửi
  qua Resend khi có `RESEND_API_KEY` (người gửi `ALERT_EMAIL_FROM` hoặc `EMAIL_FROM`), ngược lại SMTP (`SMTP_HOST`,
  `SMTP_PORT`=587, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_STARTTLS`=true). Bật cả hai để không phụ thuộc một kênh. Thử:
  `docker compose exec -T api python scripts/alert_check.py --dry-run`.

  Cài timer (cùng thư mục `ops/systemd/`):

  ```
  sudo cp ops/systemd/legalrag-* /etc/systemd/system/ && sudo systemctl daemon-reload
  sudo systemctl enable --now legalrag-alert.timer legalrag-jobs-billing.timer legalrag-jobs-daily.timer
  ```

  `legalrag-alert.service` coi mã thoát 2 (có cảnh báo, đã gửi) là thành công; `legalrag-jobs@billing` / `@daily` chạy
  `python -m apps.api.jobs <job>` trong container api (thay cho crontab ở mục 13.3).
- Theo dõi thêm hằng tuần: tỷ lệ `no_basis` (từ chối vì thiếu căn cứ), tỷ lệ phản hồi 👎, kết quả `eval` trên golden set —
  trang `/admin/ai` gom sẵn các số này cùng danh sách câu trả lời điểm rerank thấp để đưa vào eval.

## 7. Sự cố nhà cung cấp LLM

1. Lỗi tạm thời (429/5xx/overloaded): SDK tự thử lại (mặc định 2 lần, backoff). Model dự phòng `LLM_FALLBACK_MODEL` dùng
   khi kiểm chứng trích dẫn thất bại; model hỗ trợ được bật server-side fallback khi bị từ chối theo chính sách.
2. Sự cố kéo dài (status.anthropic.com): mục tiêu là API vẫn phục vụ **tra cứu không sinh câu trả lời** — trả về các điều khoản tìm
   được kèm trích dẫn và thông báo "chức năng trả lời tạm gián đoạn"; semantic cache vẫn trả câu đã có. Không chuyển sang
   model/nhà cung cấp chưa được đánh giá bằng `eval` (câu trả lời pháp luật sai nguy hiểm hơn không trả lời).
   *Cần kiểm tra apps/api đã có chế độ "chỉ tra cứu" này chưa; nếu chưa, tạm đặt `LLM_PROVIDER=offline` và thông báo trên trang trạng thái.*
3. Đặt trạng thái trên trang `/status`, ghi sự cố vào nhật ký, sau sự cố xem lại `usage_events` có `status='error'`.
4. Vượt trần chi phí ngày (`LLM_DAILY_COST_CAP_USD`, tính trên tổng chi phí LLM cả hệ thống từ 00:00): cảnh báo ở mức 80%.
   Khi chạm trần, API chặn chế độ dùng thử của khách (`routes/guest.py`, lỗi `guest_unavailable`) và tắt sinh lại bằng model
   dự phòng cho gói không có `fallback_model` (`routes/chat.py` · `allow_fallback`). Trần này không chặn câu hỏi của người
   dùng đã đăng nhập; họ vẫn bị giới hạn bởi hạn mức gói.

## 8. Xoay khóa

- **JWT** (EdDSA, `JWT_KEYS_DIR`, mỗi file `.pem` một khóa, kid = tên file; ký bằng khóa mới nhất, xác minh bằng mọi khóa,
  JWKS công khai ở `/.well-known/jwks.json`). Quy trình 90 ngày/lần hoặc ngay khi nghi lộ:
  1. tạo khóa mới trong thư mục (khởi động api với thư mục rỗng sẽ tự sinh; hoặc
     `openssl genpkey -algorithm ed25519 -out keys/$(date +%Y%m%d)-new.pem`), `chmod 600`;
  2. khởi động lại api (mọi replica cùng volume) → token mới ký bằng khóa mới, token cũ vẫn hợp lệ;
  3. sau ≥ `ACCESS_TOKEN_TTL_SECONDS` (15 phút) xóa khóa cũ và khởi động lại.
  Nếu khóa bị lộ: xóa khóa cũ ngay (mọi access token cũ mất hiệu lực, người dùng tự refresh) và thu hồi mọi phiên nếu cần.
- `ANTHROPIC_API_KEY`, `STRIPE_*`, `RESEND_API_KEY`, `GOOGLE_CLIENT_SECRET`: tạo khóa mới ở trang nhà cung cấp → cập
  nhật `.env` → `docker compose up -d api` → thu hồi khóa cũ. Webhook Stripe: Stripe cho phép hai secret song song trong lúc
  chuyển.
- Mật khẩu Postgres: `ALTER ROLE legal PASSWORD '...'` → cập nhật `.env` → khởi động lại api.
- Khóa SSH deploy, token GHCR: xoay mỗi năm; cập nhật GitHub Environments secrets.

## 9. OWASP API Security Top 10 (2023) — đối chiếu với mã

| Rủi ro | Biện pháp trong hệ thống | Kiểm tra |
|---|---|---|
| API1 Broken Object Level Authorization | Mọi truy vấn dữ liệu người dùng lọc theo `org_id` từ token; **RLS FORCE** trên `conversations`, `messages`, `usage_events`, `api_keys`, `provision_watches`, `rag_traces`, `legal_*` làm lớp chặn thứ hai (`app.org_id` đặt mỗi transaction). Id là UUID ngẫu nhiên. | test truy cập chéo tổ chức trong `tests/api` |
| API2 Broken Authentication | JWT EdDSA 15 phút, chỉ chấp nhận `alg=EdDSA`, kiểm tra `iss/aud/exp`; refresh token xoay vòng, dùng lại token cũ → thu hồi cả phiên; mật khẩu Argon2; TOTP 2FA (bắt buộc cho admin); rate limit đăng nhập. | |
| API3 Broken Object Property Level Authorization | Schema Pydantic riêng cho input/output, không trả `password_hash`, `totp_secret`; không cho client gán `role`, `is_admin`, `plan`. | |
| API4 Unrestricted Resource Consumption | Rate limit theo phút + hạn mức ngày theo gói (Redis), `MAX_QUESTION_CHARS`, `MAX_UPLOAD_MB` (middleware giới hạn body), trần chi phí LLM ngày (`LLM_DAILY_COST_CAP_USD`, mục 7 bước 4), timeout gọi LLM/TEI. | |
| API5 Broken Function Level Authorization | `require_role`, `require_admin` (kèm 2FA), `require_feature` theo entitlement đọc từ DB. | |
| API6 Unrestricted Access to Sensitive Business Flows | Hạn mức theo gói, xác minh email trước khi dùng, chống lạm dụng đăng ký (rate limit theo IP), webhook thanh toán idempotent theo `event_id`. | |
| API7 SSRF | API không tải URL do người dùng cung cấp. Crawler chỉ tải URL trong manifest do quản trị viên duyệt, chỉ `http(s)`, chạy ở job nạp dữ liệu (không trong tiến trình API). | |
| API8 Security Misconfiguration | `COOKIE_SECURE`, cookie `HttpOnly` + `SameSite=Lax`, CORS danh sách trắng, header bảo mật ở web, container chạy user không phải root, không lộ stack trace (lỗi dạng `{"error","message"}`), `.env` ngoài repo. | `make lint`, audit CI |
| API9 Improper Inventory Management | Mọi endpoint có tiền tố `/api/v1`, hợp đồng trong `docs/api.md`; staging tách khóa và dữ liệu với prod; không để môi trường thử nghiệm mở công khai. | |
| API10 Unsafe Consumption of APIs | Kết quả LLM được kiểm chứng trích dẫn trước khi hiển thị; JSON từ LLM parse theo schema; webhook Stripe xác minh chữ ký; OAuth Google xác minh id_token qua JWKS. | |

## 10. Bảo vệ dữ liệu cá nhân — Nghị định 13/2023/NĐ-CP (việc cần làm, **xác nhận với luật sư**)

Danh sách dưới đây là việc cần rà soát, không phải ý kiến pháp lý.

- [ ] Xác định vai trò: bên Kiểm soát và xử lý dữ liệu cá nhân (với tài khoản cá nhân) / bên Xử lý (với dữ liệu tổ chức
      khách hàng tải lên). Ghi vào điều khoản dịch vụ.
- [ ] Thông báo xử lý dữ liệu và **sự đồng ý** rõ ràng, tách riêng từng mục đích (cung cấp dịch vụ, email marketing,
      cải thiện chất lượng bằng hội thoại) — không dùng ô đánh dấu sẵn; lưu bằng chứng đồng ý.
- [ ] Phân loại dữ liệu: câu hỏi pháp lý có thể chứa **dữ liệu nhạy cảm** (sức khỏe, tình trạng hôn nhân, tiền án, tài
      chính...). Cảnh báo người dùng không nhập thông tin định danh; cân nhắc tự che PII trước khi gửi LLM.
- [ ] Hồ sơ **đánh giá tác động xử lý dữ liệu cá nhân** (DPIA) — lưu tại doanh nghiệp, gửi Bộ Công an (A05) trong 60 ngày
      kể từ khi xử lý.
- [ ] **Chuyển dữ liệu ra nước ngoài** (LLM, Sentry, Resend, Stripe, hosting nước ngoài): hồ sơ đánh giá tác động chuyển dữ
      liệu ra nước ngoài, gửi A05; ghi rõ trong chính sách quyền riêng tư; ký DPA với từng nhà cung cấp.
- [ ] Quyền của chủ thể dữ liệu: xem, sửa, **xóa tài khoản và dữ liệu**, rút lại đồng ý, xuất dữ liệu — có chức năng
      trong trang tài khoản; quy trình phản hồi trong thời hạn luật định (72 giờ với yêu cầu rút đồng ý / xóa — xác nhận).
- [ ] Thời hạn lưu trữ: theo `history_days` của gói; xóa định kỳ hội thoại hết hạn; log ứng dụng ≤ 90 ngày; bản sao lưu
      30 ngày.
- [ ] **Thông báo vi phạm** dữ liệu cá nhân cho A05 trong 72 giờ; quy trình nội bộ và mẫu thông báo.
- [ ] Chỉ định bộ phận/nhân sự bảo vệ dữ liệu cá nhân; đào tạo người có quyền truy cập trang admin.
- [ ] Biện pháp kỹ thuật: mã hóa đường truyền (TLS), mã hóa bản sao lưu, RLS, nhật ký truy cập admin (`audit_log`), che
      PII trong log, phân quyền tối thiểu.
- [ ] Trẻ em: không phục vụ người dưới 16 tuổi nếu không có đồng ý của cha mẹ/người giám hộ (điều khoản + xác nhận tuổi).
- [ ] Rà soát thêm Luật Bảo vệ dữ liệu cá nhân 2025 (hiệu lực 01/01/2026) và văn bản hướng dẫn thay thế/bổ sung NĐ 13.

## 11. Email: SPF, DKIM, DMARC

Gửi qua Resend (hoặc dịch vụ tương đương) bằng tên miền riêng, ví dụ `mail.example.vn`:

- **SPF**: bản ghi TXT cho tên miền gửi, ví dụ `v=spf1 include:amazonses.com ~all` (dùng đúng giá trị nhà cung cấp đưa).
  Mỗi tên miền chỉ một bản ghi SPF; tổng số lookup ≤ 10.
- **DKIM**: thêm các bản ghi CNAME/TXT nhà cung cấp sinh ra (`resend._domainkey...`), chờ trạng thái "verified".
- **DMARC**: `_dmarc.example.vn TXT "v=DMARC1; p=none; rua=mailto:dmarc@example.vn"` trong 2–4 tuần đầu để đọc báo cáo,
  sau đó nâng lên `p=quarantine` rồi `p=reject`.
- `EMAIL_FROM` phải thuộc tên miền đã xác minh. Dùng tên miền phụ cho email giao dịch để tách uy tín với email marketing.
- Kiểm tra bằng mail-tester.com và header `Authentication-Results` (spf=pass, dkim=pass, dmarc=pass).
- Staging dùng tên miền phụ khác hoặc chế độ `console` để không gửi nhầm cho người dùng thật.

## 12. Giới hạn tốc độ, dùng thử, ghi trễ và cache

**IP client.** API chỉ đọc `X-Forwarded-For` khi kết nối đến từ `TRUSTED_PROXIES` (mặc định loopback + mạng nội bộ:
reverse proxy và web Next.js trong mạng docker), đọc từ phải sang trái và bỏ qua các hop tin cậy. Uvicorn **không** bật
`--proxy-headers` (tin mọi nguồn sẽ cho phép giả IP). Thêm CIDR của load balancer nếu nó nằm ngoài mạng nội bộ.
IPv6 tính theo dải /64.

**Giới hạn theo IP** (token bucket Redis, `rl:ip:<nhóm>:<ip>`; nhân với `IP_RATE_LIMIT_SCALE`, production = 1):

| Nhóm | Endpoint | Mặc định | Biến |
|---|---|---|---|
| auth | login, refresh, logout, verify-email, resend, forgot/reset, challenge, Google start/callback | 20/phút | `RL_AUTH_PER_MIN` |
| register | POST /auth/register | 10/giờ (+ 30/giờ mỗi tên miền email, trừ Gmail/Outlook/...) | `RL_REGISTER_PER_HOUR`, `RL_REGISTER_DOMAIN_PER_HOUR`, `REGISTER_DOMAIN_EXEMPT` |
| public | GET /plans, /share/*, /corpus/*, /.well-known/* | 120/phút | `RL_PUBLIC_PER_MIN` |
| sales | /sales/* | 5/phút (+ `SALES_LEADS_PER_HOUR`) | `RL_SALES_PER_MIN` |
| guest | /guest/* | 30/phút | `RL_GUEST_PER_MIN` |
| anon | request không token còn lại | 60/phút | `RL_ANON_PER_MIN` |
| authed | request có token (trần thô) | 600/phút | `RL_AUTHED_IP_PER_MIN` |
| SSE | luồng trả lời đồng thời mỗi IP | 4 | `SSE_MAX_CONCURRENT_PER_IP` |

Hỏi đáp của người dùng đăng nhập vẫn theo bucket người dùng/tổ chức/API key của gói (`rate_per_minute`); câu trả lời
dùng model dự phòng trừ thêm `FALLBACK_COST_WEIGHT - 1` lượt (mặc định 5 lượt/câu). Đăng nhập sai vẫn khóa theo
tài khoản/IP như trước.

**Redis lỗi:** giới hạn tốc độ không chặn cả trang mà chuyển sang bucket trong tiến trình (giới hạn theo từng replica),
log cảnh báo tối đa 30 giây/lần và tăng `counters.ratelimit_redis_fallback` trong `/readyz`. Cảnh báo khi bộ đếm này tăng.

**Chống bot khi đăng ký:** thử thách ký HMAC (`GET /auth/challenge`, dùng một lần, tuổi từ
`REGISTER_CHALLENGE_MIN_SECONDS` tới `REGISTER_CHALLENGE_MAX_SECONDS`) + trường bẫy `website`. Không dùng captcha ngoài.
Bí mật ký: `APP_SECRET` hoặc dẫn xuất từ khóa JWT (xoay khóa JWT: token cũ vẫn xác minh được tới khi gỡ khóa cũ).

**Dùng thử và tài khoản chưa xác minh — không ghi Postgres:**
- Khách: `POST /guest/session` cấp token ký HMAC; `GUEST_QUESTIONS_PER_DAY` (mặc định 3) câu/ngày theo cả IP và token.
- Khách và tài khoản chưa xác minh: hội thoại/tin nhắn/usage ở Redis `eph:<g|u>:<id>:*`, TTL `EPHEMERAL_TTL_SECONDS`
  (24 giờ), tối đa `EPHEMERAL_MAX_CONVERSATIONS` hội thoại × `EPHEMERAL_MAX_MESSAGES` tin nhắn × `EPHEMERAL_MAX_BYTES`.
- Xác minh email / khách đăng ký-đăng nhập kèm token: chuyển vào Postgres trong một transaction (ON CONFLICT DO NOTHING,
  giữ id), xóa khóa Redis sau khi commit; lỡ hỏng giữa chừng thì request kế tiếp chuyển lại.
- Redis mất dữ liệu = mất hội thoại tạm (đã báo người dùng: lưu 24 giờ). Tắt: `UNVERIFIED_EPHEMERAL=false`, `GUEST_ENABLED=false`.

**Ghi trễ (write-behind):** `usage_events`, nhật ký đăng nhập, `api_keys.last_used_at` và sự kiện ẩn danh của trang
công khai (`web_events`, migration 007, xóa sau `WEB_EVENT_RETENTION_DAYS` = 180 ngày) đi qua Redis stream
`WRITE_BEHIND_STREAM` (consumer group `writers`), mỗi replica một worker gom lô tối đa `WRITE_BEHIND_BATCH` thông điệp /
`WRITE_BEHIND_INTERVAL_MS`. Ít nhất một lần + khóa `idem_key` (migration 006) nên không trùng. Worker chết: thông điệp
pending được replica khác nhận lại sau `WRITE_BEHIND_RECLAIM_MS`. Thông điệp hỏng -> `<stream>:dead` (xem bằng
`XRANGE wb:events:dead - +`). Redis lỗi khi ghi -> INSERT thẳng. Hạn mức ngày đọc bộ đếm Redis nên không phụ thuộc độ trễ
này; nếu Redis mất dữ liệu, bộ đếm dựng lại từ `usage_events` (thiếu tối đa phần chưa flush, vài giây).
Theo dõi: `XLEN wb:events` (nên gần 0), `XPENDING wb:events writers`, `counters.writebehind_dead`.

**Cache đọc công khai:** LRU trong tiến trình (`CACHE_LOCAL_MAX` mục) + Redis `cache:<ns>:<key>` (`CACHE_TTL_SECONDS`)
cho bảng gói, trang chia sẻ, metadata corpus. Huỷ chủ động: đổi tên/tắt chia sẻ/xóa/có tin nhắn mới (share), đổi bảng
gói (`EntitlementService.invalidate()`), nạp lại corpus; phát `cache:invalidate` để mọi replica xóa bản trong tiến trình.
Xóa tay: `redis-cli --scan --pattern 'cache:*' | xargs redis-cli del`.

**Trang chủ và SEO:** web đọc `SITE_URL` (compose lấy từ `WEB_URL`) cho canonical, hreflang (`/` tiếng Việt, `/en`
tiếng Anh qua `src/proxy.ts`), Open Graph (`/og?lang=vi|en`), `sitemap.xml`, `robots.txt`. Đo lường chỉ gồm
`POST /api/v1/events` tự vận hành (không bên thứ ba, không cookie; trình duyệt bật Do Not Track/GPC thì không gửi).
Xem nhanh phễu: `SELECT name, count(*) FROM web_events WHERE created_at > now() - interval '7 days' GROUP BY 1`.

## 13. Thanh toán Việt Nam & hóa đơn điện tử

Stripe không nhận merchant Việt Nam, nên khách trong nước trả trước theo kỳ 1/3/12 tháng qua **PayOS** (VietQR, chính)
hoặc **VNPay** (thẻ ATM/tài khoản/VNPAY-QR); Stripe chỉ còn cho thẻ quốc tế tự gia hạn. Mã nguồn:
`apps/api/billing/{gateways,payos,vnpay,orders,prepaid,einvoice,mst}.py`, route `apps/api/routes/billing_vn.py`,
migration `008_vn_billing.sql`. Giá theo kỳ ở bảng `plan_periods` (VND, đã gồm thuế nếu có) — sửa trong DB.

### 13.1 Tài liệu chính thức đã dùng

| | Tài liệu |
|---|---|
| PayOS API (tạo/lấy/hủy link, webhook, confirm-webhook) | https://payos.vn/docs/api/ |
| PayOS kiểm tra chữ ký | https://payos.vn/docs/tich-hop-webhook/kiem-tra-du-lieu-voi-signature/ |
| VNPay PAY (URL thanh toán, IPN, Return URL, mã lỗi) | https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html |
| VNPay querydr / refund | https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr&refund.html |
| SePay eInvoice API v1 | https://developer.sepay.vn/vi/einvoice-api/v1/tong-quan |

Test `tests/test_billing_vn_unit.py` kiểm tra chữ ký webhook mẫu của PayOS (khớp từng byte) và chuỗi dữ liệu ký của
URL/IPN mẫu VNPay.

### 13.2 Lấy thông tin sandbox

- **PayOS**: đăng ký tại https://my.payos.vn, tạo *Kênh thanh toán* liên kết tài khoản ngân hàng (có thể dùng tài khoản
  cá nhân để thử) -> lấy `Client ID`, `Api Key`, `Checksum Key` -> `PAYOS_CLIENT_ID`, `PAYOS_API_KEY`,
  `PAYOS_CHECKSUM_KEY`. PayOS không có sandbox riêng: thử bằng giao dịch nhỏ (2.000 đ) rồi hoàn tay.
  Khai báo webhook: trong my.payos.vn hoặc gọi `POST https://api-merchant.payos.vn/confirm-webhook`
  `{"webhookUrl": "https://<api>/api/v1/billing/webhook/payos"}` — PayOS gửi payload mẫu (orderCode 123), API trả 200
  `ignored`.
- **VNPay**: đăng ký sandbox tại https://pay.vnpaytest.vn/dev-registration -> email chứa `vnp_TmnCode`, `vnp_HashSecret`
  -> `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`; `VNPAY_URL`, `VNPAY_API_URL` mặc định là URL sandbox. Gửi VNPay IPN URL
  `https://<api>/api/v1/billing/ipn/vnpay` (bắt buộc HTTPS). Thẻ test: trang "Demo / Danh sách ngân hàng" của sandbox
  (ngân hàng NCB).
- **SePay eInvoice**: tài khoản my.sepay.vn, bật eInvoice, lấy `client_id`/`client_secret`
  (`SEPAY_EINVOICE_CLIENT_ID`/`SECRET`); `GET /v1/provider-accounts` để lấy `SEPAY_EINVOICE_PROVIDER_ACCOUNT_ID`.
  `SEPAY_EINVOICE_URL` mặc định là sandbox `https://einvoice-api-sandbox.sepay.vn`. Mẫu số/ký hiệu để trống để lấy từ
  API theo năm hiện tại (ký hiệu chứa `C{YY}`, đổi mỗi năm).
- Dev/CI không cần gì: `BILLING_PROVIDER=mock` + khóa trống -> cổng giả lập (trang QR có nút "Giả lập đã thanh toán"),
  `EINVOICE_PROVIDER=mock` -> hóa đơn thử nghiệm (PDF ghi rõ "không có giá trị pháp lý").
- Production (`ENV=prod`): API và job từ chối khởi động nếu `BILLING_PROVIDER=mock` hoặc `EINVOICE_PROVIDER=mock`, kể cả khi
  đã cấu hình khóa thật. Đặt `BILLING_PROVIDER=stripe` (để trống khóa Stripe và mã giá nếu chưa hỗ trợ thẻ quốc tế),
  và `EINVOICE_PROVIDER=sepay` hoặc `none` nếu tạm tắt phát hành hóa đơn. Các cổng PayOS/VNPay vẫn hoạt động khi có
  đủ khóa tương ứng. Cấu hình các biến trong `.env` trước khi chạy compose production.

### 13.3 Cron

```
*/5 * * * * cd /srv/legalrag && docker compose exec -T api python -m apps.api.jobs billing   # đối soát + hóa đơn
10 1 * * *  cd /srv/legalrag && docker compose exec -T api python -m apps.api.jobs daily     # nhắc gia hạn, hết hạn
```

- `billing`: đơn còn chờ > 1 phút (chưa hỏi trong 2 phút) -> hỏi cổng; `PAID` khớp số tiền -> kích hoạt; hết hạn/hủy ->
  đóng đơn; chờ quá `PAYMENT_EXPIRE_AFTER_MINUTES` sau hạn -> `expired`. Rồi phát hành hóa đơn đến hạn (lease 5 phút,
  backoff mũ, tối đa `EINVOICE_MAX_ATTEMPTS`).
- `daily`: email D-7 / D-1 / khi hết hạn (mỗi mốc một lần — bảng `subscription_reminders`), `active` hết kỳ -> `past_due`,
  quá `grace_until` -> Free (không xóa dữ liệu).
- Job `jobs_billing` ghi `job_last_success_timestamp_seconds` như `jobs_daily`; `alert_check.py` báo khi quá 30 phút
  hoặc lần chạy cuối lỗi (mục 6.2). Có thể dùng `ops/systemd/legalrag-jobs-*.timer` thay crontab trên.

### 13.4 Bảo mật & sự cố

- Chỉ máy chủ cổng mới kích hoạt gói (webhook/IPN/querydr); Return URL chỉ để hiển thị. Webhook/IPN có bucket giới hạn
  riêng `RL_WEBHOOK_PER_MIN`.
- Sai số tiền: không kích hoạt, ghi `failure_reason = amount_mismatch:<số>` + `audit_log` `payment_amount_mismatch`
  -> xử lý tay (hoàn phần thừa/thiếu, hoặc ghi nhận rồi đặt gói thủ công ở /admin).
- Khách chuyển khoản sau khi đơn hết hạn: tiền về vẫn được ghi nhận (đơn `expired` -> `paid`).
- Hoàn tiền: thực hiện trên my.payos.vn / cổng VNPay (hoặc chuyển khoản), rồi ghi nhận ở **/admin/payments** (đơn
  `refunded` khi hoàn đủ, tùy chọn hạ về Free). API refund của VNPay chưa gọi tự động.
- Hóa đơn `failed`: đọc `last_error`; lỗi tài khoản (`QUOTA_HAS_BEEN_USERD_UP`, `BILLING_IS_UNPAID`,
  `REGISTRATION_NOT_TAX_APPROVED`) sửa trên my.sepay.vn rồi bấm "Phát hành lại". Thông báo "chưa xác nhận được kết
  quả phát hành" -> **không** phát hành lại, liên hệ SePay (tránh xuất trùng). Gửi lại cùng `reference_code`
  (`HL<order_code>`) không tạo hóa đơn thứ hai (409 -> tra cứu).

### 13.5 Checklist go-live (cần tài khoản merchant thật)

- [ ] Doanh nghiệp đã đăng ký kinh doanh; tài khoản ngân hàng doanh nghiệp liên kết PayOS (chuyển kênh sang tài khoản
      doanh nghiệp); hợp đồng VNPay ký xong, nhận `vnp_TmnCode`/`vnp_HashSecret` production, đổi `VNPAY_URL` và
      `VNPAY_API_URL` sang URL production VNPay cung cấp khi bàn giao.
- [ ] Webhook PayOS và IPN VNPay trỏ tới domain production (HTTPS); kiểm thử đủ kịch bản VNPay yêu cầu trước khi
      nghiệm thu (thành công, hủy, sai số tiền, sai chữ ký, gọi lại).
- [ ] Đăng ký sử dụng hóa đơn điện tử với CQT (mẫu 01/ĐKTĐ-HĐĐT) qua nhà cung cấp; SePay eInvoice production:
      `SEPAY_EINVOICE_URL=https://einvoice-api.sepay.vn`, khóa production, `provider_account_id` đã được CQT duyệt.
- [ ] **Kế toán/tư vấn thuế xác nhận `EINVOICE_VAT_RATE`**: mặc định `KCT` theo Điều 5 Luật Thuế GTGT 48/2024/QH15
      ("sản phẩm phần mềm, dịch vụ phần mềm" không chịu thuế) — cần xác nhận dịch vụ có thuộc nhóm này; nếu không,
      đặt `10` (Điều 9). Giá `plan_periods` là giá cuối gồm thuế.
- [ ] Nội dung hóa đơn (`einvoice.itemName`), điều khoản hoàn tiền trong /terms, thông tin người bán trên hóa đơn.
- [ ] Cron `billing` và `daily` chạy, cảnh báo job; `EMAIL_PROVIDER=resend` (email hóa đơn và nhắc gia hạn).
- [ ] Đặt `BILLING_PROVIDER=stripe` và `EINVOICE_PROVIDER=sepay` để tắt mọi đường giả lập trên production.
