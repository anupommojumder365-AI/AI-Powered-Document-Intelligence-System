# AI-Powered Document Intelligence System
**Care Guide BD AI Engineer assessment · local document intelligence**

Upload invoices in batches, extract source-backed fields, flag errors and duplicates, reconcile PDF↔PDF and PDF↔Excel, make audited corrections, and search by keyword or meaning. This is a private, single-workspace assessment build. It does not send mail, connect to an accounting system, or process real customer data.

## Try the hosted demo

Open the [live assessment app](https://ai-powered-document-intelligence-sy-rust.vercel.app/). No Vercel account is required; the candidate shares the workspace key separately. Use the synthetic examples under `demo-data/`, not real invoices. To see reconciliation, upload the invoice PDF and Excel reference together (105.00 versus 109.00), then correct the Excel total to 105.00 to see the result change to **Match**.

[Final labeled results](evidence/final-evaluation.json) · [Hosted format checks](evidence/hosted-formats.json) · [Architecture](ARCHITECTURE.md) · [AI disclosure](AI_DISCLOSURE.md)

The tested Vercel release used source revision `853312d`. This public snapshot packages that implementation with reviewer instructions and synthetic evidence. On the labeled local set, 72/72 invoice fields and 36/36 line-item fields matched; eight files completed and one deliberately corrupt file failed as expected. On Vercel, five formats completed and 40/40 fields matched. These synthetic results do not establish real-world or sustained production accuracy.

## Run locally (Docker Compose)

Requires Docker with Compose v2, an internet connection on first build (dependencies and the embedding model), and enough disk for images, models, and uploads. The application performs inference locally after setup.

```sh
python3 scripts/setup_env.py
docker compose up --build
```

Open **http://127.0.0.1:3000** and enter your local `DOC_API_TOKEN` from `.env`. Do not share the token or commit `.env`. In the supplied `demo-data/` folder, upload the invoice PDF and Excel reference together. Expected: 105.00 versus 109.00. Open the Excel entry, set total to 105.00 with a reason, save, and verify the comparison becomes **Match**. Upload the PDF reference at 106.00 for a PDF↔PDF discrepancy, the scanned invoice for OCR, and the bad fixture for failed-job retry. Search by invoice number or switch to semantic search and enter “office stationery.” Stop with `docker compose down`; retaining volumes preserves data. Do not use the reset/deletion option unless you intend to erase local data.

Compose is supplied, but Docker was unavailable in the verification environment. The same app components were started natively and verified against a real PostgreSQL 16.2 server with pgvector and a production-built Next.js frontend.

## Native setup and tests

Install Python 3.12, Node 24, PostgreSQL 16 with pgvector, Tesseract 5 with English data, and optionally Chromium plus ffmpeg for the recorded browser test. Create a **dedicated** local database with permissions to install the vector extension. Use a random development key, a private writable data directory, and the same model config in API and worker:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-test.txt
export DATABASE_URL='postgresql://your_local_user:your_local_password@127.0.0.1:5432/your_dedicated_db'
export DOC_API_TOKEN="$(python -c 'import secrets;print(secrets.token_urlsafe(36))')"
export DOC_DATA_DIR="$PWD/.run/uploads" DOC_MODEL_CACHE="$PWD/.run/model"
DOC_EMBED_OFFLINE=0 python -c "from engine.semantic import encoder; print(len(next(encoder().embed(['invoice']))))"
export HF_HUB_OFFLINE=1
python -m unittest -v tests.test_smoke tests.test_formats tests.test_audit_regression
node --test tests/workspace.mjs
python -m engine.worker & worker_pid=$!
python -m uvicorn engine.api:app --host 127.0.0.1 --port 8783 & api_pid=$!
(cd web && npm ci && DOC_API_ORIGIN=http://127.0.0.1:8783 npm run build)
cp -a web/.next/static web/.next/standalone/.next/
(cd web && HOSTNAME=127.0.0.1 PORT=8782 node .next/standalone/server.js) &
web_pid=$!
python -m unittest -v tests.test_http
# Install with python -m playwright install chromium, or set CHROME_PATH to headless Chromium.
python -m tests.browser
python -m tests.evaluate
kill "$web_pid" "$api_pid" "$worker_pid"
```

Wait until the API reports startup complete and the browser server is ready before running HTTP/UI checks. The test runner writes synthetic records to the selected database and leaves them for inspection. Never serve it a production database or bind this workspace to a public interface. On a platform where the supplied tests cannot find a test font, install DejaVu Sans Mono for the synthetic OCR fixtures. Use `python -m scripts.make_demo` to regenerate the bundled inputs.

## API

Use the configured token as `Authorization: Bearer …`. Browser accesses the same routes under `/api`. Only `GET /health` is public and it returns no customer data.

| Method and endpoint | Result |
|---|---|
| POST `/documents` | Multipart repeated `files`; accepts a batch and returns IDs (202) |
| GET `/ops/health` | Authenticated queue age, leases, failures and hosted source usage; no document data |
| GET `/documents?limit=20&offset=0&batch=<uuid>` | Paginated documents and job states |
| GET `/documents/{id}` | Status, pages processed, safe error and event history |
| GET `/documents/{id}/text?offset=0&limit=4000` | Paginated extracted text |
| GET `/documents/{id}/invoices?offset=0&limit=20` | Evidence, validations, cross-document checks |
| GET `/search?q=office+stationery&mode=semantic&currency=USD` | Keyword or semantic results, optional currency filter |
| PATCH `/invoices/{id}` | Revision, reason, field/line corrections; stale writes return 409 |
| POST `/documents/{id}/reprocess` | Requeue failed jobs only (202) |

Example correction JSON: `{"revision":0,"reason":"Checked source PDF","fields":{"total":"105.00"}}`. A missing value is JSON `null`. A correction can also supply the complete `lines` list. Semantic search is ranked retrieval, not a yes/no relevance judgment.

## Evidence, assumptions, and production gates

- `evidence/` contains test outputs, measured evaluation, and observed fixes. See [Architecture](ARCHITECTURE.md) and [AI disclosure](AI_DISCLOSURE.md).
- OCR is English. The extraction grammar targets labeled invoice headers, common aliases, structured spreadsheets, and simple text table rows. Unfamiliar layouts, handwriting, and same-page mixed invoices are not validated. Sparse scans are OCR'd. If a text page contains images and key invoice fields or line items are missing, full-page OCR supplements missing fields without overriding digital values. New layouts still require validation. Spreadsheet formulas use cached values, never execution. Ambiguous dates or formats are left null for review.
- Batch limits: 16 files, 64 MiB/file, 160 MiB total; PDFs/TIFF up to 1,500 pages/frames; 100,000 workbook rows. One document's OCR runs sequentially; several workers can claim different documents with row locks and a renewable lease. A 1,000-page synthetic **digital** test is not a 1,000-page OCR or multi-tenant load test.
- The normalized supplier and number index retrieves candidates only. Automatic comparison preserves meaningful punctuation and requires verified identity fields. OCR- or ML-derived invoice numbers or suppliers require source confirmation or correction first; exact duplicate file hashes can still be flagged. Comparisons include date, customer, currency, totals, and full line tuples when both sources contain them. Missing comparison data is marked incomplete. Equal same-format invoice records or repeated source digests are marked potential duplicates, never silently deleted. The UI reports when its 25-peer comparison cap is reached.
- Local security controls: one strong workspace token, same-origin browser proxy, no-store API responses, private upload names, explicit size limits, no external inference, parameterized SQL, revision checks and audited corrections. This is **not approved for real financial documents** until per-user auth/RBAC, TLS, malware/isolation review, upload quotas and retention, backup/restore, alerts, dependency/security review, and representative load/accuracy checks are in place. A shared persistent volume is required by this deployment shape. For multi-host staging use shared storage, scoped secrets, and a private staging host with long-lived workers rather than an ephemeral frontend-only deploy.

## Hosted assessment on Vercel

Use the dedicated Vercel project, with PostgreSQL and pgvector enabled. Provision the private `doc_intelligence` schema and a scoped PostgreSQL login with USAGE and CREATE on this schema and USAGE on the pgvector extension schema. Do not grant database-level CREATE or access to unrelated data. In Production environment variables add `DATABASE_URL` (Supabase Session pooler is supported), `DOC_API_TOKEN` (a unique, high-entropy secret), and `NEXT_PUBLIC_DOC_UPLOAD_PROFILE=vercel`. The API and worker create application tables only in this private schema and store original source bytes in PostgreSQL so independently running instances share uploads. The hosted multipart cap is 3 MiB per batch and the dedicated synthetic source store is capped at 96 MiB. The local deployment retains its original larger limits. Do not send real financial records to the assessment demo.

Run `python -m scripts.stage_vercel /tmp/document-intelligence-deploy` from a clean committed checkout and deploy that directory; it separates the Next.js and container build roots. The config routes the same Vercel URL to Next.js and an HTTP API container and uses one Vercel Daemon for background OCR and processing. The Daemon runs only on a Production deployment; the application still requires its access key on all data routes. Keep Vercel Authentication enabled on the project. No other app, database, or portfolio configuration is affected.

Run `scripts/verify_hosted.py` with the protected web/API URLs and a test access key to verify separate uploads of PDF, JPG, PNG, XLSX and CSV. Use an authorized Vercel automation bypass only for automated staging checks; never include it or any workspace key in a repo or URL to reviewers.

### Operational verification before handling real records

`GET /ops/health` is a read-only authenticated probe. Configure an approved monitor to alert on warnings or sustained worker failures; no alerts or recipient connections are enabled by this build. Larger payloads need private object storage and an approved capacity policy. Keep the current private synthetic deployment separate from real customer intake until individual role access, retention/deletion policy, security controls, restoration, and representative capacity have been verified.
