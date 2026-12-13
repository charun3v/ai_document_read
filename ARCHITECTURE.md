# Architecture — AI-CDIS

## 1. Architectural Pattern: Modular Monolith + Separate Worker & Inference Tiers

AI-CDIS is structured as a **Django modular monolith** backed by **PostgreSQL 16+** and **Celery + Valkey** workers, communicating with an isolated **local LLM/VLM inference node** (Ollama in dev/pilot; vLLM in high-throughput production).

```text
[Source Hospital Django Apps: Paediatric MDT | Adult MDT | EBRT | Brachy | Staging | Registration]
        │   (ai_cdis_client SDK: short timeouts + local outbox + circuit breaker)
        ▼   HTTPS + Service JWT + HMAC-SHA256
[Nginx Reverse Proxy] ──► [AI-CDIS Django/DRF API & Admin] ──► [PostgreSQL 16+ (JSONB + Append-Only Audit)]
                                    │
                                    ▼
                          [Valkey Broker]
                           ├── ocr_queue  (CPU/GPU preprocessing, Docling/PaddleOCR/Tesseract)
                           └── llm_queue  (Schema-guided extraction -> Local Ollama/vLLM LAN node)
```

## 2. Core Boundaries

| Component | Owns | Does NOT Own |
| :--- | :--- | :--- |
| **Source Hospital App (e.g., Paediatric MDT)** | Master patient clinical tables, original uploaded files, final clinical validation/persistence, UI forms | OCR pipelines, LLM prompts, cross-app extraction cache |
| **AI-CDIS Core Service** | Document registry, derived page/OCR artifacts, segments, canonical extractions, validation flags, identity checks, review audit trail | Source app clinical tables, direct SQL access to hospital DBs |
| **Local Inference Node** | Model weights and stateless text/vision completion endpoints | Persistent PHI storage, database queries, external network access |

## 3. Incorporated Design Enhancements

1. **Paediatric MDT Pilot Safeguards:** Age/sex-aware paediatric reference ranges (`patient_age_at_test`, `reported_reference_range_low/high`) and guardian/neonatal name matching (`B/o`, `Master`, `Baby`, age-in-months/days).
2. **Table-First Deterministic Lab Extraction:** Digital LIS tables are parsed deterministically (`pdfplumber` geometry + unit rules) before falling back to LLMs.
3. **In-House vs. Outside Provenance:** Distinguishes outside pathology/imaging from institutional slide reviews and amended reports.
4. **Disease-Site Context Hint:** Optional `disease_site_hint` / `clinical_context` at registration/preview to select disease-specific schemas.
5. **Backward-Compatible SDK (`ai_cdis_client`):** Targets Python 3.10–3.13 and Django 4.2 LTS / 5.x with minimal dependencies.
6. **Synthetic Demo Host (`tests/demo_host/`):** Allows full integration testing before touching live Paediatric MDT code.
7. **Zero-Downtime Key Rotation & Rate Limits:** Dual active API secrets per registered app and per-app queue quotas.
8. **Built-in Evaluation Harness:** Golden-dataset CLI benchmark (`evaluate_extraction`) starting in Phase 2.
