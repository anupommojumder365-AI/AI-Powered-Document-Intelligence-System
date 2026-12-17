CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS documents (
 id uuid PRIMARY KEY, batch_id uuid NOT NULL, name text NOT NULL, ext text NOT NULL,
 digest text NOT NULL, size_bytes bigint NOT NULL, state text NOT NULL DEFAULT 'queued'
 CHECK (state IN ('queued','processing','completed','failed')),
 pages_processed integer NOT NULL DEFAULT 0, attempts integer NOT NULL DEFAULT 0,
 lease uuid, lease_until timestamptz, error text, extracted_text text,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS documents_queue ON documents(state,created_at);
CREATE INDEX IF NOT EXISTS documents_digest ON documents(digest);
CREATE TABLE IF NOT EXISTS invoices (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
 sequence integer NOT NULL, revision integer NOT NULL DEFAULT 0,
 identity text, result jsonb NOT NULL, issues jsonb NOT NULL, search_text text NOT NULL,
 search_vector tsvector GENERATED ALWAYS AS (to_tsvector('simple',search_text)) STORED,
 embedding vector(384) NOT NULL, UNIQUE(document_id,sequence)
);
CREATE INDEX IF NOT EXISTS invoice_identity ON invoices(identity);
CREATE INDEX IF NOT EXISTS invoice_keywords ON invoices USING gin(search_vector);
CREATE INDEX IF NOT EXISTS invoice_embeddings ON invoices USING hnsw(embedding vector_cosine_ops);
CREATE TABLE IF NOT EXISTS events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 document_id uuid NOT NULL REFERENCES documents(id),
 kind text NOT NULL, detail jsonb NOT NULL DEFAULT '{}',
 happened_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS events_document ON events(document_id,id DESC);


CREATE TABLE IF NOT EXISTS document_sources (
 document_id uuid PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
 payload bytea NOT NULL
);
REVOKE ALL ON document_sources FROM PUBLIC;
