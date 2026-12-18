"""Turn a stored document into passages: Docling parse, heading-aware chunks, embeddings.

Runs in the background after upload (shortcut(M3): FastAPI BackgroundTasks in the API process;
M3 moves ingestion to a procrastinate worker). The outcome is always written to the document
row: `ready` with passages, or `failed` with a reason and no passages.
"""

import io
import logging
from functools import cache
from uuid import UUID

from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from docling_core.types.io import DocumentStream
from psycopg_pool import ConnectionPool

from app import providers

log = logging.getLogger(__name__)

# Upload extension -> stored mime type (FR-001)
SUPPORTED_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".html": "text/html",
    ".md": "text/markdown",
    ".txt": "text/plain",
}
# Docling picks its parser from the file name; plain text is parsed as Markdown (research R7)
DOCLING_EXTENSIONS = {mime: ext for ext, mime in SUPPORTED_TYPES.items()} | {"text/plain": ".md"}

TOKENIZER_MODEL = "BAAI/bge-m3"  # matches the default embedding model's tokenizer
MAX_TOKENS = 512
EMBED_BATCH = 32


@cache
def _converter() -> DocumentConverter:
    # shortcut(M3): OCR off, so scanned PDFs fail with a reason instead of being read
    pdf = PdfFormatOption(pipeline_options=PdfPipelineOptions(do_ocr=False))
    return DocumentConverter(format_options={InputFormat.PDF: pdf})


@cache
def _chunker() -> HybridChunker:
    tokenizer = HuggingFaceTokenizer.from_pretrained(TOKENIZER_MODEL, max_tokens=MAX_TOKENS)
    return HybridChunker(tokenizer=tokenizer)


def _parse(title: str, mime_type: str, content: bytes) -> list[tuple[str, str, int | None]]:
    """(heading_path, text, page) per passage. Raises ValueError with a user-facing reason."""
    source = DocumentStream(name=title + DOCLING_EXTENSIONS[mime_type], stream=io.BytesIO(content))
    result = _converter().convert(source, raises_on_error=False)
    if result.status not in (ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS):
        detail = "; ".join(error.error_message for error in result.errors)
        raise ValueError(f"The file could not be parsed ({detail or result.status.value}).")

    chunker = _chunker()
    passages = []
    for chunk in chunker.chunk(result.document):
        items = chunk.meta.doc_items  # type: ignore[attr-defined]
        page = items[0].prov[0].page_no if items and items[0].prov else None
        headings = chunk.meta.headings or []  # type: ignore[attr-defined]
        passages.append((" > ".join(headings), chunker.contextualize(chunk), page))
    if not passages:
        raise ValueError(
            "No extractable text. Scanned documents need OCR, which is not supported yet."
        )
    return passages


def ingest(pool: ConnectionPool, document_id: UUID, embedding_model: str) -> None:
    """Parse, chunk and embed one document, then replace its passages in one transaction."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT d.title, d.mime_type, b.content FROM documents d"
            " JOIN document_blobs b ON b.document_id = d.id WHERE d.id = %s",
            (document_id,),
        ).fetchone()
    if row is None:  # deleted before ingestion started
        return
    title, mime_type, content = row

    try:
        passages = _parse(title, mime_type, content)
        texts = [text for _, text, _ in passages]
        embeddings = [
            vector
            for start in range(0, len(texts), EMBED_BATCH)
            for vector in providers.embed(texts[start : start + EMBED_BATCH])
        ]
    except Exception as error:
        log.exception("Ingestion failed for document %s", document_id)
        if isinstance(error, ValueError):
            reason = str(error)
        elif isinstance(error, providers.ProviderError):
            # SDK messages can echo keys or URLs; documents.error is returned by the API
            reason = (
                "The embedding provider could not be reached or rejected the request."
                " Check the embedding provider settings."
            )
        else:
            reason = f"Processing failed: {error}"
        with pool.connection() as conn:
            conn.execute(
                "UPDATE documents SET status = 'failed', error = %s WHERE id = %s",
                (reason, document_id),
            )
        return

    with pool.connection() as conn, conn.transaction():
        conn.execute("DELETE FROM chunks WHERE document_id = %s", (document_id,))
        with conn.cursor() as cursor:
            # allowed_principals is copied from the document in the same statement, so a
            # passage never exists with permissions other than its document's
            cursor.executemany(
                "INSERT INTO chunks (document_id, ordinal, heading_path, text, page, embedding,"
                " allowed_principals)"
                " SELECT id, %s, %s, %s, %s, %s::vector, allowed_principals"
                " FROM documents WHERE id = %s",
                [
                    (ordinal, heading_path, text, page, embedding, document_id)
                    for ordinal, ((heading_path, text, page), embedding) in enumerate(
                        zip(passages, embeddings, strict=True)
                    )
                ],
            )
        conn.execute(
            "UPDATE documents SET status = 'ready', error = NULL, embedding_model = %s"
            " WHERE id = %s",
            (embedding_model, document_id),
        )
        conn.execute(
            "INSERT INTO index_meta (embedding_model, embedding_dim) VALUES (%s, %s)"
            " ON CONFLICT (id) DO NOTHING",
            (embedding_model, len(embeddings[0])),
        )
