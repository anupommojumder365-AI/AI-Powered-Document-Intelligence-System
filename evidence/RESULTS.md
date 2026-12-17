# Final local evaluation

- Invoice field exact-value agreement: **72/72**.
- Line item exact-value agreement: **36/36**.
- Job outcomes: **8/9 completed; 1/9 failed** on the intentionally corrupt PDF. All 9 expected outcomes matched.
- Large digital-PDF run: **1000 pages, 1000 invoices, 7.377 seconds** from HTTP upload through querying the worker result.
- Observed on a local CPU runner using synthetic data. Accuracy is not representative of unseen real invoices. This does not validate 1,000-page OCR performance or concurrent load.
