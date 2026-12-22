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

[Screenshots](#screenshots) · [Getting started](#getting-started) · [Demo](#reproduce-the-demo) · [Accounts](#accounts-and-groups) · [Other PCs](#use-it-from-other-pcs) · [Operations](#operations) · [Configuration](#configuration) · [How it works](#how-it-works) · [Development](#development)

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
writes the answers, and `bge-m3` builds the vectors. No AI vendor ever sees your documents,
questions, or answers, and sign-in uses local accounts, not an outside identity provider. The
internet is used only to download the images and the models; after that, Clearance runs with no
internet access.

---

## Screenshots

<div align="center">
<img src="assets/demo.gif" alt="The hr user gets a cited answer about salary bands; the analyst user asks the same question and gets not found" width="800">

<em>Same question, two users: <code>hr</code> gets a cited answer, <code>analyst</code> gets "not found".</em>
</div>

| Cited answer and sources panel | Same question, another user |
| :---: | :---: |
| ![Cited answer with the source passage highlighted](assets/screenshots/cited-answer.png) | ![The analyst user gets not found](assets/screenshots/same-question-other-user.png) |

| Follow-up question | Documents with access groups |
| :---: | :---: |
| ![A follow-up answered in context](assets/screenshots/follow-up.png) | ![Document list with groups and status](assets/screenshots/documents.png) |

| Changing what a person can read | The documents `hr` can read |
| :---: | :---: |
| ![The Admin page with the access form open](assets/screenshots/edit-access.png) | ![A shorter document list, only what hr can read](assets/screenshots/documents-hr.png) |

## Current limits

- Scanned PDFs are not read, because OCR is not enabled.
- A document's groups cannot be changed after upload. Delete it and upload it again.
- A person's role cannot be changed after the invite.
- Account changes and sign-ins are recorded in the database. Questions and document access are not.
- Documents are not encrypted by Clearance: whoever administers the server can read them.

---

## Getting started

**Requirements:** Docker with about 10 GB of RAM available to it, and about 20 GB of disk (the
Ollama image and the two local models take 15 GB of it).

```powershell
git clone https://github.com/eduardons1/Clearance.git
cd Clearance
Copy-Item deploy/.env.example deploy/.env      # macOS/Linux: cp deploy/.env.example deploy/.env
```

Open `deploy/.env` and replace `change-me` in `POSTGRES_PASSWORD` before the first start. Use only
letters and numbers. Postgres keeps the password it was created with, so changing this line later
does not change the database and the API can no longer connect.

```powershell
docker compose -f deploy/docker-compose.yml --profile local up -d --build
```

The first start downloads Qwen3 8B (`qwen3:8b`, 5.2 GB) and `bge-m3` (1.2 GB), and the command
returns when they are ready. Then create the first director:

```powershell
docker compose -f deploy/docker-compose.yml exec api python -m app.admin setup
```

The last line it prints is the setup code. Open <https://localhost/activate>, keep
**First director** selected, enter the code, and choose a username and password.

- Without a GPU, expect about 20 seconds before the first word of an answer. It depends on the
  machine.
- Caddy serves HTTPS with its own certificate authority. Until that CA is trusted, the
  browser warns about the certificate. Copy the root certificate with:

  ```powershell
  docker compose -f deploy/docker-compose.yml cp caddy:/data/caddy/pki/authorities/local/root.crt .
  ```

  Then trust it for your Windows user, and restart the browser:

  ```powershell
  certutil -user -addstore Root root.crt
  ```

  To let other PCs in, see
  [Use it from other PCs](#use-it-from-other-pcs).

## Reproduce the demo

Optional. It needs the first director and a database without documents, so run it before uploading
your own. To clear the demo later, use **Start over** in [Operations](#operations), which deletes
everything.

1. Load the demo documents:

   ```powershell
   docker compose -f deploy/docker-compose.yml exec api python -m app.admin seed-demo
   ```

   This also adds the director to the demo groups, so the director can read and delete every
   demo document except the Acquisition Memo, which has no group on purpose.
2. In `/admin`, invite `hr` with group `hr` and `analyst` with group `finance`. Activate each
   key at `/activate`, with **Invited account**, in a private window.
3. Ask "What is the salary band for a senior engineer?" as `hr` (cited answer) and as
   `analyst` ("not found").

## Accounts and groups

Accounts are local. Only a director can open `/admin`.

1. **Create the groups.** In `/admin`, a group has a key (`hr`, `sales-team`: lowercase words joined
   by hyphens) and a display name. Everyone belongs to `all-employees`.
2. **Invite people.** Choose the role, the groups, and **May upload** for whoever will send
   documents. `/admin` then shows an invite key.
3. **Hand over the key.** The person opens `/activate`, selects **Invited account**, and enters the
   username, the key, and a new password.

To change what someone can read, or whether they may upload, select **Edit** next to the person in
`/admin`. It applies from their next request, so a person who leaves a group loses its documents at
once.

- Setup codes and invite keys are shown once, work once, and expire after 48 hours. Type them with
  the hyphens.
- Passwords need at least 12 characters, and common ones are refused.
- After five wrong passwords, sign-in waits 1 minute, then longer after each failure, up to 15
  minutes.
- People can upload only to groups they belong to. Only the uploader can delete a document.

**Lost password.** A director selects **New key** next to the person in `/admin`. If no director can
sign in, run this on the server with the account's username:

```powershell
docker compose -f deploy/docker-compose.yml exec api python -m app.admin reset-key <username>
```

Both end the account's sessions and erase the old password. The person then uses the new key at
`/activate` with **Invited account**, directors included.

## Use it from other PCs

Clearance answers only to the names in `CLEARANCE_HOST`, not to the server's IP address. The
steps below use Windows, `clearance.company.internal` as the name, and `192.168.0.10` as the
server's address. Run the firewall, `hosts`, and `certutil` commands as administrator.
[Network and HTTPS](#network-and-https) explains what each step is for.

On the server:

1. Set both names in `deploy/.env`, so `localhost` keeps working:

   ```
   CLEARANCE_HOST=clearance.company.internal, localhost
   ```

2. Recreate Caddy, then copy its root certificate:

   ```powershell
   docker compose -f deploy/docker-compose.yml up -d caddy
   docker compose -f deploy/docker-compose.yml cp caddy:/data/caddy/pki/authorities/local/root.crt .
   ```

3. Open ports 80 and 443 to the local network only:

   ```powershell
   New-NetFirewallRule -DisplayName "Clearance HTTPS" -Direction Inbound -Protocol TCP -LocalPort 80,443 -RemoteAddress LocalSubnet -Action Allow
   ```

On each PC:

1. Point the name at the server. For a whole office, use a DNS record and a fixed server
   address. For one PC, the `hosts` file is enough:

   ```powershell
   Add-Content "$env:SystemRoot\System32\drivers\etc\hosts" "`n192.168.0.10 clearance.company.internal"
   ```

2. Install `root.crt`, copied from the server:

   ```powershell
   certutil -addstore -f Root root.crt
   ```

3. Open <https://clearance.company.internal/login>.

---

## Operations

Run these from the repository root.

**Stop and start.** Stopping keeps all data. After editing `deploy/.env`, run the start command
again to apply it.

```powershell
docker compose -f deploy/docker-compose.yml --profile local stop
docker compose -f deploy/docker-compose.yml --profile local up -d
```

**Update.** Back up first. Database changes are applied when the API starts.

```powershell
git pull
docker compose -f deploy/docker-compose.yml --profile local up -d --build
```

**Back up.** Accounts, documents, passages, and conversations are all in Postgres. This writes them
to one file in your home folder:

```powershell
docker compose -f deploy/docker-compose.yml exec postgres pg_dump -U clearance -Fc -f /tmp/clearance.dump clearance
docker compose -f deploy/docker-compose.yml cp postgres:/tmp/clearance.dump "$HOME/clearance.dump"
docker compose -f deploy/docker-compose.yml exec postgres rm /tmp/clearance.dump
```

The file is not encrypted and contains every document, so store it as carefully as the originals.
Keep a copy of `deploy/.env` too.

**Restore.** This replaces everything in the current database with the backup. It also works on a new
installation, once it has started.

```powershell
docker compose -f deploy/docker-compose.yml stop api
docker compose -f deploy/docker-compose.yml cp "$HOME/clearance.dump" postgres:/tmp/clearance.dump
docker compose -f deploy/docker-compose.yml exec postgres pg_restore -U clearance -d clearance --clean --if-exists --single-transaction /tmp/clearance.dump
docker compose -f deploy/docker-compose.yml exec postgres rm /tmp/clearance.dump
docker compose -f deploy/docker-compose.yml start api
```

A new server also gets a new certificate authority, so install its `root.crt` on each PC again.

**Start over.** This permanently deletes every account, document, and conversation. The downloaded
models are kept.

```powershell
docker compose -f deploy/docker-compose.yml --profile local down
docker volume rm clearance_pgdata
```

## Configuration

Everything is set in `deploy/.env`. [`deploy/.env.example`](deploy/.env.example) documents each
variable. Answers and embeddings run on local models only. Ollama is the tested runtime; another
OpenAI-compatible server inside your network can be set through `LLM_BASE_URL` and
`EMBEDDING_BASE_URL`.

| Variable | Default | Purpose |
|----------|---------|---------|
| `LLM_MODEL` | `qwen3:8b` | Model that writes the answers |
| `LLM_BASE_URL` | preset | Ollama URL inside compose; leave empty unless you override it |
| `EMBEDDING_MODEL` | `bge-m3` | Must output 1024 dimensions |
| `EMBEDDING_BASE_URL` | preset | Ollama URL inside compose; leave empty unless you override it |
| `RETRIEVAL_MIN_SIMILARITY` | `0.45` | Below it, the answer is "not found" |
| `POSTGRES_PASSWORD` | | Database password, set before the first start; letters and numbers only |
| `CLEARANCE_HOST` | `localhost` | Names Caddy serves over HTTPS, separated by commas |

- **Changing the answer model.** Only the two default models are downloaded for you. Download
  another one, set `LLM_MODEL` in `deploy/.env`, and run the start command again:

  ```powershell
  docker compose -f deploy/docker-compose.yml exec ollama ollama pull <model>
  ```

- **Embeddings.** `bge-m3` writes 1024-dimension vectors, the size stored in the index. A model
  that returns another size fails the document with a clear reason.
- **Changing the embedding model.** Download it the same way and set `EMBEDDING_MODEL`. Questions are refused (and `/api/health` reports
  `index_ready: false`) until the stored passages are embedded again:

  ```powershell
  docker compose -f deploy/docker-compose.yml exec api python -m app.reindex
  ```

---

## How it works

| Part | Stack | Role |
|------|-------|------|
| `backend/` | Python 3.12, FastAPI, psycopg, Docling | API, ingestion, retrieval, answers, reindex command |
| `frontend/` | Next.js 16, React 19, TypeScript | Chat, sources panel, documents, login, admin |
| Postgres | PostgreSQL 17 + pgvector | The only stateful service: documents, passages, vectors, conversations |
| Caddy | `caddy:2` | HTTPS on ports 80 and 443, with an internal CA |
| Ollama | `local` compose profile | Qwen3 8B answers and `bge-m3` embeddings |

### Architecture

The browser talks to Caddy, which forwards requests to Next.js. Next.js forwards `/api/*` to
FastAPI. Postgres holds the documents, passages, vectors and conversations. Ollama holds no
application state: it only embeds text with `bge-m3` and writes answers with Qwen3 8B.

### Network and HTTPS

Caddy is the only door into Clearance. Every other service stays on Docker's private network, where
other PCs cannot reach it.

![The browser reaches Caddy over HTTPS on port 443. Inside the server, Caddy forwards to Next.js on port 3000, Next.js to FastAPI on port 8000, and FastAPI uses Postgres on port 5432 and Ollama on port 11434.](assets/network.png)

**What Caddy does**

- **Encrypts.** Passwords, questions, answers, and documents cross the network over HTTPS. Port 80
  only redirects to 443. Behind Caddy, traffic stays inside the server and is not encrypted.
- **Checks the name.** It answers only to the names in `CLEARANCE_HOST`. The IP address or any other
  name gets no page.
- **Issues the certificates.** Public authorities do not certify internal names, so Caddy runs its
  own authority. It renews the site certificate by itself, every few hours, with no internet access.

Caddy does not decide who can read what. Sign-in and permissions are checked by the API.

**What another PC needs**

| Piece | What it does | Without it |
|-------|--------------|------------|
| DNS record or `hosts` line | Turns the name into the server's address | The browser cannot find the server |
| Firewall rule on the server | Lets the local network reach ports 80 and 443 | The connection times out |
| `root.crt` | Proves the certificate came from your Caddy | The browser shows a warning |
| Account | Decides which documents the person can read | The person cannot sign in |

Other PCs never need `deploy/.env` or the database password. `root.crt` is public and safe to copy.
The private key that signs certificates stays in the `caddy_data` volume and must not be shared. If
that volume is deleted, Caddy creates a new authority and each PC needs the new `root.crt`.

**What uses the network**

| Action | Between the PC and the server |
|--------|-------------------------------|
| First visit | About 0.2 MB for the sign-in page; scripts and fonts are then cached |
| Question | Text only: the question, then the answer as it is written; opening a source loads its passage |
| Upload | The file itself, up to 50 MB |
| Documents page | The list, repeated every 2 seconds only while a file is processing |

Searching, embedding, and writing the answer happen inside the server, so a slow answer is usually
the model, not the network. Internet access is needed only to install, to update, and to download
models.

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

1. **Question.** The signed-in user asks, with that user's groups. Follow-ups stay in the same conversation.
2. **Rewrite.** If there are earlier turns, Qwen3 8B rewrites the question from earlier questions only.
3. **Embed.** `bge-m3` turns the question into a 1024-dimension vector.
4. **Permission-filtered search.** One SQL query keeps only passages whose groups overlap the user's. Vector similarity and full-text search (which catches codes such as `CT-2024-0193`) are fused. The top 8 readable passages remain. Unreadable passages never leave Postgres.
5. **Gate.** The best readable match is compared with a similarity threshold.
   - **Not close enough.** The answer is "not found", and Qwen3 8B is not called. The same happens when the only close passages belong to documents this user cannot read.
   - **Close enough.** Qwen3 8B receives the question and the allowed passages, numbered `[1]` through `[8]`, and streams the answer. The API drops any citation that was not in that set. The sources panel opens the exact passage, with its heading and page.

Every new question searches again with the user's current groups, so access removed since the last answer takes effect immediately. Earlier answers are never reused as search context, so a revoked document cannot re-enter the model through history.

---

## Development

Needs [uv](https://docs.astral.sh/uv/), Node.js 22, pnpm, and Docker.

```powershell
cd backend; uv sync; uv run pytest            # real Postgres via testcontainers; models are faked
cd frontend; pnpm install; pnpm exec playwright test   # against the running compose stack and a real model
```

The end-to-end test signs in with `E2E_USERNAME` and `E2E_PASSWORD`, from an account that may
upload.

To work on the code with live reload, run the API and the web app outside compose. Compose does not
publish Postgres or Ollama, so this uses a separate database and an
[Ollama](https://ollama.com) installed on the machine, with `qwen3:8b` and `bge-m3` pulled:

```powershell
docker run -d --name clearance-dev-db -p 127.0.0.1:5432:5432 -e POSTGRES_USER=clearance -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=clearance pgvector/pgvector:pg17
cd backend
$env:DATABASE_URL = "postgresql://clearance:dev@localhost:5432/clearance"
$env:LLM_BASE_URL = "http://localhost:11434/v1"
$env:EMBEDDING_BASE_URL = "http://localhost:11434/v1"
uv run python -m app.admin setup
uv run uvicorn app.main:create_app --factory --reload --port 8000
```

In another terminal, start the web app and open <http://localhost:3000/activate>:

```powershell
cd frontend; pnpm install; pnpm dev
```

CI runs ruff, pyright and pytest (including the leak suite) for the backend, and tsc and the
production build for the frontend. The end-to-end test runs locally until CI has model access.

---

## License

Clearance is licensed under the [Apache License 2.0](LICENSE): you may use, modify and
distribute it, including in commercial and closed products, as long as you keep the license and
copyright notices. The license also grants the contributors' patent rights for their
contributions.
