# Verification log

| Check | Expected | Evidence |
|---|---|---|
| 01 · digital PDF ↔ XLSX smoke | PDF 105.00, Excel 109.00, mismatch | `01-smoke.txt` |
| 02 · parsing, ML & validation | OCR scans and images, multiple TIFF frames and workbook sheets, handle corrupt files, flag ambiguous labels, detect PDF line disagreement | `02-formats.txt` |
| 03 · live REST/worker/database | Auth refusal, 202 jobs, PDF/PDF and PDF/Excel comparisons, exact duplicate, audit, stale revision refusal, retry failure, keyword and BGE search | `03-http.txt` |
| 04 · production frontend compilation | Optimized Next.js build succeeds | `04-next-build.txt` |
| 05 · actual browser | Unlock, batch, review, correction, keyword/semantic search, narrow viewport, lock | `05-browser.txt`, recorded walkthrough |
| 06 · labeled synthetic evaluation | Ground-truth accuracy, job outcomes, elapsed times and 1,000-page digital run | `evaluation.json`, `06-evaluation.txt` |

## Problems found during verification

- Local services in separate sandbox commands use separate loopback namespaces. Starting PostgreSQL, worker, API, frontend and verification client in the same command fixed the test-infrastructure connection failure.
- Next.js rejected the generated CommonJS package type for JSX modules; removing that package setting fixed the optimized build.
- The system Chromium launcher pointed to a missing browser binary. The first replacement also failed in single-process mode. A real headless Chromium binary with a writable profile/cache in normal multiprocess mode worked. The framework also emitted a second hidden alert role; scoped the auth assertion to the actual visible access-denied text.
- Initial line-item score was 21/36 because the evaluation compared numeric strings verbatim (e.g. `50.00` vs `50`). It now compares financial fields as Decimal values, the same numerical criterion used by reconciliation. The fixture, candidates and model outputs were unchanged by the scoring fix.
- Docker engine, external staging access, real customer documents and real heavy OCR throughput were not part of the local verification. The intentionally unreadable fixture still fails both first processing and manual retry, as expected.

Final local run: 8 pipeline test methods, 2 live REST test methods, one desktop/mobile browser scenario and one labeled evaluation passed. The recorded browser walkthrough is a separate MP4 deliverable (49 seconds, captions; no narration).
