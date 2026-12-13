"""Synthetic standalone Paediatric MDT host simulator for Phase 4 MVP acceptance tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import httpx
from django.utils import timezone
from rest_framework.test import APIClient

from ai_cdis_client.adapters import FormMappingAdapter
from ai_cdis_client.client import AICDISClient, AICDISUnavailableError
from ai_cdis_client.conf import AICDISConfig
from ai_cdis_client.outbox import OutboxEntry, register_with_fail_open_outbox, retry_outbox_entry


def make_django_apiclient_transport(api_client: APIClient) -> httpx.MockTransport:
    """Bridge httpx calls from ai_cdis_client directly into Django's test APIClient."""

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode("ascii")
        extra: dict[str, str] = {}
        allowed_headers = {
            "authorization",
            "x-app-id",
            "x-timestamp",
            "x-signature",
            "x-correlation-id",
            "idempotency-key",
        }
        for k, v in request.headers.items():
            kl = k.lower()
            if kl in allowed_headers:
                extra[f"HTTP_{kl.upper().replace('-', '_')}"] = v

        if request.method == "POST":
            drf_resp = api_client.post(
                path, data=request.content, content_type="application/json", **extra
            )
        elif request.method == "PATCH":
            drf_resp = api_client.patch(
                path, data=request.content, content_type="application/json", **extra
            )
        else:
            drf_resp = api_client.get(path, **extra)

        return httpx.Response(
            status_code=drf_resp.status_code,
            content=drf_resp.content,
            headers={"Content-Type": "application/json"},
        )

    return httpx.MockTransport(_handler)


@dataclass
class DemoHospitalApp:
    """Simulates an independent Django+PostgreSQL hospital module (e.g., Paediatric MDT)."""

    app_code: str
    secret: str
    api_client: APIClient
    enabled: bool = True
    local_documents: dict[str, bytes] = field(default_factory=dict)
    outbox: list[OutboxEntry] = field(default_factory=list)
    clinical_records: dict[str, dict[str, Any]] = field(default_factory=dict)
    processed_save_keys: dict[str, str] = field(default_factory=dict)

    def build_client(self, *, force_offline: bool = False) -> AICDISClient:
        cfg = AICDISConfig(
            enabled=self.enabled,
            base_url="http://testserver",
            app_id=self.app_code,
            secret=self.secret,
            jwt_issuer="ai-cdis.local",
            jwt_audience="hospital-apps",
            timeout_seconds=1.0,
            circuit_breaker_seconds=30,
        )
        if force_offline:
            def _offline(_req: httpx.Request) -> httpx.Response:
                raise httpx.ConnectError("AI-CDIS service unreachable")

            client_http = httpx.Client(transport=httpx.MockTransport(_offline))
            return AICDISClient(cfg, http_client=client_http)
        transport = make_django_apiclient_transport(self.api_client)
        return AICDISClient(cfg, http_client=httpx.Client(transport=transport))

    def upload_document(
        self,
        *,
        uhid: str,
        filename: str,
        file_bytes: bytes,
        uploader_id: str,
        uploader_role: str,
        patient_context: dict[str, Any] | None = None,
        force_offline: bool = False,
    ) -> OutboxEntry:
        """Always persists locally first; fails open if AI-CDIS is unreachable."""
        local_id = f"{self.app_code}-{uuid4()}"
        self.local_documents[local_id] = file_bytes
        client = self.build_client(force_offline=force_offline)
        entry = register_with_fail_open_outbox(
            client=client,
            source_doc_id=local_id,
            master_patient_id=uhid,
            original_filename=filename,
            file_bytes=file_bytes,
            upload_timestamp=timezone.now().isoformat(),
            uploader_id=uploader_id,
            uploader_role=uploader_role,
            patient_context=patient_context,
        )
        self.outbox.append(entry)
        return entry

    def flush_outbox(self) -> int:
        client = self.build_client()
        synced = 0
        for entry in self.outbox:
            if not entry.synced:
                retry_outbox_entry(client, entry)
                if entry.synced:
                    synced += 1
        return synced

    def populate_from_documents(
        self,
        *,
        uhid: str,
        adapter: FormMappingAdapter,
        current_draft: dict[str, Any] | None = None,
        actor_id: str = "res-1",
        actor_role: str = "RESIDENT",
        force_offline: bool = False,
    ) -> dict[str, Any]:
        """Pull draft proposals; degrades gracefully to manual entry if offline."""
        existing = self.clinical_records.get(uhid, {})
        try:
            return self.build_client(force_offline=force_offline).population_preview(
                master_patient_id=uhid,
                target_form=adapter.form_code,
                field_mappings=adapter.to_payload(),
                allowed_doc_types=adapter.allowed_doc_types,
                existing_verified_data=existing,
                current_draft_data=current_draft or {},
                actor_id=actor_id,
                actor_role=actor_role,
            )
        except AICDISUnavailableError as exc:
            return {
                "offline_fallback": True,
                "message": f"Manual entry active ({exc})",
                "proposals": [],
                "existing_verified_data": existing,
                "current_draft_data": current_draft or {},
            }

    def approve_and_save_local(
        self,
        *,
        uhid: str,
        adapter: FormMappingAdapter,
        approved_values: dict[str, Any],
        idempotency_key: str,
        actor_id: str,
        actor_role: str,
        simulate_receipt_network_drop: bool = False,
    ) -> dict[str, Any]:
        """Persist approved values atomically with idempotency, then send receipt."""
        if idempotency_key in self.processed_save_keys:
            return {
                "saved": True,
                "idempotent_replay": True,
                "record_id": self.processed_save_keys[idempotency_key],
            }

        if actor_role not in {"RESIDENT", "CONSULTANT"}:
            raise PermissionError("Unauthorized role cannot persist clinical approvals.")

        # Simulated atomic local commit
        record_id = f"rec-{uuid4()}"
        rec = dict(self.clinical_records.get(uhid, {}))
        for k, v in approved_values.items():
            if k not in adapter.protected_fields:
                rec[k] = v

        # Send integration receipt; if network fails during receipt, do NOT claim full receipt ok
        if simulate_receipt_network_drop:
            return {
                "saved": False,
                "receipt_confirmed": False,
                "message": "Network error during confirmation; please retry safely.",
            }

        self.clinical_records[uhid] = rec
        self.processed_save_keys[idempotency_key] = record_id

        receipt_res = self.build_client().record_receipt(
            master_patient_id=uhid,
            target_form=adapter.form_code,
            target_model=adapter.target_model,
            local_record_ids=[record_id],
            persisted_fields=list(approved_values.keys()),
            persisted_at=timezone.now().isoformat(),
            idempotency_key=idempotency_key,
            actor_id=actor_id,
            actor_role=actor_role,
        )
        return {
            "saved": True,
            "receipt_confirmed": True,
            "idempotent_replay": False,
            "record_id": record_id,
            "receipt_id": receipt_res["receipt_id"],
        }
