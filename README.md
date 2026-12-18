<div align="center">

# Clearance

**Self-hosted RAG for company documents that respects permissions.**

Every answer comes only from documents the asking user may read,<br>
and every claim cites the passage it came from.

Runs on your machine with Ollama: Qwen3 8B for answers, local embeddings.

[![CI](https://github.com/eduardons1/Clearance/actions/workflows/ci.yml/badge.svg)](https://github.com/eduardons1/Clearance/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/next.js-16-000000?logo=nextdotjs)
![PostgreSQL](https://img.shields.io/badge/postgres-17%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)

[Getting started](#getting-started) · [Screenshots](#screenshots) · [How it works](#how-it-works) · [Configuration](#configuration) · [Development](#development) · [Roadmap](#roadmap)

</div>

---

Companies want to ask questions over their internal documents (policies, contracts, reports,
technical docs). Clearance answers from those documents only when the asking user may read them,
and every claim points at the passage it came from.

| Pain | What goes wrong | How Clearance answers it |
|------|-----------------|--------------------------|
| **Permission leakage** | The assistant answers an intern from an HR or board document | Permissions are filtered inside the SQL query that ranks passages: content a user cannot read never reaches the model, the answer or the citations |
| **Untrustworthy answers** | No verifiable sources; the model invents an answer when no document covers the question | Every claim cites a passage, checked against what was retrieved for that user; with nothing relevant, the answer is "not found" and the model is not called |
| **Stale knowledge** | Deleted documents keep showing up in later answers | Deleting a document removes its passages at once |

Answers and embeddings run locally through Ollama: Qwen3 with 8 billion parameters (`qwen3:8b`)
writes the answers, and `bge-m3` builds the vectors. The first start downloads those models.
After that, no request leaves the machine.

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

- The first start pulls Qwen3 8B (`qwen3:8b`, 5.2 GB) and `bge-m3` (1.2 GB) and loads the demo
  documents.
- On a CPU, an answer takes about a minute.
- The demo documents load only into an empty database. Set `SEED_DEMO_DATA=false` for your own
  documents.
- Demo identity is a local prototype: pick a user in the UI. Do not expose Clearance to a network
  you do not trust.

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
| Ollama | `local` compose profile | Qwen3 8B answers and `bge-m3` embeddings |

### Architecture

The browser talks to Next.js, which forwards requests to FastAPI. Postgres holds the documents,
passages, vectors and conversations. Ollama holds no application state: it only embeds text with
`bge-m3` and writes answers with Qwen3 8B.

### Permission model

Access is a set of strings called principals. A user has `user:<id>` plus one `group:<name>` for
each group they belong to. A document, and every passage copied from it, carries
`allowed_principals`. The user may read a passage when the two sets overlap. An empty set means
nobody may read it. A document for the whole company uses an explicit `group:all-employees`.

The same overlap check covers the document list, the passages, the citations and the chat.
A conversation is visible only to the user who started it.

### Ingestion

A file becomes searchable passages that keep the document's groups:

1. **Upload.** PDF, DOCX, PPTX, XLSX, HTML, Markdown or text, up to 50 MB. The uploader chooses at least one access group, and only among groups they belong to.
2. **Store.** The original file is saved. Identical files are stored once. The document starts as `processing`, with its groups attached.
3. **Parse.** Docling reads layout and tables. Each passage keeps its heading path and page.
4. **Chunk.** The text is split into heading-aware passages of about 512 tokens.
5. **Embed.** Ollama's `bge-m3` turns the passages into 1024-dimension vectors, in batches of 32.
6. **Index.** Postgres stores the passages. Status becomes `ready`. Every passage is written with a copy of the document's groups, so a passage never has wider access than its document.

If parsing or embedding fails, the document is marked `failed` with a reason and no passages are kept. Deleting a document removes its file and passages at once. Scanned PDFs need OCR, which is not enabled yet, so those files fail with a clear reason.

### Answering a question

Search runs first, under the user's groups. The model only sees passages that search returned.

1. **Question.** The user asks as a demo user, with that user's groups. Follow-ups stay in the same conversation.
2. **Rewrite.** If there are earlier turns, Qwen3 8B rewrites the question from earlier questions only.
3. **Embed.** `bge-m3` turns the question into a 1024-dimension vector.
4. **Permission-filtered search.** One SQL query keeps only passages whose groups overlap the user's. Vector similarity and full-text search (which catches codes such as `CT-2024-0193`) are fused. The top 8 readable passages remain. Unreadable passages never leave Postgres.
5. **Gate.** The best readable match is compared with a similarity threshold.
   - **Not close enough.** The answer is "not found", and Qwen3 8B is not called. The same happens when the only close passages belong to documents this user cannot read.
   - **Close enough.** Qwen3 8B receives the question and the allowed passages, numbered `[1]` through `[8]`, and streams the answer. The API drops any citation that was not in that set. The sources panel opens the exact passage, with its heading and page.

Every new question searches again with the user's current groups, so access removed since the last answer takes effect immediately. Earlier answers are never reused as search context, so a revoked document cannot re-enter the model through history.

---

## Configuration

Everything is set in `deploy/.env`. [`deploy/.env.example`](deploy/.env.example) documents each
variable. The active settings are Ollama for both answers and embeddings. The example file also
contains commented blocks for other providers. Leave them commented: other answer models are the
next item on the roadmap, not this setup.

| Variable | Default | Purpose |
|----------|---------|---------|
| `LLM_PROVIDER` | `ollama` | Local answer model, served by Ollama |
| `LLM_MODEL` | `qwen3:8b` | Qwen3 with 8 billion parameters, pulled by the `local` compose profile |
| `LLM_BASE_URL` | preset | Ollama URL inside compose; leave empty unless you override it |
| `EMBEDDING_PROVIDER` | `ollama` | Local embeddings, served by Ollama |
| `EMBEDDING_MODEL` | `bge-m3` | Must output 1024 dimensions |
| `RETRIEVAL_MIN_SIMILARITY` | `0.45` | Below it, the answer is "not found" |
| `SEED_DEMO_DATA` | `true` | Load `demo-data/` into an empty database on start |
| `AUTH_MODE` / `DEMO_MODE` | `demo` / `true` | Demo identity; the API refuses to start in demo mode unless `DEMO_MODE=true` |
| `POSTGRES_PASSWORD` | | Database password used by compose |

- **Embeddings.** `bge-m3` writes 1024-dimension vectors, the size stored in the index. A model
  that returns another size fails the document with a clear reason.
- **Changing the embedding model.** Questions are refused (and `/api/health` reports
  `index_ready: false`) until the stored passages are embedded again:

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
production build for the frontend. The end-to-end test runs locally until CI has model access.

---

## Roadmap

One check remains on the local demo: unanswered questions return "not found", a Portuguese
question over an English document gets a cited Portuguese answer, and a 50-page text document
becomes `ready` within two minutes. After that, the product work is:

1. **Any other answer model.** Keep local `bge-m3` embeddings and let the answer model be
   chosen freely (ChatGPT, Claude, Gemini, OpenRouter, OpenCode, Llama, Mistral).
2. **Measure retrieval.** Add a golden set, recall@5 / recall@10 / MRR, a reranker, and a
   calibrated "not found" threshold. Publish the numbers.
3. **Real sign-in.** Replace the demo user picker with OIDC; groups come from the identity
   token.
4. **Real sources.** Google Drive connector with permission sync, a job queue for ingestion, and
   OCR for scanned PDFs.
5. **Agents and audit.** MCP server, query log, audit log, and an admin view of access.

The permission filter in SQL stays the same through every step. Only the answer model, the
identity source, and the document sources change.

---

## License

Clearance is licensed under the [Apache License 2.0](LICENSE): you may use, modify and
distribute it, including in commercial and closed products, as long as you keep the license and
copyright notices. The license also grants the contributors' patent rights for their
contributions.
