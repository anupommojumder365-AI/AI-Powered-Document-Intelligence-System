# AI and development disclosure

OpenAI Codex assisted with planning, code, test fixtures, documentation, debugging and the demo walkthrough. The author should independently review the code, explain trade-offs, and disclose this assistance in the hiring submission. Tests and timings in `evidence/` were run against the local implementation; they are not model-estimated results.

## Runtime AI

- Tesseract's English LSTM model handles OCR. Digital PDF text and spreadsheet values go through conservative, source-preserving parsers.
- Ambiguous candidate labels run through a local scikit-learn TF–IDF character n-gram nearest-label classifier. Its training examples are the alias vocabulary in `engine/extract.py`. The classifier selects a field name, not its value; minimum similarity and lead over the runner-up are enforced, and any accepted ML-assisted value is flagged for human review. No label match means no inferred value.
- Semantic search uses the pretrained BAAI BGE small English model via FastEmbed and PostgreSQL pgvector cosine similarity. The default model is downloaded once during setup and runs locally. Uploaded content is not sent to a provider. The optional explicit `domain-v1` fallback is a deterministic domain concept encoder, not the pretrained model; switch only with a new database or a deliberate reindex.

## Prompts

No generative inference prompt, LLM credentials or hosted OCR service is used at runtime. Representative development instruction: build the invoice assessment step by step, use synthetic fixtures, and report actual rather than assumed results after every stage. No private system or developer instructions are included.
