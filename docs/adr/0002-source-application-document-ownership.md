# ADR-0002: Source-Application Document Ownership (Model A)

- **Status:** Accepted (Confirmed by Project Owner)
- **Date:** 2026-12-12

## Context
Hospital applications (Paediatric MDT, Adult MDT, EBRT, Brachytherapy, Registration) already own or will own patient document uploads.

## Decision
Adopt **Model A (Source-Application Ownership)**. Source apps persist original uploads in their own protected storage first, then register metadata and a short-lived retrieval reference (or streamed upload) with AI-CDIS. AI-CDIS stores derived processing artifacts (OCR payloads, normalized page PNGs) and retains a `storage_mode` field to allow future Model B support without breaking APIs.

## Consequences
- **Positive:** Zero single point of failure; if AI-CDIS is offline, source apps retain 100% of original documents and continue normal clinical operation.
- **Negative:** Source apps expose a single authenticated, short-lived internal fetch endpoint (provided by `ai_cdis_client`).
