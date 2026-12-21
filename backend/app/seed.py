"""Loads demo-data/ into an empty database for a demo or a test. Creates the
manifest's groups and adds the given director to them; creates no accounts.

Each manifest entry becomes a document uploaded by the given director, with the
manifest's groups. An entry with no groups is stored with an empty
allowed_principals, so nobody can read it: the upload route refuses that, and the
demo's Acquisition Memo is the only such document.
"""

import hashlib
import json
import logging
from pathlib import Path
from uuid import UUID

from psycopg_pool import ConnectionPool

from app.ingest import SUPPORTED_TYPES, ingest
from app.persistence.accounts.audit import record_audit

log = logging.getLogger(__name__)

# <repo>/demo-data when run from a checkout; /demo-data in the container, where compose
# mounts it (the app lives in /app/app there)
DEMO_DATA = Path(__file__).resolve().parents[2] / "demo-data"


def seed(pool: ConnectionPool, embedding_model: str, uploaded_by: str) -> int:
    """Load the manifest documents. Returns how many documents were stored."""
    with pool.connection() as conn:
        if conn.execute("SELECT 1 FROM documents LIMIT 1").fetchone():
            raise RuntimeError(
                "Documents already exist; seed-demo runs only on an empty database."
            )
    manifest = json.loads((DEMO_DATA / "manifest.json").read_text(encoding="utf-8"))

    document_ids = []
    with pool.connection() as conn, conn.transaction():
        for key, name in manifest["groups"].items():
            conn.execute(
                "INSERT INTO account_groups (key, name) VALUES (%s, %s)"
                " ON CONFLICT (key) DO NOTHING",
                (key, name),
            )
            # the uploader must be able to read, and so delete, what it uploaded
            conn.execute(
                "INSERT INTO user_groups (user_id, group_key) VALUES (%s, %s)"
                " ON CONFLICT DO NOTHING",
                (uploaded_by, key),
            )
        record_audit(
            conn,
            action="user_groups_changed",
            actor_id=UUID(uploaded_by),
            target_id=UUID(uploaded_by),
            detail={"added": sorted(manifest["groups"]), "by": "seed-demo"},
        )
        for entry in manifest["documents"]:
            path = DEMO_DATA / entry["file"]
            content = path.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            (document_id,) = conn.execute(
                "INSERT INTO documents (source, source_id, title, mime_type, content_hash,"
                " allowed_principals, uploaded_by) VALUES ('upload', %s, %s, %s, %s, %s, %s)"
                " RETURNING id",
                (
                    digest,
                    entry["title"],
                    SUPPORTED_TYPES[path.suffix],
                    digest,
                    [f"group:{group}" for group in entry["groups"]],
                    uploaded_by,
                ),
            ).fetchone()  # type: ignore[misc]
            conn.execute("INSERT INTO document_blobs VALUES (%s, %s)", (document_id, content))
            document_ids.append(document_id)

    log.info("Seeding %d demo documents", len(document_ids))
    for document_id in document_ids:
        ingest(pool, document_id, embedding_model)
    return len(document_ids)
