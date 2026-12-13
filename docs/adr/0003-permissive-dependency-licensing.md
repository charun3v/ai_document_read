# ADR-0003: Permissive Dependency Licensing (PDF & Message Broker)

- **Status:** Accepted (Confirmed by Project Owner)
- **Date:** 2026-12-12

## Context
PyMuPDF uses GNU AGPLv3 (requiring commercial licensing or network-service source disclosure), and Redis 7.4+/8 uses RSALv2/SSPLv1/AGPLv3.

## Decision
- Use **`pypdfium2` (Apache-2.0/BSD-3) + `pdfplumber` (MIT) + `pypdf` (BSD-3)** for PDF text extraction and page rendering instead of PyMuPDF.
- Use **Valkey (BSD-3-Clause)** as the Celery broker and result backend instead of Redis 7.4+/8.
- Evaluate Apache-2.0 LLMs (**Qwen2.5/Qwen3**) alongside **MedGemma** (governed by Google HAI-DEF Terms of Use, subject to institutional compliance review).

## Consequences
- **Positive:** Avoids viral copyleft/source-available licensing surprises in multi-app hospital deployment.
- **Negative:** `pypdfium2` + `pdfplumber` may be marginally slower than PyMuPDF on massive PDFs; benchmarked in Phase 1/2.
