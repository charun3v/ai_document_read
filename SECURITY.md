# Security & Patient Confidentiality — AI-CDIS

## 1. Threat Model & Non-Negotiables

- **Local Hospital LAN Only:** No patient-identifiable data leaves the institutional network. External AI endpoints are disallowed by default.
- **Prompt Injection Defense:** Uploaded clinical documents are treated as untrusted input. Text sent to local LLMs is wrapped in nonce-tagged data delimiters, LLMs have **zero tool/SQL/network access**, and outputs are constrained to strict JSON Schemas and verified against actual document text/coordinates.
- **PHI Logging Hygiene:** Application logs (`structlog`) strip/redact patient names, UHIDs, DOBs, and raw clinical text. Only UUIDs, correlation IDs, status codes, and timings appear in operational logs.
- **Zero PHI in Git:** `.gitignore` blocks `.env`, `local_data/`, and document/image binaries outside `tests/fixtures/synthetic/`.

## 2. Access Control & Authorization

- **Two-Layer Auth:** Registered application authentication (Bearer JWT + HMAC-SHA256 with dual-secret rotation) + acting clinical user role/permission claims (`FRONT_DESK`, `NURSING`, `RESIDENT`, `CONSULTANT`, `ADMIN`).
- **Least Privilege Enforcement:**
  - `FRONT_DESK` / `NURSING`: register uploads, view upload status, edit non-clinical upload metadata; backend **rejects** clinical approval requests (`403 Forbidden`).
  - `RESIDENT`: review and approve designated routine fields; escalate critical discrepancies.
  - `CONSULTANT`: approve high-risk fields, resolve identity/diagnosis conflicts, approve amended records.
  - `ADMIN`: manage schemas/models/applications; administrative role does **not** grant unrestricted PHI read access.
- **No Unauthenticated Media URLs:** Evidence page images use short-lived, single-document signed tokens bound to the requesting app/user scope.

## 3. Upload Hardening

- Magic-byte MIME verification (`pypdf`, `Pillow`, file signatures) independent of filename extension.
- Configurable max upload size (`AICDIS_MAX_UPLOAD_MB=50`) and page caps.
- Password-protected PDFs detected immediately and flagged cleanly without brute-force attempts.
- Optional ClamAV socket scan prior to document parsing.
