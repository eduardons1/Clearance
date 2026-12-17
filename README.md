<div align="center">

# Clearance

**Self-hosted RAG for company documents that respects permissions.**

Every answer comes only from documents the asking user may read,<br>
and every claim cites the passage it came from.

[![CI](https://github.com/eduardons1/Clearance/actions/workflows/ci.yml/badge.svg)](https://github.com/eduardons1/Clearance/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Status](https://img.shields.io/badge/roadmap-M0%20of%20M4-orange)](#project-status)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/next.js-16-000000?logo=nextdotjs)
![PostgreSQL](https://img.shields.io/badge/postgres-17%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)

[Project status](#project-status) · [Getting started](#getting-started) · [Screenshots](#screenshots) · [How it works](#how-it-works) · [Configuration](#configuration) · [Security](#security) · [Design decisions](#design-decisions) · [Roadmap](#roadmap)

</div>

---

Companies want to ask questions over their internal documents (policies, contracts, reports,
technical docs), but most internal RAG projects stall before production, for four reasons:

| Pain | What goes wrong | How Clearance answers it |
|------|-----------------|--------------------------|
| **Permission leakage** | The assistant answers an intern from an HR or board document, and security blocks the rollout | Permissions are filtered inside the SQL query that ranks passages: content a user cannot read never reaches the model, the answer or the citations |
| **Untrustworthy answers** | No verifiable sources; the model invents an answer when no document covers the question | Every claim cites a passage, checked against what was retrieved for that user; with nothing relevant, the answer is "not found" and the model is not called |
| **Stale knowledge** | Three versions of a policy exist and the assistant cites the old one; deleted documents keep leaking | Deleting a document removes its passages at once; when passages conflict, the answer says so and cites both |
| **No measurement** | Nobody knows whether a change made answers better or worse | An evaluation suite with published metrics (M1) |

It runs on your machine by default, with a local LLM and local embeddings through Ollama.
Claude, OpenAI, OpenRouter or any OpenAI-compatible server are one setting away.

---

## Project status

Clearance grows in five milestones. Each one replaces a shortcut of the prototype with the
production version, and the permission-filtered SQL at the core stays the same throughout.

```mermaid
flowchart LR
    M0["M0 · Prototype<br/>in progress"]:::now --> M1["M1 · Measure"]
    M1 --> M2["M2 · Real identity"]
    M2 --> M3["M3 · Real sources"]
    M3 --> M4["M4 · Agents & audit<br/>v1.0"]
    classDef now fill:#f59e0b,stroke:#b45309,color:#000
```

**Now: M0, a working prototype that already shows the differentiator.**

- [x] Upload of PDF, DOCX, PPTX, XLSX, HTML, Markdown and text, parsed into heading-aware passages
- [x] Hybrid search (vector + full-text) filtered by permission in SQL
- [x] Streamed answers with verified citations, follow-up questions, and "not found" before the model is called
- [x] Sources panel with the cited passage highlighted in context
- [x] Any LLM: Ollama, Anthropic, OpenAI, OpenRouter, OpenAI-compatible servers
- [x] Demo users and 11 demo documents at different access levels
- [x] Permission leak suite (11 scenarios) in CI, and an end-to-end test
- [x] Fully offline default setup, and a reindex command for changing the embedding model
- [x] Full validation run of the demo scenarios
- [x] Screenshots and demo GIF

> **Prototype identity.** In M0, users pick a demo identity: there is no real sign-in until M2.
> Do not expose Clearance to a network you do not trust. The other prototype shortcuts, and the
> milestone that replaces each, are listed in the [roadmap](#m0-shortcuts).

---

## Getting started

**Requirements:** Docker with about 10 GB of RAM available to it, and about 20 GB of disk (the
Ollama image and the two local models take 15 GB of it).

```powershell
git clone https://github.com/eduardons1/Clearance.git
cd Clearance
Copy-Item deploy/.env.example deploy/.env      # macOS/Linux: cp deploy/.env.example deploy/.env
docker compose -f deploy/docker-compose.yml --profile local up --build
```

Open <http://localhost:3000>, pick a demo user at the top right, and ask
"What are the salary bands for senior engineers?":

| Demo user | Groups | Result |
|-----------|--------|--------|
| HR Manager | all-employees, hr | A cited answer from *Salary Bands* |
| Analyst | all-employees, finance | "Not found", and *Salary Bands* is not even listed |
| Director | all five groups | Everything except the *Acquisition Memo*, which no group may read |

- The first start pulls `qwen3:8b` (5.2 GB) and `bge-m3` (1.2 GB) and loads the demo documents.
  After that, no request leaves the machine.
- On a CPU, an answer takes about a minute. A remote LLM answers in seconds.
- The demo documents load only into an empty database. Set `SEED_DEMO_DATA=false` for your own
  documents.

**Other setups.** In `deploy/.env`, uncomment the block of your provider (see
[Configuration](#configuration)):

- **Remote LLM, local embeddings:** uncomment an LLM block and start the same way; the `local`
  profile still runs the embeddings.
- **Everything remote:** also uncomment the OpenAI embeddings block, and start without the local
  profile, so no Ollama container runs:
  `docker compose -f deploy/docker-compose.yml up --build`.

---

## Screenshots

<div align="center">
<img src="assets/demo.gif" alt="The HR Manager gets a cited answer about salary bands; the Analyst asks the same question and gets not found" width="800">

<em>Same question, two users: the HR Manager gets a cited answer, the Analyst gets "not found".</em>
</div>

| Cited answer and sources panel | Same question, another user |
| :---: | :---: |
| ![Cited answer with the source passage highlighted](assets/screenshots/cited-answer.png) | ![The Analyst gets not found](assets/screenshots/same-question-other-user.png) |

| Follow-up question | Documents with access groups |
| :---: | :---: |
| ![A follow-up answered in context](assets/screenshots/follow-up.png) | ![Document list with groups and status](assets/screenshots/documents.png) |

---

## How it works

| Part | Stack | Role |
|------|-------|------|
| `backend/` | Python 3.12, FastAPI, psycopg, Docling | API, ingestion, retrieval, answers, reindex command |
| `frontend/` | Next.js 16, React 19, TypeScript | Chat, sources panel, documents, demo user switcher |
| Postgres | PostgreSQL 17 + pgvector | The only stateful service: documents, passages, vectors, conversations |
| Ollama | `local` compose profile | Local LLM and embeddings; holds no application state |

### Ingestion

```mermaid
flowchart LR
    U[Upload<br/>PDF · DOCX · PPTX · XLSX · HTML · MD · TXT] --> P[Docling parse<br/>layout and tables]
    P --> C[Heading-aware passages<br/>about 512 tokens]
    C --> E[Embeddings<br/>bge-m3, 1024 dimensions]
    E --> DB[(Postgres + pgvector)]
    G[Access groups chosen<br/>by the uploader] --> DB
```

- The uploader picks at least one group that may read the document, among their own groups.
- Each passage is stored with a copy of its document's groups, in the same statement, so a
  passage never exists with other permissions than its document.
- Identical files are stored once. Files up to 50 MB; status per document (processing, ready,
  or failed with a reason); uploaders can delete their own.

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

- Vector similarity and full-text search (which catches codes such as `CT-2024-0193`) are fused
  with Reciprocal Rank Fusion, in one SQL query that reads only passages the user may read.
- Every turn retrieves again with the user's current groups, so revoked access takes effect on
  the next question. Reopening a conversation hides any answer whose cited source the reader
  can no longer access.

### Permission model

- A **principal** is a string: `user:<id>` or `group:<name>`. A user's principals are their own
  `user:` principal plus one `group:` principal per group.
- Documents and their passages carry `allowed_principals`; a user may read a passage when the two
  sets overlap. An empty set means **nobody**: company-wide documents use an explicit
  `group:all-employees`.
- The same filter covers the document list, passages, citations and chat. Conversations are
  visible to their owner only.
- In M0 the groups come from the demo user picker; from M2, from the identity provider's token.

### Data model

| Table | Holds |
|-------|-------|
| `documents` | Title, type, source, SHA-256 of the bytes (deduplication), `allowed_principals`, status and failure reason, uploader |
| `document_blobs` | The original file, kept for reprocessing |
| `chunks` | Passage text, heading path, page, position, `vector(1024)` embedding (HNSW index), full-text `tsvector` (GIN), `allowed_principals` (GIN) |
| `index_meta` | The embedding model the index was built with; questions are refused when it differs from the configured one |
| `conversations`, `messages` | Questions, answers, the standalone question used for search, and citations stored as passage ids |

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
| `SEED_DEMO_DATA` | `true` | Load `demo-data/` into an empty database on start |
| `AUTH_MODE` / `DEMO_MODE` | `demo` / `true` | Demo identity; the API refuses to start in demo mode unless `DEMO_MODE=true` |

- **Embeddings.** Anthropic has no embeddings API: with `LLM_PROVIDER=anthropic`, keep embeddings
  on Ollama or another provider. OpenAI's own API is asked for 1024 dimensions; a model returning
  another size fails the document with a clear reason.
- **Changing the embedding model.** Questions are refused (and `/api/health` reports
  `index_ready: false`) until the stored passages are embedded again. The API answers again as
  soon as this finishes, with no restart:

  ```powershell
  docker compose -f deploy/docker-compose.yml exec api python -m app.reindex
  ```

- **Starting over with the demo data.** Remove the database volume, then start as in
  [Getting started](#getting-started); the downloaded models are kept:

  ```powershell
  docker compose -f deploy/docker-compose.yml --profile local down
  docker volume rm clearance_pgdata
  ```

---

## Development

```powershell
cd backend; uv sync; uv run pytest            # real Postgres via testcontainers; models are faked
cd frontend; pnpm install; pnpm dev           # web app on :3000, API expected on :8000
cd frontend; pnpm exec playwright test        # end to end against a running stack and a real model
```

CI runs ruff, pyright and pytest (including the leak suite) for the backend, and tsc and the
production build for the frontend. The end-to-end test runs locally until CI has model access
(M1).

---

## Security

- **The leak suite** (`backend/tests/test_leaks.py`) covers every path that returns document
  content: the model's input, answers, citations, the document list, passages, conversations,
  deletion, re-uploads and revoked access. One forbidden passage fails the build.
- **Errors never echo secrets.** Provider errors reach the user as a fixed message; details, which
  can contain keys or URLs, stay in the server log.
- **Prototype identity is trusted as sent** until M2: see the [M0 shortcuts](#m0-shortcuts).

---

## Design decisions

| Decision | Choice | Why |
|----------|--------|-----|
| Storage | One Postgres with pgvector and full-text search | The permission filter lives in the same query as ranking, so permissions never sync to a separate vector store |
| Retrieval | Hybrid with Reciprocal Rank Fusion | Full-text catches acronyms, codes and ids that embeddings blur |
| Filtered vector search | pgvector iterative index scans | A selective permission filter would otherwise return too few results |
| Permissions | Document level, deny-by-default | What companies need, without per-passage complexity |
| Parsing | Docling, heading-aware passages | Layout and tables survive; each passage knows its heading path and page |
| Embeddings | Configurable, default local `bge-m3` | Offline and multilingual; a fixed 1024-dimension size keeps one vector index |
| LLM layer | Anthropic SDK + OpenAI SDK with a base URL, in one module | Two official SDKs cover every supported provider |
| "Not found" | Decided before the model call | Cuts invented answers and cost when nothing relevant is readable |
| Follow-ups | Rewritten from earlier questions only, then retrieved again | Earlier answers never carry content past a permission change |
| Unreadable duplicate upload | `409` with no details | One stored copy; revealing existence to someone holding the bytes is accepted |
| Embedding model change | Re-embed passages in place | Stored citations keep pointing at live passages |
| Local model on CPU | Hidden reasoning turned off for Ollama models | It took most of each answer's time |
| Offline | Parsing models baked into the API image (about 4.2 GB in all) | No downloads at runtime |
| Frontend | Next.js forwarding `/api/*` to the API | Same origin: no CORS, no API URL in the browser |

---

## Roadmap

| Milestone | Status | Delivers | What it proves |
|-----------|--------|----------|----------------|
| **M0 · Prototype** | In progress | See [Project status](#project-status) | Permission-filtered RAG with cited answers, any LLM, runs locally |
| **M1 · Measure** | Planned | Reranker, calibrated "not found" threshold, evaluation suite, a 200-document demo corpus | Answers are measured, not guessed |
| **M2 · Real identity** | Planned | OIDC sign-in (Keycloak, Entra ID, Google, Okta), groups from the token | Real identity, with the same SQL filter and leak suite |
| **M3 · Real sources** | Planned | Google Drive connector mirroring Drive permissions, incremental sync, delete propagation, job queue, OCR | Inherits the permissions companies already have |
| **M4 · Agents & audit** | Planned | MCP server for AI agents, query and audit logs, admin dashboard, OpenTelemetry → **v1.0** | Agents as safe consumers; every access auditable |

### M0 shortcuts

Deliberate shortcuts of the prototype, each marked in the code with `shortcut(Mx):`:

| Shortcut | Consequence | Replaced in |
|----------|-------------|-------------|
| Demo user picker sent as a header | Any client can claim any user; guarded by `DEMO_MODE=true` | M2: OIDC sign-in |
| Uncalibrated similarity threshold for "not found" | Some answerable questions return "not found", and some weak matches reach the model | M1: reranker and a calibrated threshold |
| Ingestion inside the API process | A restart during processing leaves documents "processing" | M3: job queue with retries |
| OCR off | Scanned PDFs fail with a reason | M3: OCR |
| Reindex holds every vector in memory | Memory grows with the collection | M3: resumable batches |
| Invalid citations are dropped but not counted | No metric shows how often the model cites wrongly | M4: query log |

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

The MCP server will use the same sign-in and retrieval code as the web app, so an agent can
never see more than the user it acts for.

**Out of scope for v1:** audio and video, per-passage permissions, user and group management
inside the app (they come from the identity provider), Kubernetes and multi-tenant SaaS, and
automatic detection of conflicting document versions.

---

## License

Clearance is licensed under the [Apache License 2.0](LICENSE): you may use, modify and
distribute it, including in commercial and closed products, as long as you keep the license and
copyright notices. The license also grants the contributors' patent rights for their
contributions.
