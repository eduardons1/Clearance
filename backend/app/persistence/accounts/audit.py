"""Account-event rows. Document content is never stored here."""

from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb


def record_audit(
    conn: Any,
    *,
    action: str,
    actor_id: UUID | None = None,
    target_id: UUID | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        "INSERT INTO audit_log (actor_id, action, target_id, detail) VALUES (%s, %s, %s, %s)",
        (actor_id, action, target_id, Jsonb(detail) if detail is not None else None),
    )
