"""Upload and ingestion (FR-001, FR-003, FR-015, FR-017; data-model.md; research R7).

The test client runs BackgroundTasks before returning, so ingestion has finished when an
upload call returns. Test files are built here: python-docx and pypdfium2 come with Docling.
"""

import io
from collections.abc import Callable
from typing import Any

import docx
import psycopg
import pypdfium2
import pytest
from fastapi.testclient import TestClient

from app.config import Settings

MARKDOWN = b"""# Vacation Policy

This policy covers paid time off.

## Eligibility

New employees get 20 vacation days per year.

## Contractors

Contractors do not receive paid vacation.
"""


def docx_bytes() -> bytes:
    document = docx.Document()
    document.add_heading("Travel Policy", level=1)
    document.add_heading("Per Diem", level=2)
    document.add_paragraph("The daily allowance is 80 EUR for domestic trips.")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def pdf_without_text_bytes() -> bytes:
    """One blank page: what a scanned PDF looks like with OCR off."""
    pdf = pypdfium2.PdfDocument.new()
    pdf.new_page(595, 842)
    buffer = io.BytesIO()
    pdf.save(buffer)
    return buffer.getvalue()


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture
def director(client_for: Callable[[str], TestClient]) -> TestClient:
    return client_for("director")


def upload(
    client: TestClient, name: str, content: bytes, mime: str, groups: list[str] | None = None
) -> Any:
    return client.post(
        "/api/documents",
        files={"file": (name, content, mime)},
        data={"groups": groups or ["hr"]},
    )


def listed(client: TestClient, document_id: str) -> dict[str, Any]:
    (document,) = [d for d in client.get("/api/documents").json() if d["id"] == document_id]
    return document


def passages(database_url: str, document_id: str) -> list[tuple[Any, ...]]:
    with psycopg.connect(database_url) as conn:
        return conn.execute(
            "SELECT heading_path, page, text, allowed_principals, embedding IS NOT NULL"
            " FROM chunks WHERE document_id = %s ORDER BY ordinal",
            (document_id,),
        ).fetchall()


def test_markdown_becomes_passages_with_heading_paths(director: TestClient, settings: Settings):
    response = upload(director, "vacation-policy.md", MARKDOWN, "text/markdown")

    assert response.status_code == 201
    document = response.json()
    assert document["title"] == "vacation-policy"
    assert document["groups"] == ["hr"]
    assert listed(director, document["id"])["status"] == "ready"

    rows = passages(settings.database_url, document["id"])
    eligibility = [r for r in rows if "20 vacation days" in r[2]]
    assert len(eligibility) == 1
    heading_path, page, _, allowed_principals, has_embedding = eligibility[0]
    assert heading_path == "Vacation Policy > Eligibility"
    assert page is None  # Markdown has no pages
    assert allowed_principals == ["group:hr"]
    assert has_embedding


def test_docx_becomes_passages_with_heading_paths(director: TestClient, settings: Settings):
    response = upload(director, "travel.docx", docx_bytes(), DOCX_MIME)

    assert response.status_code == 201
    document_id = response.json()["id"]
    assert listed(director, document_id)["status"] == "ready"
    rows = passages(settings.database_url, document_id)
    per_diem = [r for r in rows if "80 EUR" in r[2]]
    assert len(per_diem) == 1
    assert per_diem[0][0] == "Travel Policy > Per Diem"


def test_identical_bytes_return_the_existing_document(director: TestClient, settings: Settings):
    first = upload(director, "vacation-policy.md", MARKDOWN, "text/markdown")
    second = upload(director, "copy-of-vacation.md", MARKDOWN, "text/markdown")

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["duplicate"] is True
    with psycopg.connect(settings.database_url) as conn:
        assert conn.execute("SELECT count(*) FROM documents").fetchone() == (1,)


def test_unsupported_type_is_rejected_with_the_supported_list(director: TestClient):
    response = upload(director, "photo.png", b"\x89PNG\r\n\x1a\n", "image/png")

    assert response.status_code == 415
    assert ".docx" in response.text and ".md" in response.text


def test_file_over_50_mb_is_rejected(director: TestClient):
    too_big = b"a" * (50 * 1024 * 1024 + 1)
    response = upload(director, "huge.md", too_big, "text/markdown")

    assert response.status_code == 413


def test_pdf_without_text_layer_fails_with_a_reason(director: TestClient, settings: Settings):
    response = upload(director, "scan.pdf", pdf_without_text_bytes(), "application/pdf")

    assert response.status_code == 201
    document = listed(director, response.json()["id"])
    assert document["status"] == "failed"
    assert document["error"]
    assert passages(settings.database_url, document["id"]) == []


def test_delete_removes_blob_and_passages(director: TestClient, settings: Settings):
    document_id = upload(director, "vacation-policy.md", MARKDOWN, "text/markdown").json()["id"]
    assert passages(settings.database_url, document_id)

    assert director.delete(f"/api/documents/{document_id}").status_code == 204

    with psycopg.connect(settings.database_url) as conn:
        for table in ("documents", "document_blobs", "chunks"):
            column = "id" if table == "documents" else "document_id"
            count = conn.execute(
                f"SELECT count(*) FROM {table} WHERE {column} = %s".encode(), (document_id,)
            ).fetchone()
            assert count == (0,), table
