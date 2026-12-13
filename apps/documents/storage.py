"""Protected local artifact storage helpers (never exposed via public media URLs)."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from django.conf import settings


def _safe_artifact_path(rel_path: str) -> Path:
    base = Path(settings.AICDIS_ARTIFACT_DIR).resolve()
    target = (base / rel_path).resolve()
    if base not in target.parents and target != base:
        raise ValueError("Unsafe artifact path traversal rejected.")
    return target


def save_artifact_bytes(document_id: UUID, filename: str, data: bytes) -> str:
    """Persist bytes under AICDIS_ARTIFACT_DIR/<document_id>/<filename> and return rel_path."""
    safe_name = Path(filename).name
    rel_path = f"{document_id}/{safe_name}"
    target = _safe_artifact_path(rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return rel_path


def read_artifact_bytes(rel_path: str) -> bytes:
    """Read stored bytes securely from AICDIS_ARTIFACT_DIR."""
    target = _safe_artifact_path(rel_path)
    return target.read_bytes()
