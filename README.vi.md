# LexCite — Hỏi đáp pháp luật Việt Nam có dẫn nguồn

[English](README.md) · **Tiếng Việt**

Hệ thống RAG trả lời câu hỏi pháp luật Việt Nam, **dẫn nguồn đến Điều, Khoản, Điểm**, **chỉ dùng quy định còn hiệu lực tại ngày áp dụng**, và **từ chối khi không có căn cứ** thay vì đoán. Đóng gói thành SaaS đa tổ chức: đăng nhập JWT, quản lý phiên, gói và hạn mức, thanh toán, trang quản trị.

> Độ chính xác của RAG pháp luật đến chủ yếu từ **giữ đúng cấu trúc văn bản** và **biết điều khoản nào còn hiệu lực**, không phải từ model lớn. Vì vậy hệ thống dồn công sức vào khâu nạp dữ liệu và truy xuất; khâu sinh câu trả lời dùng model nhỏ.

| Hỏi đáp, bảng nguồn và tô sáng khoản được trích | Bảng giá | Quản trị |
|---|---|---|
| ![Hỏi đáp có dẫn nguồn](docs/screenshots/chat.png) | ![Bảng giá](docs/screenshots/pricing.png) | ![Bảng điều khiển quản trị](docs/screenshots/admin.png) |

## Kiến trúc

```
Nạp dữ liệu (theo lô)
 vbpl.vn HTML / PDF ─► html_to_text / OCR ─► parser Chương›Mục›Điều›Khoản›Điểm
      ├► chunk small-to-big + hiệu lực ─────────────────────► Postgres: nội dung, pgvector, FTS
      └► trích cạnh graph (regex + LLM nhỏ theo batch) ─────► Neo4j: Văn bản, Điều, Khoản, phiên bản và cạnh pháp lý

Mỗi câu hỏi
 Next.js ─► FastAPI: JWT ─► gói/quyền ─► rate limit + hạn mức (Redis) ─► lõi RAG ─► ghi usage_events
                                                                          │
   1 hiểu câu hỏi (LLM nhỏ, JSON) ─► 2 tra đích danh ─► 3 BM25 + vector ─► RRF ─► 4 mở rộng 1 bước bằng graph (Neo4j)
   ─► 5 rerank cross-encoder ─► 6 đủ căn cứ? ─► 7 sinh câu trả lời (stream SSE) ─► 8 kiểm chứng trích dẫn
```

| Thành phần | Chỗ trong code |
|---|---|
| Parser cấu trúc bằng regex (không LLM), id ổn định `45/2019/QH14:D35:K1:a` | `core/ingest/parse_structure.py` |
| Chunk theo Khoản, đưa cả Điều vào model, breadcrumb trước khi embed | `core/ingest/chunk.py` |
| Chuẩn hóa tiếng Việt (NFC, "hoà"→"hòa", giữ số hiệu/số tiền) | `core/text/normalize.py` |
| Graph: SUA_DOI_BO_SUNG, THAY_THE, BAI_BO, HUONG_DAN, DAN_CHIEU, DINH_NGHIA | `core/graph/extract_edges.py` |
| Phiên bản theo hiệu lực `[valid_from, valid_to)`, nội dung sau sửa đổi | `core/graph/validity.py` |
| Knowledge graph trên Neo4j: nạp tăng dần, mở rộng, lịch sử sửa đổi | `core/store/neo4j_graph.py` |
| Hybrid search, RRF, rerank, tra đích danh | `core/retrieval/` |
| Kiểm chứng trích dẫn: [n] có thật, trích dẫn khớp nguyên văn, reranker chấm độ hỗ trợ | `core/generation/verify_citations.py` |
| Hội thoại: viết lại câu hỏi, bộ nhớ phiên, hỏi lại, gợi ý câu tiếp | `core/conversation/` |
| Luồng 8 bước | `core/pipeline.py` |
| API SaaS | `apps/api/` — hợp đồng API: `docs/api.md` |
| Giao diện | `apps/web/` (Next.js) |
| Bộ đánh giá | `eval/` |
| Vận hành | `docs/operations.md`, `docker-compose.yml`, `Makefile`, `.github/workflows/` |

### Quyết định thiết kế đáng chú ý

- **Cấu trúc trước, ngữ nghĩa sau.** Văn bản luật đã có sẵn cấu trúc nên chunk theo Khoản bằng regex; semantic chunking chỉ dùng cho tài liệu không cấu trúc (công văn, tài liệu người dùng tải lên).
- **Hiệu lực là dữ liệu, không phải prompt.** Mỗi chunk có khoảng hiệu lực. Khi Khoản bị sửa, phiên bản cũ đóng lại và phiên bản mới mở ra; toàn văn Điều đưa vào model được **ghép lại từ các khoản còn hiệu lực tại ngày hỏi**, nên model không bao giờ thấy nội dung đã hết hiệu lực. Hỏi về mốc quá khứ ("năm 2020") cũng ra đúng phiên bản lúc đó.
- **Graph pháp lý nằm ở Neo4j, không dùng GraphRAG tóm tắt cộng đồng.** Corpus 111 văn bản có 18.455 cạnh pháp lý và 21 cạnh chờ duyệt. Mỗi câu hỏi chạy một truy vấn Cypher mở rộng 1 bước từ các khoản tìm được (đo trên laptop: p50 1,6 ms, p95 4,5 ms). Postgres giữ nội dung, embedding và quyết định duyệt cạnh của quản trị viên.
- **Thêm văn bản không phải nạp lại cả graph.** Chỉ văn bản có phần graph thay đổi mới được ghi lại (nạp lần đầu khoảng 18 giây, nạp lại khi không đổi 0,4 giây). Dẫn chiếu tới văn bản chưa có được giữ thành nút chờ và tự nối khi văn bản đó được thêm. Graph dựng lại được hoàn toàn từ corpus nên không cần sao lưu.
- **Rẻ ở đâu làm ở đó.** Regex cho phần làm được bằng quy tắc; LLM nhỏ cho hiểu câu hỏi và viết câu trả lời; model lớn hơn chỉ khi kiểm chứng trích dẫn thất bại nhiều. Reranker được dùng lại cho bước kiểm chứng, không tốn thêm lệnh gọi LLM.
- **Lõi RAG không biết gì về gói hay thanh toán**: toàn bộ xác thực, hạn mức, thanh toán là middleware trong `apps/api`.
- **Tự làm xác thực** (PyJWT EdDSA + JWKS, refresh token xoay vòng, argon2id, TOTP) để thể hiện hiểu cơ chế. Sản phẩm thật nên cân nhắc dịch vụ có sẵn (Keycloak, Auth0, Clerk, Supabase Auth).

## Chạy thử

Yêu cầu: Docker, Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 20+.

```bash
cp .env.example .env            # mặc định: LLM offline, embedding/rerank giả lập, thanh toán mock
make ingest                     # nạp corpus demo -> data/corpus.json
docker compose up --build       # postgres, redis, neo4j, api :8000, web :3000
# mở http://localhost:3000
```

**Dùng AI thật trên luật thật:** đặt `LLM_PROVIDER=openai` + `OPENAI_API_KEY` (hoặc `LLM_PROVIDER=anthropic` + `ANTHROPIC_API_KEY`) trong `.env`, rồi:

```bash
uv venv -p 3.12 && uv pip install -e .
make corpus-real                # tải 111 văn bản từ vbpl.vn và dựng corpus (~10 phút)
make up-real                    # chạy stack với corpus thật -> http://localhost:3000
```

Chi phí đo trên máy: khoảng $0,007 đến $0,014 mỗi câu hỏi qua hai lần đo (gpt-5.4-mini, kể cả lần gọi lại bằng gpt-5.5). Chế độ không key (`LLM_PROVIDER=offline`) không gọi AI: chỉ trích nguyên văn khoản tìm được.

Kiểm thử E2E (Playwright, trình duyệt thật trên stack compose: đăng ký, hỏi đáp + nguồn, giới hạn tốc độ, nâng cấp mock,
xuất PDF, 2FA, quên mật khẩu, chia sẻ, quản trị, mời thành viên, tài liệu riêng, ngày áp dụng):

```bash
make e2e                        # docker compose up --build --wait rồi chạy e2e/ (E2E_BASE_URL mặc định http://localhost:3000)
cd e2e && npm run screenshots   # chụp lại docs/screenshots/*.png (1440x900)
```

Dev không dùng Docker cho app:

```bash
uv venv -p 3.12 && uv pip install -e ".[dev]"
make dev                        # postgres + redis + neo4j trong Docker, api --reload, web dev
make test                       # pytest (test API/DB tự bỏ qua nếu không có Postgres)
make eval                       # bộ đánh giá offline
make graph-quality              # kiểm tra graph bằng Cypher trên Neo4j đang chạy
```

Dùng model thật:

- **LLM**: đặt `LLM_PROVIDER=anthropic` và cấp thông tin xác thực cho Anthropic SDK (biến `ANTHROPIC_API_KEY` trên server/CI; trên máy cá nhân có thể dùng `ant auth login`). Mặc định model nhỏ là `claude-haiku-5-5`, dự phòng là `claude-sonnet-5-5` (bật server-side fallback khi bị từ chối theo chính sách). Đổi qua `LLM_SMALL_MODEL`, `LLM_FALLBACK_MODEL`.
- **OpenAI**: đặt `LLM_PROVIDER=openai` và `OPENAI_API_KEY` (`core/llm_openai.py`, cùng interface với bản Anthropic). Model qua `OPENAI_SMALL_MODEL`, `OPENAI_FALLBACK_MODEL`; muốn ghi chi phí cho model ngoài bảng giá mặc định thì đặt `LLM_PRICES_JSON`.
- **Embedding / reranker tự host**: `docker compose --profile models up` chạy Text Embeddings Inference với `BAAI/bge-m3` và `BAAI/bge-reranker-v2-m3`, rồi đặt `EMBEDDER=tei`, `RERANKER=tei`.

Không có API key vẫn chạy được trọn luồng: `LLM_PROVIDER=offline` trả lời bằng cách trích nguyên văn khoản tìm được kèm [n] (chỉ để demo giao diện và luồng).

## Dữ liệu

Corpus demo trong `tests/fixtures/` gồm **đoạn trích rút gọn** Bộ luật Lao động 2019 (dùng để test parser, có thể không khớp từng chữ với bản gốc) và **ba văn bản giả lập** "Luật Mẫu thử nghiệm" (số hiệu năm 2090+, rõ ràng không có thật) để test sửa đổi, bãi bỏ, hướng dẫn và hiệu lực. **Không dùng corpus demo để trả lời câu hỏi thật.**

**Corpus thật** (`data/manifest.real.jsonl`, 88 văn bản thuộc 16 lĩnh vực: lao động, BHXH, việc làm, doanh nghiệp, quản lý thuế + hóa đơn, thuế GTGT/TNDN/TNCN, dân sự, hôn nhân và gia đình, đất đai, nhà ở, kinh doanh BĐS, người tiêu dùng, dữ liệu cá nhân, giao thông; 87 văn bản có toàn văn, 25.933 chunk): `python -m core.ingest.crawl --manifest data/manifest.real.jsonl` tải về `data/raw/` (tôn trọng robots.txt, giãn cách 3 giây), rồi `python -m core.ingest.cli --manifest data/manifest.real.jsonl --out data/corpus.real.json`. Nguồn, quan hệ sửa đổi/thay thế và tình trạng hiệu lực đến 18/12/2026 ghi trong `docs/data_sources.md`; metadata do AI tra cứu từ trang chính thức, **cần người có chuyên môn kiểm lại** trước khi dùng thật (ba văn bản đang đánh dấu `unverified`). Workflow `corpus-update.yml` kiểm tra hiệu lực trên vbpl.vn mỗi ngày và mở PR khi có thay đổi (không tự merge).

Để thêm văn bản: thêm dòng vào `data/manifest.jsonl` (đường dẫn file HTML/PDF hoặc `fetch_url`, tên, lĩnh vực, bí danh, link gốc) rồi `make ingest`. Nguồn khuyến nghị: Cơ sở dữ liệu quốc gia về văn bản pháp luật (vbpl.vn) và Công báo. **Đọc điều khoản sử dụng trước khi thu thập tự động**; các trang tổng hợp luật thương mại thường cấm crawl.

## Đánh giá

`make eval` chạy bộ câu hỏi trong `eval/datasets/` và ghi `eval/results/latest.md`. Mỗi lần đổi prompt, model hoặc cách chunk, CI chạy `make eval-gate` và chặn merge nếu chỉ số chính tụt dưới `eval/thresholds.json`.

| Nhóm | Chỉ số |
|---|---|
| Tìm kiếm | Recall@10, MRR, recall nhóm nhiều bước |
| Trích dẫn | Độ chính xác và độ phủ trích dẫn mức điều khoản |
| Câu trả lời | Độ bám nguồn, độ đúng (LLM giám khảo theo `eval/judge_rubric.md`, kiểm lại tay 30 câu) |
| Từ chối | Từ chối đúng / từ chối nhầm, ngưỡng gợi ý theo dữ liệu |
| Hiệu lực | Số chunk hết hiệu lực lọt vào ngữ cảnh — mục tiêu 0 |
| Vận hành | Độ trễ p50/p95, chi phí mỗi câu hỏi |

<!-- EVAL_TABLE_START -->
**Corpus thật hiện tại** (111 văn bản, 32.868 chunk, 18.455 cạnh pháp lý và 21 cạnh chờ duyệt), câu hỏi **nháp** do AI soạn, ngày 25/12/2026. Chi tiết: `eval/results/real_models.md`.

| Bộ câu | Model | Recall@10 | MRR | Chunk hết hiệu lực |
|---|---|---|---|---|
| 134 câu tiếng Việt | bge-m3 + bge-reranker-v2-m3 | **0.966** | **0.859** | 0 |
| 39 câu tiếng Anh | bge-m3 + bge-reranker-v2-m3 | 0.949 | 0.816 | 0 |
| 134 câu tiếng Việt | giả lập offline | 0.853 | 0.647 | 0 |
| 39 câu tiếng Anh | giả lập offline | 0.846 | 0.681 | 0 |

- Từ chối khi thiếu căn cứ (tiếng Việt, model thật): từ chối đúng 0.739, từ chối nhầm 0.022.
- Trên bộ câu này mở rộng theo graph làm Recall@10 giảm nhẹ so với chỉ rerank (0.974 → 0.966).

**So với model không tìm kiếm, API thật** (44 câu có đáp án). Chi tiết và giới hạn: `eval/results/api_benchmark.md`.

| | LexCite | gpt-5.4-mini | gpt-5.5 |
|---|---|---|---|
| Đúng hoàn toàn | **0.818** | 0.455 | 0.568 |
| Mâu thuẫn với điều luật | **0.045** | 0.477 | 0.386 |
| Trích điều không tồn tại hoặc hết hiệu lực | **0** | 0.159 | 0.159 |

Giám khảo là LLM (gpt-5.5), nhãn lấy từ kho của LexCite, hai model kia không có tìm kiếm web. Số đo trước lần sửa graph và bộ lọc lĩnh vực gần nhất. Ở 8 câu tiếng Anh LexCite không hơn.

**Model thật trên corpus cũ** (24 văn bản lao động + thuế TNCN, 4.672 chunk; BAAI/bge-m3 + BAAI/bge-reranker-v2-m3 chạy trên máy; 46 câu nháp + 9 câu ngoài phạm vi; ngày 16/12/2026). Chi tiết: `eval/results/real_models.md`.

| Cấu hình | Recall@10 | MRR | Chunk hết hiệu lực |
|---|---|---|---|
| chỉ BM25 | 0.866 | 0.662 | 0 |
| chỉ vector | 0.967 | 0.800 | 0 |
| BM25 + vector (RRF) | 0.964 | 0.791 | 0 |
| + rerank cross-encoder | **1.000** | **0.854** | 0 |
| + graph, + tra đích danh | 1.000 | 0.854 | 0 |

- Từ chối khi thiếu căn cứ (ngưỡng 0.5): từ chối đúng 0.667, từ chối nhầm 0.000. Khoảng cách giữa hai nhóm hẹp (câu có căn cứ thấp nhất 0.524, câu ngoài phạm vi cao nhất bị từ chối 0.485) — cần bộ câu lớn hơn để đặt ngưỡng chắc chắn.
- Độ trễ trên Apple Silicon (MPS): embed câu hỏi 20 ms, tìm kiếm 4 ms, rerank 30 ứng viên 328 ms p50 / 355 ms p95.
- Thí nghiệm giữ lại: mở rộng từ đời thường → thuật ngữ cho BM25 (BM25 0.801 → 0.866), bỏ cụm thời gian khỏi truy vấn rerank, giảm ứng viên rerank 50 → 30 (cùng chất lượng, nhanh hơn ~40%). Thí nghiệm bị loại: tăng trọng số tiêu đề Điều, giảm trọng số BM25 trong RRF, rút ngắn văn bản rerank.

**Giới hạn của các con số:** bộ câu hỏi còn nhỏ, do AI soạn và chưa được người có chuyên môn rà soát.

Corpus demo (`data/corpus.json`, dùng cho CI và `make eval-gate`) nhỏ nên chỉ số gần như tuyệt đối; nó chỉ để chặn hồi quy.
<!-- EVAL_TABLE_END -->

**Việc cần làm tiếp:** rà soát và mở rộng bộ câu lên ~200 (150 có đáp án, 20 nhiều bước, 20 không có căn cứ, 10 hội thoại), đo lại phần câu trả lời bằng `eval.compare_api` trên bản mới, kiểm tay 50 cạnh graph ngẫu nhiên và ghi độ chính xác vào đây.

## Chi phí

Mỗi câu hỏi ghi token vào/ra, model và chi phí vào `usage_events` (xem trang quản trị). Với model nhỏ, một câu hỏi điển hình gồm 1 lệnh gọi hiểu câu hỏi + 1 lệnh gọi trả lời (~6 Điều ngữ cảnh). Con số thật: _chưa đo — điền sau khi chạy `make eval` với `--generate`_.

## Giấy phép

[AGPL-3.0](LICENSE): được dùng, đọc và sửa mã tự do; nếu chạy bản đã sửa thành dịch vụ qua mạng thì phải công khai mã nguồn của bản sửa theo cùng giấy phép.

## Lưu ý pháp lý

Câu trả lời là **thông tin tham khảo, không thay thế tư vấn pháp lý**. Điều khoản sử dụng, chính sách quyền riêng tư và quy trình bảo vệ dữ liệu cá nhân (Nghị định 13/2023/NĐ-CP) trong repo là bản nháp, cần người có chuyên môn rà soát trước khi thu tiền thật.
