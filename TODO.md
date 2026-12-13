# TODO — AI-CDIS

## Phase 0 (Completed & Verified)
- [x] Repository scaffold, `.gitignore`, `pyproject.toml`, `.env.example`, `docker-compose.yml`
- [x] Documentation baseline and ADRs 0001–0005
- [x] OpenAPI v1 draft + canonical Pydantic v2 schemas + synthetic fixtures + Phase 0 unit tests
- [x] Python 3.12 `.venv` created (`3.12.10`), deps installed, `pytest` (7/7), `ruff`, and `mypy` passed
- [ ] Commit and push Phase 0 baseline to `origin/main` (`github.com/charun3v/ai_document_read`)

## Phase 1 (Completed & Verified)
- [x] Set up Python 3.12 `.venv` inside project folder
- [x] Scaffold Django 5.2 project (`config/` and `apps/`)
- [x] Implement core models & initial migrations
- [x] Implement JWT+HMAC app auth, dual-key rotation, RBAC roles, append-only audit log
- [x] Implement document registration, validation, Celery+Valkey tasks, and PDF/OCR extraction
- [ ] Commit and push Phase 0 + Phase 1 to `origin/main`
- [ ] Start PostgreSQL 16 + Valkey 8 (or native Postgres) to verify live `migrate` & worker runtime

## Phase 2 (Next After Approval)
- [ ] Hierarchical document classifier (rule-based + local Ollama LLM fallback)
- [ ] Deterministic table-first CBC / Renal & Biochemistry extractors + Histopathology & CT LLM extractors
- [ ] Deterministic bounding-box evidence matcher + patient identity verification (`MATCHED`..`CONFIRMED_MISMATCH`)
- [ ] Built-in golden-dataset evaluation harness (`evaluate_extraction`)
