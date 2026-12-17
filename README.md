# Clearance

**Self-hosted RAG for company documents that respects permissions.** Every answer comes only from
documents the asking user is allowed to read, and every claim cites the passage it came from.

> **Status:** early development. The first milestone (M0, a working prototype) is in progress.

## The problem

Companies want to ask questions over their internal documents, but most internal RAG projects
stall before production:

- **Permission leakage:** the assistant answers an intern using an HR or board document, and the
  security team blocks the rollout.
- **Untrustworthy answers:** no verifiable sources, and made-up answers when no document covers
  the question.
- **No measurement:** nobody knows whether a change made answers better or worse.

## How Clearance approaches it

- **Access control inside retrieval.** Permissions are enforced in the same SQL query that ranks
  results, deny-by-default. Content a user cannot read never reaches the model.
- **Verified citations.** The backend checks every citation against the passages retrieved for
  that user, and answers "not found" instead of guessing when nothing relevant is accessible.
- **Any LLM, offline by default.** Claude, OpenAI, OpenRouter, or local models through Ollama.
  Embeddings run locally, so documents never have to leave the company.
- **Leak tests in CI.** A test that finds a single forbidden passage in an answer fails the build.

## Roadmap

| Milestone | Delivers |
|-----------|----------|
| **M0 · Prototype** (in progress) | Upload, hybrid search filtered by permission, cited answers, choice of LLM, demo users |
| **M1 · Measure** | Reranker, calibrated "not found" threshold, evaluation suite with published metrics |
| **M2 · Real identity** | OIDC sign-in (Keycloak, Entra ID, Google, Okta), leak suite enforced in CI |
| **M3 · Real sources** | Google Drive connector that mirrors Drive permissions, OCR, background ingestion |
| **M4 · Agents & audit** | MCP server for AI agents, audit log, admin dashboard, v1.0 |

## Stack

Python · FastAPI · PostgreSQL + pgvector · Docling · Next.js · TypeScript · Docker Compose

## Getting started

Setup instructions arrive with the M0 prototype: the goal is a single `docker compose up`.
