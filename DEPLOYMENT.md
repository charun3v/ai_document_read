# Deployment Guide — AI-CDIS

## 1. Local Development (Windows / macOS) — All Inside Project Folder

Per project convention, Python dependencies (`.venv/`), runtime artifacts (`./local_data/`), and container volumes (`./local_data/postgres`, `./local_data/valkey`) reside inside the project folder and are excluded from Git.

### Prerequisites (System Tools)
1. **Python 3.12** (alongside existing Python versions, invoked via `py -3.12`).
2. **Docker Desktop** (recommended for Valkey & PostgreSQL 16 via `docker compose up -d`), or native PostgreSQL 16 + Valkey on WSL2.
3. **Ollama** (local LLM runtime on `http://127.0.0.1:11434`) for Phase 2+.
4. **Tesseract OCR** (optional lightweight fallback).

> **Dev Hardware Note:** On a 4 GB VRAM GPU (e.g., GTX 1650), use 3B–4B quantized models (`qwen2.5:3b` / `gemma3:4b`) in Ollama during development; larger 14B–32B models target the dedicated production GPU server.

## 2. Hospital LAN Production Target (Ubuntu Linux)

- **App & DB Server:** Ubuntu LTS, Nginx TLS reverse proxy, Gunicorn + Django 5.2, PostgreSQL 16+ (daily encrypted backups + tested restore drills), Valkey 8, Celery workers (`ocr_queue`, `llm_queue`), encrypted artifact filesystem.
- **Inference Server:** Dedicated Ubuntu GPU workstation/server on isolated hospital LAN running vLLM with continuous batching and JSON-schema guided decoding.
- **Hardware Sizing Rule:** Benchmark actual Phase 2/4 throughput before purchasing production GPUs.
