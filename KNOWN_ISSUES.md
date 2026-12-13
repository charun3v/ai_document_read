# Known Issues & Environment Notes

1. **Host Default Python (`3.15.2`) vs Project `.venv` (`3.12.10`):** Resolved for the project by creating `.venv` with `py -3.12`. Always invoke `.\.venv\Scripts\python.exe` (or enable PowerShell script execution via `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` before running `Activate.ps1`).
2. **Local Infrastructure Pending Setup:** `ollama 0.40.22` is installed, while `docker` (for PostgreSQL 16 + Valkey containers) and `psql` are not yet on `PATH`. Required before running Phase 1 services/migrations.
3. **Dev GPU VRAM (4 GB GTX 1650):** Limits local Ollama inference in dev to 3B–4B quantized models in VRAM (or slower CPU-offloaded 7B models). Production deployment should benchmark on a dedicated GPU host before procurement.
4. **Celery on Native Windows Dev:** Celery 5.x requires `--pool=solo` on native Windows (or running workers inside Docker/WSL2). Production runs on Ubuntu Linux with prefork workers.
