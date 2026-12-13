# API Specification — AI-CDIS REST API v1

Base path: `/api/v1/`
Machine-readable draft: [docs/openapi/v1.yaml](docs/openapi/v1.yaml)

## 1. Authentication & Security Headers

Every service-to-service request must include:
- `Authorization: Bearer <service-jwt>` (short-lived JWT issued to `RegisteredApplication`)
- `X-App-Id: <app_code>` (e.g., `paediatric_mdt`)
- `X-Timestamp: <unix-epoch-seconds>` (rejected if drift > 300s)
- `X-Signature: <hex HMAC-SHA256(secret, method + path + timestamp + body_sha256)>`
- `X-Correlation-Id: <uuid4>`
- `Idempotency-Key: <uuid4>` (required on `POST /reviews/` and `POST /integration-receipts/`, supported on `register/`)

## 2. Standard Error Envelope

```json
{
  "error": {
    "code": "PATIENT_IDENTITY_CONFLICT",
    "message": "Uploaded document identifiers conflict with selected patient UHID.",
    "correlation_id": "550e8400-e29b-41d4-a716-446655440000",
    "details": {
      "identity_status": "CONFIRMED_MISMATCH"
    }
  }
}
```

## 3. Core Endpoints

1. `POST /api/v1/documents/register/` — Register uploaded document metadata + retrieval token/stream.
2. `POST /api/v1/documents/{document_id}/process/` — Trigger or retry asynchronous processing.
3. `GET /api/v1/documents/{document_id}/status/` — Retrieve ingestion, processing, review, and identity statuses + simple user label.
4. `GET /api/v1/documents/{document_id}/segments/` (and `PATCH`) — Retrieve or manually adjust logical document segments.
5. `GET /api/v1/documents/{document_id}/extractions/` — Retrieve canonical observations, validation flags, and evidence links.
6. `GET /api/v1/patients/{uhid}/available-extractions/` — Retrieve authorized verified/ready extractions for a patient.
7. `POST /api/v1/population-preview/` — Map canonical concepts to target application form fields and detect draft/DB conflicts.
8. `POST /api/v1/reviews/` — Record human verification actions (accept, edit, reject, escalate) with lock validation.
9. `POST /api/v1/integration-receipts/` — Confirm destination application PostgreSQL commit succeeded.
10. `GET /api/v1/documents/{document_id}/evidence/` — Retrieve short-lived page image URLs and coordinate highlight boxes.
11. `GET /api/v1/documents/{document_id}/audit/` — Retrieve authorized append-only audit trail.
12. `GET /api/v1/health/` — Service readiness across PostgreSQL, Valkey, Celery workers, and local inference node.
