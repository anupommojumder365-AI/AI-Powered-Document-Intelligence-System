# Architecture and data model

```mermaid
flowchart LR
    U[Browser: batch / status / search / review] --> W[Next.js same-origin proxy]
    W --> A[FastAPI with workspace bearer key]
    A --> F[(Private disk volume: local only)]
    A --> P[(PostgreSQL + pgvector + hosted source bytes)]
    P -->|FOR UPDATE SKIP LOCKED / renewable lease| J[Python worker]
    F --> J
    J --> D[PyMuPDF / Tesseract / Workbook readers]
    D --> X[Conservative extraction + ML label mapping + Decimal validations]
    X --> E[Offline BGE embeddings]
    E --> P
    A -->|supplier + invoice number cross-check| P
```

```mermaid
erDiagram
  DOCUMENTS ||--o{ INVOICES : extracts
  DOCUMENTS ||--o{ EVENTS : audits
  DOCUMENTS ||--o| DOCUMENT_SOURCES : hosted_original
  DOCUMENT_SOURCES {
      uuid document_id PK,FK
      bytea payload
  }
  DOCUMENTS {
      uuid id PK
      uuid batch_id
      text digest
      text state
      integer attempts
      uuid lease
      timestamptz lease_until
      text extracted_text
  }
  INVOICES {
      bigint id PK
      uuid document_id FK
      int sequence
      int revision
      text identity
      jsonb result
      jsonb issues
      tsvector search_vector
      vector embedding
  }
  EVENTS {
      bigint id PK
      uuid document_id FK
      text kind
      jsonb detail
      timestamptz happened_at
  }
```

The version-one schema is in `engine/schema.sql`. Source blobs are private disk files named with generated UUIDs when running locally; hosted Vercel persists them in `document_sources` bytea rows in Sunshine’s isolated schema. The worker commits extraction, validation, vector indexing, status and the processing audit together; lease checks prevent stale workers from overwriting newer attempts. A two-attempt cap applies to expired running leases. A normal parser failure stays visible until a reviewer chooses retry. Corrections use optimistic revision checks and record the previous value and evidence.

PostgreSQL combines a durable queue with data and search storage without introducing a separate Redis service. Keyword retrieval uses a GIN-indexed generated tsvector; semantic retrieval uses cosine distance and an HNSW index. There is no destructive operation exposed in the API. Reruns need testing on a dedicated database. Next.js satisfies the required frontend and proxies to a long-lived API, which keeps credentials and document processing on the server.
