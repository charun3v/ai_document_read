"""Resilient outbox helper so host uploads always succeed even when AI-CDIS is offline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from ai_cdis_client.client import AICDISClient, AICDISUnavailableError


@dataclass
class OutboxEntry:
    source_doc_id: str
    master_patient_id: str
    original_filename: str
    file_bytes: bytes
    upload_timestamp: str
    uploader_id: str
    uploader_role: str
    patient_context: dict[str, Any]
    idempotency_key: str
    synced: bool = False
    ai_document_id: str | None = None
    last_error: str = ""


def register_with_fail_open_outbox(
    *,
    client: AICDISClient,
    source_doc_id: str,
    master_patient_id: str,
    original_filename: str,
    file_bytes: bytes,
    upload_timestamp: str,
    uploader_id: str,
    uploader_role: str,
    patient_context: dict[str, Any] | None = None,
) -> OutboxEntry:
    """Attempt immediate registration; on outage, retain unsynced OutboxEntry for retry."""
    entry = OutboxEntry(
        source_doc_id=source_doc_id,
        master_patient_id=master_patient_id,
        original_filename=original_filename,
        file_bytes=file_bytes,
        upload_timestamp=upload_timestamp,
        uploader_id=uploader_id,
        uploader_role=uploader_role,
        patient_context=patient_context or {},
        idempotency_key=str(uuid4()),
    )
    try:
        res = client.register_document(
            source_doc_id=entry.source_doc_id,
            master_patient_id=entry.master_patient_id,
            original_filename=entry.original_filename,
            file_bytes=entry.file_bytes,
            upload_timestamp=entry.upload_timestamp,
            uploader_id=entry.uploader_id,
            uploader_role=entry.uploader_role,
            patient_context=entry.patient_context,
            idempotency_key=entry.idempotency_key,
        )
        entry.synced = True
        entry.ai_document_id = str(res["document_id"])
    except AICDISUnavailableError as exc:
        entry.synced = False
        entry.last_error = str(exc)
    return entry


def retry_outbox_entry(client: AICDISClient, entry: OutboxEntry) -> OutboxEntry:
    """Retry a previously unsynced OutboxEntry once AI-CDIS recovers."""
    if entry.synced:
        return entry
    try:
        res = client.register_document(
            source_doc_id=entry.source_doc_id,
            master_patient_id=entry.master_patient_id,
            original_filename=entry.original_filename,
            file_bytes=entry.file_bytes,
            upload_timestamp=entry.upload_timestamp,
            uploader_id=entry.uploader_id,
            uploader_role=entry.uploader_role,
            patient_context=entry.patient_context,
            idempotency_key=entry.idempotency_key,
        )
        entry.synced = True
        entry.ai_document_id = str(res["document_id"])
        entry.last_error = ""
    except AICDISUnavailableError as exc:
        entry.last_error = str(exc)
    return entry
