<div align="center">

# Clearance

**Self-hosted RAG for company documents that respects permissions.**

Every answer comes only from documents the asking user may read,<br>
and every claim cites the passage it came from.

[![CI](https://github.com/eduardons1/Clearance/actions/workflows/ci.yml/badge.svg)](https://github.com/eduardons1/Clearance/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
![Status](https://img.shields.io/badge/status-M0%20prototype-orange)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/next.js-16-000000?logo=nextdotjs)
![PostgreSQL](https://img.shields.io/badge/postgres-17%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)

[Scope](#scope) · [Quick start](#quick-start) · [Screenshots](#screenshots) · [How it works](#how-it-works) · [Installation](#installation) · [Configuration](#configuration) · [Security](#security) · [Design decisions](#design-decisions) · [Roadmap](#roadmap)

</div>

---

Companies want to ask questions over their internal documents (policies, contracts, reports,
technical docs), but most internal RAG projects stall before production, for four reasons:

| Pain | What goes wrong | How Clearance answers it |
|------|-----------------|--------------------------|
| **Permission leakage** | The assistant answers an intern from an HR or board document, and security blocks the rollout | Permissions are filtered inside the SQL query that ranks passages: content a user cannot read never reaches the model, the answer or the citations. Eleven leak scenarios run in CI |
| **Untrustworthy answers** | No verifiable sources; the model invents an answer when no document covers the question | Every claim cites a passage, checked against what was retrieved for that user. Nothing relevant means "not found", without calling the model |
| **Stale knowledge** | Three versions of a policy exist and the assistant cites the old one; deleted documents keep leaking | Deleting a document removes its passages at once, and old citations show "document removed". When passages conflict, the answer says so and cites both |
| **No measurement** | Nobody knows whether a change made answers better or worse | The evaluation suite arrives in M1, with retrieval and faithfulness metrics published in this README |

Clearance runs on your machine by default (local LLM and local embeddings through Ollama), and
Claude, OpenAI, OpenRouter or any OpenAI-compatible server are one setting away.

> **M0 prototype.** Identity is a demo user picker, not real sign-in. Do not expose Clearance to
> a network you do not trust. See [M0 shortcuts](#m0-shortcuts).

## Scope

**Goals**
- Access control enforced *inside retrieval*, deny-by-default: a user never gets a passage they
  cannot read into the model's context.
- Every claim resolves to its exact source passage; an explicit "not found" when nothing relevant
  is readable.
- Bring your own LLM: Anthropic, OpenAI, OpenRouter, or local models (Ollama, vLLM, LM Studio).
- Offline by default.
- Office documents: PDF, DOCX, PPTX, XLSX, HTML, Markdown, plain text (scanned PDFs with OCR from
  M3).
- Thousands of documents, hundreds of thousands of passages, on one Postgres.
- One command to run, and permission-leak tests that break the build.

**Non-goals for v1**
- Audio and video ingestion.
- Per-passage permissions: access is decided per document.
- User and group management inside the app: they come from the identity provider (M2).
- Kubernetes, Helm, multi-tenant SaaS.
- Automatic detection of conflicting document versions.

## Quick start

```powershell
git clone https://github.com/eduardons1/Clearance.git
cd Clearance
Copy-Item deploy/.env.example deploy/.env      # macOS/Linux: cp deploy/.env.example deploy/.env
docker compose -f deploy/docker-compose.yml --profile local up --build
```

Open <http://localhost:3000>, pick a demo user at the top right, and ask:

- as **HR Manager**: "What are the salary bands for senior engineers?" gets a cited answer;
- as **Analyst**: the same question gets "not found", and *Salary Bands* is not even listed.

The first start pulls the local models and loads 11 demo documents for a fictional company.
See [Installation](#installation) for requirements and other setups.

---

## Screenshots

<!-- Screenshots go in assets/screenshots/ and replace the placeholders below. -->

| Cited answer and sources panel | Same question, another user |
| :---: | :---: |
| _screenshot pending_ | _screenshot pending_ |

| Documents with access groups | Demo user switcher |
| :---: | :---: |
| _screenshot pending_ | _screenshot pending_ |

---

## How it works

### Ingestion

```mermaid
flowchart LR
    U[Upload<br/>PDF · DOCX · PPTX · XLSX · HTML · MD · TXT] --> P[Docling parse<br/>layout and tables]
    P --> C[Heading-aware chunks<br/>about 512 tokens]
    C --> E[Embeddings<br/>bge-m3, 1024 dimensions]
    E --> DB[(Postgres + pgvector)]
    G[Access groups chosen<br/>by the uploader] --> DB
```

- The uploader picks the groups that may read the document, at least one, from groups they
  belong to. There is no default "everyone".
- Each passage is stored with a copy of its document's groups, written in the same statement,
  so a passage never exists with other permissions than its document.
- Identical files are stored once. Re-uploading returns the existing document, or `409` with no
  details when it was stored under groups the uploader cannot read.

### Answering a question

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as API
    participant DB as Postgres
    participant M as LLM
    B->>A: question (as a demo user)
    A->>M: follow-up? rewrite it as a standalone question (earlier questions only)
    A->>DB: one hybrid query, filtered by the user's groups
    DB-->>A: top 8 passages the user may read
    alt best match below the threshold
        A-->>B: "not found" (the model is not called)
    else
        A->>M: question + passages, cite as [n]
        M-->>B: answer streamed token by token
        A->>A: drop citations outside the retrieved passages
        A-->>B: final answer with verified citations
    end
```

- **Hybrid search.** Vector similarity and full-text search (which catches codes such as
  `CT-2024-0193`) are fused with Reciprocal Rank Fusion, in one SQL query.
- **The permission filter is part of that query.** Both rankings read only from the passages
  whose groups overlap the user's, and the vector index keeps scanning until it finds readable
  passages, so a selective filter still returns results.
- **Every turn retrieves again** with the user's current groups. Nothing from earlier answers is
  sent to the model, so revoked access takes effect on the next question.
- **Old answers follow permissions too.** Reopening a conversation hides any answer whose cited
  source the reader can no longer access, and its citations show "access removed".

### Permission model

- A **principal** is a string: `user:<id>` or `group:<name>`. A user's principals are their own
  `user:` principal plus one `group:` principal per group they belong to.
- Each document and each of its passages carry `allowed_principals`. A user may read a passage
  when the two sets overlap (`allowed_principals && user_principals`, backed by a GIN index).
- An empty set means **nobody** can read it. There is no implicit "everyone": company-wide
  documents use an explicit `group:all-employees`.
- In M0 the groups come from the demo user picker. From M2 they come from the identity
  provider's token; the SQL filter stays the same.

### Data model

One Postgres database holds everything, so the permission filter is a `WHERE` clause in the
query that ranks results, and permissions never need syncing to a separate vector store.

| Table | Holds |
|-------|-------|
| `documents` | Title, type, source, SHA-256 of the bytes (deduplication), `allowed_principals`, status and failure reason, uploader |
| `document_blobs` | The original file, kept for reprocessing |
| `chunks` | Passage text, heading path, page, position, `vector(1024)` embedding (HNSW index), full-text `tsvector` (GIN), `allowed_principals` (GIN) |
| `index_meta` | The embedding model the index was built with; questions are refused when it differs from the configured one |
| `conversations`, `messages` | Questions, answers, the standalone question used for search, and citations stored as passage ids |

---

## Features

**Permissions**
- Deny by default: a document with no readable group reaches nobody, not even the Director.
- Document list, passages, citations, conversations and chat all apply the same filter.
- Conversations are visible to their owner only.

**Answers**
- Streamed answers with numbered citations; a click opens the source passage highlighted, with
  the passages around it for context.
- Follow-up questions are rewritten into standalone questions before searching.
- "Not found" instead of guessing, decided before the model is called.

**Documents**
- PDF (with a text layer), DOCX, PPTX, XLSX, HTML, Markdown and plain text, up to 50 MB.
- Tables and headings are kept: each passage knows its heading path and page.
- Status per document (processing, ready, failed with a reason); uploaders can delete their own.

**Providers**
- LLM: Ollama (default), Anthropic, OpenAI, OpenRouter, any OpenAI-compatible server.
- Embeddings: Ollama, OpenAI, any OpenAI-compatible server.
- Provider errors show a clear message and never store a half answer; keys and URLs stay in the
  server log.

---

## Installation

**Requirements:** Docker with about 10 GB of RAM available to it, and about 20 GB of disk (the
Ollama image and the two local models take 15 GB of it).

### Option 1: fully local (default)

```powershell
Copy-Item deploy/.env.example deploy/.env
docker compose -f deploy/docker-compose.yml --profile local up --build
```

- The `local` profile starts Ollama and pulls `qwen3:8b` (5.2 GB) and `bge-m3` (1.2 GB) once.
- Network is needed only for this first start and to build the images; the parsing models are
  baked into the API image. After that, no request leaves the machine.
- On a CPU, an answer takes about a minute.

### Option 2: remote LLM, local embeddings

Fast answers while documents are still embedded locally. In `deploy/.env`, uncomment the block
of your LLM provider, for example:

```env
LLM_PROVIDER=anthropic
LLM_MODEL=claude-opus-5-5
LLM_API_KEY=sk-ant-...
```

Then start as in option 1: the `local` profile is still needed for the embeddings.

### Option 3: everything remote

Uncomment an LLM block and the OpenAI embeddings block in `deploy/.env`, and start **without**
the local profile, so no Ollama container runs:

```powershell
docker compose -f deploy/docker-compose.yml up --build
```

> **Demo data.** `SEED_DEMO_DATA=true` loads the documents in `demo-data/` on first start, only
> when no documents exist. Set it to `false` for your own documents.

---

## Configuration

Everything is set in `deploy/.env`. [`deploy/.env.example`](deploy/.env.example) documents each
variable and has a ready-to-uncomment block per provider.

| Variable | Default | Purpose |
|----------|---------|---------|
| `LLM_PROVIDER` | `ollama` | `ollama`, `anthropic`, `openai`, `openrouter` or `openai_compatible` |
| `LLM_MODEL` | `qwen3:8b` | Model id at that provider |
| `LLM_BASE_URL` | preset | Required for `openai_compatible`; preset for Ollama and OpenRouter |
| `LLM_API_KEY` | | Not needed for Ollama |
| `EMBEDDING_PROVIDER` | `ollama` | `ollama` or `openai` (any OpenAI-compatible endpoint) |
| `EMBEDDING_MODEL` | `bge-m3` | Must output 1024 dimensions |
| `RETRIEVAL_MIN_SIMILARITY` | `0.45` | Below it, the answer is "not found" |
| `SEED_DEMO_DATA` | `true` | Load `demo-data/` on first start |
| `AUTH_MODE` / `DEMO_MODE` | `demo` / `true` | Demo identity; the API refuses to start in demo mode unless `DEMO_MODE=true` |

**Embeddings.** Anthropic has no embeddings API: with `LLM_PROVIDER=anthropic`, keep embeddings
on Ollama or another provider. The index stores 1024-dimension vectors; OpenAI's own API is asked
for 1024, and a model returning another size fails the document with a clear reason.

**Local reasoning.** With Ollama, the app turns off the hidden reasoning of models such as
qwen3, which otherwise took most of each answer's time on a CPU.

---

## Operations

**Changing the embedding model.** After changing `EMBEDDING_MODEL`, the API refuses questions
until the stored passages are embedded again:

```powershell
docker compose -f deploy/docker-compose.yml exec api python -m app.reindex
```

Passages are re-embedded in place, so citations in existing conversations stay valid. The API
answers again as soon as the command finishes, with no restart.

**Starting over with the demo data.** The seed runs only on an empty database. Removing the
database volume resets documents and conversations; the downloaded models are kept:

```powershell
docker compose -f deploy/docker-compose.yml --profile local down
docker volume rm clearance_pgdata
docker compose -f deploy/docker-compose.yml --profile local up --build
```

**Health.** `GET http://localhost:8000/api/health` returns `index_ready: false` while the index
needs a reindex.

---

## Development

```powershell
cd backend; uv sync; uv run pytest            # real Postgres via testcontainers; models are faked
cd frontend; pnpm install; pnpm dev           # web app on :3000, API expected on :8000
cd frontend; pnpm exec playwright test        # end to end against a running stack and a real model
```

CI runs ruff, pyright and pytest (including the leak suite) for the backend, and tsc and the
production build for the frontend. The end-to-end test runs locally until CI has model access.

---

## Architecture

| Part | Stack | Role |
|------|-------|------|
| `backend/` | Python 3.12, FastAPI, psycopg, Docling | API, ingestion, retrieval, answers, reindex command |
| `frontend/` | Next.js 16, React 19, TypeScript | Chat, sources panel, documents, demo switcher |
| Postgres | PostgreSQL 17 + pgvector | The only stateful service: documents, passages, vectors, conversations |
| Ollama | `local` compose profile | Local LLM and embeddings; holds no application state |

- `openai` and `anthropic` SDKs are imported in one module (`backend/app/providers.py`); the rest
  of the app calls three functions: embed, stream an answer, complete.
- The browser talks only to the web app, which forwards `/api/*` to the API: no CORS, no API URL
  in the browser.

---

## Security

- **Permission checks live in SQL**, inside the retrieval query and every content read, never in
  application code that filters after the fact.
- **The leak suite** (`backend/tests/test_leaks.py`) covers every path that returns document
  content: model input, answers, citations, the document list, passages, conversations,
  deletion, re-uploads and revoked access. It runs on every push.
- **Errors never echo secrets.** Provider errors reach the user as a fixed message; details,
  which can contain keys or URLs, stay in the server log.
- **Demo identity is trusted as sent.** Anyone who can reach the API can act as any demo user.
  This ends with OIDC sign-in in M2.

### M0 shortcuts

Each is marked in the code with `shortcut(Mx):`, naming the milestone that replaces it.

| Shortcut | Consequence | Replaced in |
|----------|-------------|-------------|
| Demo user picker sent as a header | Any client can claim any user; guarded by `DEMO_MODE=true` | M2: OIDC sign-in |
| "Not found" decided by an uncalibrated similarity threshold | Some answerable questions return "not found", and some weak matches reach the model | M1: reranker and a calibrated threshold |
| Ingestion runs inside the API process | A restart during processing leaves documents "processing" | M3: Postgres job queue with retries |
| OCR off | Scanned PDFs fail with a reason | M3: OCR |
| Reindex holds every vector in memory | Memory grows with the collection | M3: resumable batches |

The API image is about 4.2 GB, mostly Docling and PyTorch, plus the parsing models baked in for
offline use.

---

## Design decisions

| Decision | Choice | Why |
|----------|--------|-----|
| Storage | Postgres + pgvector + full-text search | The permission filter lives in the same query as ranking; one system to run and back up |
| Retrieval | Hybrid (vector + full-text) with Reciprocal Rank Fusion | Full-text catches acronyms, codes and ids that embeddings blur |
| Filtered vector search | pgvector iterative index scans | A selective permission filter would otherwise return too few results |
| Permissions | Document level, deny-by-default | What companies need, without per-passage complexity |
| Parsing | Docling, heading-aware chunks | Layout and tables survive; each passage knows its heading path and page |
| Embeddings | Configurable, default local `bge-m3` (1024 dimensions) | Offline by default and multilingual; the fixed size keeps one HNSW index |
| LLM layer | Anthropic SDK + OpenAI SDK with a base URL | Two official SDKs cover every supported provider |
| "Not found" | Gate before the model call | Cuts invented answers and cost when nothing relevant is readable |
| Citations | Markers checked against the passages retrieved for that user | A model cannot cite what the user was not given |
| Follow-ups | Rewritten from earlier questions only, then retrieved again | Earlier answers never carry content past a permission change |
| Duplicate upload of a file the uploader cannot read | `409` with no details | One stored copy; revealing existence to someone holding the bytes is accepted |
| Changing the embedding model | Re-embed passages in place | Stored citations keep pointing at live passages |
| Local model speed | Reasoning turned off for Ollama models | On a CPU, hidden reasoning took most of each answer's time |
| Offline | Parsing models baked into the API image | No downloads at runtime |
| Frontend | Next.js with the API behind a same-origin proxy | No CORS, no API URL in the browser |
| Deploy | Docker Compose | One command to try |

---

## Roadmap

Every milestone replaces an M0 shortcut with the production version. The permission-filtered SQL
is the same from M0 on; only where the user's groups come from changes.

| Milestone | Replaces the shortcut with | What it proves |
|-----------|---------------------------|----------------|
| **M0 · Prototype** (in progress) | — | Permission-filtered hybrid RAG with cited answers, any LLM, runs locally |
| **M1 · Measure** | Reranker, calibrated "not found" threshold, evaluation suite, a 200-document demo corpus | Answers are measured, not guessed |
| **M2 · Real identity** | OIDC sign-in (Keycloak, Entra ID, Google, Okta), groups from the token | Security-grade identity, with the leak suite unchanged |
| **M3 · Real sources** | Google Drive connector mirroring Drive permissions, incremental sync, delete propagation, job queue, OCR | Inherits the permissions companies already have |
| **M4 · Agents & audit** | MCP server for AI agents, query and audit logs, admin dashboard, OpenTelemetry → **v1.0** | Agents as safe consumers; every access auditable |

### Evaluation plan (M1)

| Suite | Metric | Gate |
|-------|--------|------|
| Retrieval | recall@5, recall@10, MRR on a hand-curated golden set | Fails on regression |
| Generation | Faithfulness and citation precision, judged by an LLM | Reported |
| Not found | Correct refusal rate on questions the corpus cannot answer | Reported |
| **Leakage** | Passages from forbidden documents in the model's context: must be **0** | **Any leak fails the build** |

### Where it is going (v1.0)

```mermaid
flowchart LR
  subgraph Clients
    W[Web app]
    AG[AI agents via MCP]
  end
  IdP[(OIDC identity provider)]
  subgraph Backend [FastAPI]
    API[REST API + streaming]
    MCP[MCP server]
    RET[Retrieval: hybrid search, reranker, gate]
    GEN[Answers + citation check]
    WK[Ingestion workers]
  end
  PG[(Postgres<br/>vectors, full-text, queue, logs)]
  LLM[LLM provider]
  SRC[Uploads and Google Drive]

  W -- sign-in --> IdP
  W --> API
  AG --> MCP
  API --> RET --> PG
  MCP --> RET
  API --> GEN --> LLM
  SRC --> WK --> PG
```

The MCP server uses the same sign-in and the same retrieval code as the web app, so an agent can
never see more than the user it acts for.

---

## License

Clearance is licensed under the [Apache License 2.0](LICENSE): you may use, modify and
distribute it, including in commercial and closed products, as long as you keep the license and
copyright notices. The license also grants the contributors' patent rights for their
contributions.
