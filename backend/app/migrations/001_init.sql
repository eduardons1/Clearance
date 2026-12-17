-- M0 schema (docs/specs/001-permission-aware-rag/data-model.md).
-- Access rule: a row is readable when its allowed_principals overlap the user's principals
-- (`allowed_principals && $principals`). An empty array is visible to nobody.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS schema_migrations (
    filename   text PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE documents (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source             text NOT NULL,
    source_id          text NOT NULL,
    title              text NOT NULL,
    mime_type          text NOT NULL,
    content_hash       text NOT NULL,
    allowed_principals text[] NOT NULL,
    status             text NOT NULL DEFAULT 'processing'
                       CHECK (status IN ('processing', 'ready', 'failed')),
    error              text,
    embedding_model    text,
    uploaded_by        text NOT NULL,
    created_at         timestamptz NOT NULL DEFAULT now(),
    -- identical bytes from the same source map to one document (FR-017)
    UNIQUE (source, source_id)
);

CREATE TABLE document_blobs (
    document_id uuid PRIMARY KEY REFERENCES documents (id) ON DELETE CASCADE,
    content     bytea NOT NULL
);

CREATE TABLE chunks (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id        uuid NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    ordinal            int NOT NULL,
    heading_path       text NOT NULL DEFAULT '',
    text               text NOT NULL,
    page               int,
    tsv                tsvector GENERATED ALWAYS AS
                       (to_tsvector('simple', heading_path || ' ' || text)) STORED,
    embedding          vector(1024) NOT NULL,
    -- copy of documents.allowed_principals, written in the same transaction, so the
    -- retrieval query filters chunks without a join
    allowed_principals text[] NOT NULL
);

CREATE INDEX chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);
CREATE INDEX chunks_allowed_principals_idx ON chunks USING gin (allowed_principals);
CREATE INDEX chunks_document_id_idx ON chunks (document_id);

-- Single row: the embedding model the index was built with (FR-016)
CREATE TABLE index_meta (
    id              boolean PRIMARY KEY DEFAULT true CHECK (id),
    embedding_model text NOT NULL,
    embedding_dim   int NOT NULL
);

CREATE TABLE conversations (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner      text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE messages (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id     uuid NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    role                text NOT NULL CHECK (role IN ('user', 'assistant')),
    content             text NOT NULL,
    standalone_question text,
    citations           jsonb,
    not_found           boolean,
    created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX messages_conversation_id_idx ON messages (conversation_id, created_at);
