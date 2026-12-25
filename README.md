<div align="center">

# ⚖️ LexCite

### Ask Vietnamese law. See the exact article.

**An open-source legal RAG that cites the Article, Clause and Point it relies on,<br>checks every citation against the text in force, and refuses when it has no basis.**

[![CI](https://github.com/mrbrownnn/LexCite-legal/actions/workflows/ci.yml/badge.svg)](https://github.com/mrbrownnn/LexCite-legal/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000?logo=nextdotjs)
![Postgres](https://img.shields.io/badge/Postgres-pgvector-4169E1?logo=postgresql&logoColor=white)
![Neo4j](https://img.shields.io/badge/Neo4j-knowledge_graph-4581C3?logo=neo4j&logoColor=white)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)
![Models](https://img.shields.io/badge/LLM-OpenAI_%7C_Claude-16795c)

[English](README.md) · [Tiếng Việt](README.vi.md)

<img src="docs/assets/demo-citations.gif" alt="Clicking a citation scrolls to the source and highlights the exact cited passage" width="860">

<sub>Click a citation → the source opens at the exact clause, highlighted, marked <b>In force</b>.</sub>

</div>

---

## Why this exists

Most "chat with the law" demos fail in the same three ways:

| Naive RAG | LexCite |
|---|---|
| Cites a whole document, or nothing | Cites **Article 35, Clause 1, Point a**, and highlights that passage |
| Mixes repealed and current text | Every chunk has a validity window; the model **never sees expired text** |
| Answers anyway when retrieval is weak | **Refuses** below an evidence threshold, says the corpus has no basis |
| Trusts whatever the LLM wrote | **Verifies every sentence**: the citation exists, quotes match verbatim, numbers and the legal subject match the source |
| Asks "what is the law?" only for today | Answers **as of any date**, e.g. the tax deduction that applied on 1 June 2025 |

The core insight: in legal RAG, accuracy comes from **keeping the document structure** and **knowing which provision is in force**, not from a bigger model. So the effort goes into ingestion, validity and verification; generation uses a small model.

## What it looks like

<table>
<tr>
<td width="50%"><img src="docs/assets/landing.png" alt="Landing page with a real answer linked to highlighted law text"></td>
<td width="50%"><img src="docs/assets/chat-citations.png" alt="Chat answer with cited sources split from related ones"></td>
</tr>
<tr>
<td align="center"><sub>A real answer, each claim linked to the highlighted provision</sub></td>
<td align="center"><sub>Cited sources apart from merely related ones</sub></td>
</tr>
<tr>
<td colspan="2"><img src="docs/assets/chat-point-in-time.png" alt="Answer that uses the deduction amount in force on the date"></td>
</tr>
<tr>
<td colspan="2" align="center"><sub>Amounts in force on the date: the 2025 resolution that set 6.2 million VND, not the superseded figure</sub></td>
</tr>
</table>

## Try it

### 1. Real AI on real laws (recommended)

You need Docker, Python 3.12 with [uv](https://docs.astral.sh/uv/), and an OpenAI or Anthropic API key.

```bash
cp .env.example .env
# edit .env:  LLM_PROVIDER=openai  and  OPENAI_API_KEY=sk-...
#        or:  LLM_PROVIDER=anthropic and ANTHROPIC_API_KEY=...
uv venv -p 3.12 && uv pip install -e .
make corpus-real     # download 111 laws from vbpl.vn and build the corpus (~10 min, polite crawling)
make up-real         # → http://localhost:3000
```

Then ask something like *"How many days' notice must an employee give to quit?"* or *"Mức giảm trừ gia cảnh cho người phụ thuộc là bao nhiêu?"*.

**Cost:** about **$0.007 to $0.014 per question** (two local runs of 43 and 52 questions with `gpt-5.4-mini`, including retries on the larger `gpt-5.5`). Every call is logged with tokens and cost on the admin AI dashboard.

**Better retrieval:** the default embedder and reranker are lightweight stand-ins. For the quality in the numbers below, run `bge-m3` and `bge-reranker-v2-m3` locally with `docker compose --profile models up` and set `EMBEDDER=tei`, `RERANKER=tei`.

### 2. Quick look, no API key

```bash
cp .env.example .env
make ingest                   # small demo corpus
docker compose up --build     # → http://localhost:3000
```

This shows the interface, retrieval, citations and the sources panel. **It does not call an AI model**: answers are the retrieved clauses quoted verbatim with `[n]` markers, and the demo corpus is a small excerpt. Use path 1 to see real answers.

## How it works

```mermaid
flowchart LR
    Q[Question<br/>EN or VI] --> U[Understand<br/>small LLM, JSON]
    U --> L[Direct lookup<br/>'Article 35 Labour Code']
    U --> H[BM25 + vectors<br/>RRF fusion]
    L --> G[1-hop graph expansion<br/>amends · guides · refers]
    H --> G
    K[(Neo4j<br/>legal graph)] -.-> G
    G --> R[Cross-encoder rerank]
    R --> T{Enough<br/>evidence?}
    T -- no --> N[Refuse:<br/>no basis in corpus]
    T -- yes --> A[Generate answer<br/>streamed, cites n]
    A --> V[Verify every sentence<br/>citation · quote · numbers · subject]
    V -- too many failures --> F[Regenerate with<br/>a stronger model]
    V --> O[Answer + sources<br/>Cited / Related]
```

**Ingestion.** A regex parser (no LLM) turns official HTML/PDF into Chapter › Section › Article › Clause › Point with stable IDs like `45/2019/QH14:D35:K1:a`. Chunks are clauses; the model gets the whole article, rebuilt from the clauses in force on the question date.

**Validity is data, not a prompt.** When a clause is amended, the old version gets a `valid_to` and the new one opens as `…@<amending law>`. Superseded text is kept, so "what applied in 2023?" works, but it never leaks into a "today" answer. Resolutions that only *adjust an amount* are linked too, so the newest figure wins.

**Legal knowledge graph.** 18,455 typed legal edges (amends, replaces, repeals, guides, refers to, defines) on the 111-document corpus, plus 21 awaiting human review, live in Neo4j. Each question expands one hop from the retrieved clauses with a Cypher query (p50 1.6 ms, p95 4.5 ms on a laptop); amendment history follows the chain across documents. Postgres keeps the text, the embeddings and the human review decisions.

The graph is derived entirely from the corpus, so it needs no backup, and it grows document by document: only documents whose part of the graph changed are rewritten (first load about 18 s, unchanged reload 0.4 s). A reference to a law that is not loaded yet is kept as a placeholder node and connects by itself once that law is added.

**Citation verifier.** Each sentence is checked against the sources it cites: the `[n]` exists, quoted text matches verbatim, the support score passes at clause or point level, numbers agree (`02` = `2`, `15,5 triệu` = `15.5 million`), and the subject matches (employee vs employer). Failing answers are regenerated by a stronger model; remaining failures are shown, never hidden.

**Bilingual.** Ask in English or Vietnamese. English questions are mapped to Vietnamese legal terms for retrieval; quotes stay in the original Vietnamese so they can be verified.

## Numbers, measured honestly

| What | Result | Notes |
|---|---|---|
| Retrieval Recall@10 | **0.966** | 111-document corpus, 134 Vietnamese questions, bge-m3 + bge-reranker-v2-m3; 0.949 on 39 English ones ([details](eval/results/real_models.md)) |
| Fully correct answers | **82%** | vs 45% for `gpt-5.4-mini` and 57% for `gpt-5.5` without retrieval, 44 questions ([details](eval/results/api_benchmark.md)) |
| Answers contradicting the law | **5%** | vs 48% and 39%, same questions |
| Answers citing a missing or expired article | **0** | vs 16% and 16%, same questions |
| Expired chunks in context | **0** | on every configuration tested |
| Citation false alarms | **0 / 5** | down from 11/15, same 32 answers ([details](eval/results/verify_regression.md)) |
| Prompt-injection attack success | **1.7%** | 58 attacks, 0 false positives on 30 benign questions |
| Graph structural integrity | **0.999** | average of 28 Cypher checks ([details](eval/results/graph_topology.md)) |
| Automated tests | **850+** | pytest + vitest + Playwright e2e, all in CI |

The answer comparison was judged by an LLM (`gpt-5.5`), the reference answers come from LexCite's own corpus, and the plain models had no web search. It predates the latest graph and retrieval fixes. On the 8 English questions LexCite did not beat the plain models.

The evaluation questions were drafted with AI help and have **not yet been reviewed by lawyers**. Treat the numbers as engineering signals, not legal accuracy claims. Known weak spots are listed in the eval reports, e.g. the verifier still misses about half of swapped-subject mutations.

## Corpus

**111 Vietnamese laws, decrees and resolutions** (about 6.5k articles) from the official national database [vbpl.vn](https://vbpl.vn): labour, social insurance, tax, land, housing and real estate, enterprise and investment, commercial, civil and family, consumer protection, personal data, road traffic. Each document records its source URL, amendment relations and validity. A daily workflow checks vbpl.vn for status changes and opens a PR. Criminal law is not covered yet, and the assistant says so instead of guessing.

## It's a full SaaS, not a notebook

- **Auth:** EdDSA JWT + JWKS, rotating refresh tokens, argon2id, TOTP 2FA, email verification
- **Multi-tenant:** organisations, invites, Postgres row-level security, private document uploads
- **Billing:** plans and quotas enforced in Redis, Stripe / VN payment providers, e-invoices
- **Safety:** layered prompt-injection defence (heuristics, spotlighting, canary, output filter), PII masking before LLM calls, daily LLM cost cap
- **Ops:** per-stage tracing, AI quality dashboard (cost by model, latency, verification and fallback rates), Sentry, encrypted off-site backups, systemd timers
- **Product:** streaming answers, conversation memory, share links, PDF/DOCX export, provision-change alerts, public API with keys

## Repository map

| Path | What |
|---|---|
| `core/ingest/` | crawler, structure parser, chunking |
| `core/graph/` | edge extraction, validity versions, expansion |
| `core/store/` | Postgres (text, vectors) and Neo4j (legal graph) |
| `core/retrieval/` | BM25, vectors, RRF, reranking, direct lookup |
| `core/generation/` | prompts, citation verifier |
| `core/pipeline.py` | the end-to-end flow |
| `core/security/` | prompt-injection defences |
| `apps/api/` | FastAPI SaaS ([API contract](docs/api.md)) |
| `apps/web/` | Next.js app and landing page |
| `eval/` | retrieval, generation, refusal, injection and verifier evals |
| `e2e/` | Playwright end-to-end tests |
| `docs/` | [operations](docs/operations.md), [data sources](docs/data_sources.md), [security](docs/security/prompt_injection.md) |

## Develop

```bash
uv venv -p 3.12 && uv pip install -e ".[dev]"
make dev       # postgres + redis + neo4j in Docker, api --reload, web dev server
make test      # pytest
make eval      # offline evaluation
make e2e       # Playwright against the compose stack
make graph-quality   # Cypher checks on the running Neo4j
```

## Roadmap

- [ ] Lawyer-reviewed evaluation set (~200 questions) and answer-level accuracy numbers
- [ ] Health insurance, criminal law and procedure
- [ ] Stronger subject and wrong-source detection in the verifier
- [ ] Split effective dates within one document

Contributions are welcome, especially legal review of the evaluation set and new domains. Open an issue first for larger changes.

## License

[AGPL-3.0](LICENSE). You can use, study and modify the code freely. If you run a modified version as a network service, you must publish your changes under the same license. For a commercial license without these obligations, open an issue.

## Disclaimer

LexCite provides legal **information for reference only**. It is not legal advice, the English wording is an unofficial rendering, and answers have not been reviewed by lawyers. Always check the original text on vbpl.vn.

<div align="center">

**If this helped you understand how to build trustworthy RAG, consider giving it a ⭐**

</div>
