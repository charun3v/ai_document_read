# Administrator Guide — AI-CDIS (Draft)

*(Expanded in Phase 1–3 alongside the Django Admin / Configuration Console.)*

Administrators manage:
- Registered hospital applications (`RegisteredApplication`) and dual-secret key rotation
- Hierarchical document types (`DocumentType`)
- Versioned extraction schemas (`Draft -> Testing -> Approved -> Active -> Deprecated -> Archived`)
- Local inference model registry (`ModelRegistry`) and timeouts
- Celery queue health (`ocr_queue`, `llm_queue`) and failed-job recovery
- Extraction accuracy & human correction analytics (without unrestricted PHI browsing)
