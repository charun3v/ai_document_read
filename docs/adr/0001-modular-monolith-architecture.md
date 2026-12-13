# ADR-0001: Modular Monolith Core with Separated Worker & Inference Tiers

- **Status:** Accepted
- **Date:** 2026-12-12

## Context
AI-CDIS must serve multiple independent hospital Django applications reliably with ~100 concurrent users on a hospital LAN, while isolating heavy OCR/LLM workloads.

## Decision
Implement AI-CDIS Core as a **Django 5.2 LTS + DRF modular monolith** backed by **PostgreSQL 16+**, paired with **Celery + Valkey** separated into dedicated worker queues (`ocr_queue`, `llm_queue`) and an isolated local **Ollama/vLLM** inference endpoint.

## Consequences
- **Positive:** Single ACID database for document state, extractions, and audit logs; simple deployment; independent scaling of OCR/LLM workers when needed.
- **Negative:** Requires disciplined module boundaries inside `apps/` so components remain extractable later if throughput demands microservices.
