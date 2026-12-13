"""Fail-open HTTP client with JWT+HMAC signing and circuit breaker."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any
from uuid import uuid4

import httpx
import jwt

from ai_cdis_client.conf import AICDISConfig, get_aicdis_config


class AICDISUnavailableError(Exception):
    """Raised when AI-CDIS is disabled, unreachable, or circuit-breaker open."""


class AICDISClient:
    """Thread-safe, short-timeout client connecting a host Django app to AI-CDIS."""

    _circuit_open_until: float = 0.0
    _consecutive_failures: int = 0
    _failure_threshold: int = 3

    def __init__(
        self,
        config: AICDISConfig | None = None,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.config = config or get_aicdis_config()
        self._http_client = http_client

    @classmethod
    def reset_circuit_breaker(cls) -> None:
        cls._circuit_open_until = 0.0
        cls._consecutive_failures = 0

    def _check_available(self) -> None:
        if not self.config.enabled:
            raise AICDISUnavailableError("AI document assistance is disabled.")
        if time.monotonic() < type(self)._circuit_open_until:
            raise AICDISUnavailableError("AI document assistance is temporarily paused.")

    def _record_success(self) -> None:
        type(self)._consecutive_failures = 0
        type(self)._circuit_open_until = 0.0

    def _record_failure(self) -> None:
        cls = type(self)
        cls._consecutive_failures += 1
        if cls._consecutive_failures >= cls._failure_threshold:
            cls._circuit_open_until = time.monotonic() + self.config.circuit_breaker_seconds

    def _build_headers(
        self,
        *,
        method: str,
        path: str,
        body_bytes: bytes,
        actor_id: str,
        actor_role: str,
        idempotency_key: str | None = None,
    ) -> dict[str, str]:
        now = int(time.time())
        token = jwt.encode(
            {
                "sub": self.config.app_id,
                "iss": self.config.jwt_issuer,
                "aud": self.config.jwt_audience,
                "iat": now,
                "exp": now + 300,
                "actor_id": actor_id,
                "actor_role": actor_role,
            },
            self.config.secret,
            algorithm="HS256",
        )
        sign_path = path.split("?", 1)[0]
        body_sha = hashlib.sha256(body_bytes).hexdigest()
        canonical = f"{method.upper()}\n{sign_path}\n{now}\n{body_sha}".encode()
        sig = hmac.new(self.config.secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()

        headers = {
            "Authorization": f"Bearer {token}",
            "X-App-Id": self.config.app_id,
            "X-Timestamp": str(now),
            "X-Signature": sig,
            "X-Correlation-Id": str(uuid4()),
            "Content-Type": "application/json",
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        actor_id: str = "system",
        actor_role: str = "RESIDENT",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        self._check_available()
        body_bytes = json.dumps(payload).encode("utf-8") if payload is not None else b""
        headers = self._build_headers(
            method=method,
            path=path,
            body_bytes=body_bytes,
            actor_id=actor_id,
            actor_role=actor_role,
            idempotency_key=idempotency_key,
        )
        url = f"{self.config.base_url}{path}"
        try:
            if self._http_client is not None:
                resp = self._http_client.request(
                    method,
                    url,
                    content=body_bytes,
                    headers=headers,
                    timeout=self.config.timeout_seconds,
                )
            else:
                resp = httpx.request(
                    method,
                    url,
                    content=body_bytes,
                    headers=headers,
                    timeout=self.config.timeout_seconds,
                )
            if resp.status_code >= 500:
                self._record_failure()
                raise AICDISUnavailableError(f"AI-CDIS returned HTTP {resp.status_code}")
            self._record_success()
            resp.raise_for_status()
            return dict(resp.json())
        except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as exc:
            self._record_failure()
            raise AICDISUnavailableError(f"AI-CDIS unreachable: {type(exc).__name__}") from exc

    def register_document(
        self,
        *,
        source_doc_id: str,
        master_patient_id: str,
        original_filename: str,
        file_bytes: bytes,
        upload_timestamp: str,
        uploader_id: str,
        uploader_role: str,
        patient_context: dict[str, Any] | None = None,
        processing_mode: str = "AUTO",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "source_doc_id": source_doc_id,
            "master_patient_id": master_patient_id,
            "patient_context": patient_context or {},
            "sha256": hashlib.sha256(file_bytes).hexdigest(),
            "original_filename": original_filename,
            "upload_timestamp": upload_timestamp,
            "uploader_id": uploader_id,
            "uploader_role": uploader_role,
            "processing_mode": processing_mode,
            "file_base64": base64.b64encode(file_bytes).decode("ascii"),
        }
        return self._request(
            "POST",
            "/api/v1/documents/register/",
            payload=payload,
            actor_id=uploader_id,
            actor_role=uploader_role,
            idempotency_key=idempotency_key or str(uuid4()),
        )

    def population_preview(
        self,
        *,
        master_patient_id: str,
        target_form: str,
        field_mappings: list[dict[str, Any]],
        allowed_doc_types: list[str] | None = None,
        existing_verified_data: dict[str, Any] | None = None,
        current_draft_data: dict[str, Any] | None = None,
        actor_id: str = "clinician",
        actor_role: str = "RESIDENT",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/population-preview/",
            payload={
                "master_patient_id": master_patient_id,
                "target_form": target_form,
                "field_mappings": field_mappings,
                "allowed_doc_types": allowed_doc_types or [],
                "existing_verified_data": existing_verified_data or {},
                "current_draft_data": current_draft_data or {},
            },
            actor_id=actor_id,
            actor_role=actor_role,
        )

    def record_receipt(
        self,
        *,
        master_patient_id: str,
        target_form: str,
        target_model: str,
        local_record_ids: list[str],
        persisted_fields: list[str],
        persisted_at: str,
        idempotency_key: str,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/integration-receipts/",
            payload={
                "master_patient_id": master_patient_id,
                "target_form": target_form,
                "target_model": target_model,
                "local_record_ids": local_record_ids,
                "persisted_fields": persisted_fields,
                "persisted_at": persisted_at,
            },
            actor_id=actor_id,
            actor_role=actor_role,
            idempotency_key=idempotency_key,
        )

    def get_document_status(
        self,
        document_id: str,
        *,
        actor_id: str = "system",
        actor_role: str = "RESIDENT",
    ) -> dict[str, Any]:
        """Retrieve processing status and detected segments for one registered document."""
        return self._request(
            "GET",
            f"/api/v1/documents/{document_id}/status/",
            actor_id=actor_id,
            actor_role=actor_role,
        )

    def process_document(
        self,
        document_id: str,
        *,
        priority: str = "URGENT",
        actor_id: str = "clinician",
        actor_role: str = "RESIDENT",
    ) -> dict[str, Any]:
        """Trigger or retry processing for a registered document."""
        return self._request(
            "POST",
            f"/api/v1/documents/{document_id}/process/",
            payload={"priority": priority},
            actor_id=actor_id,
            actor_role=actor_role,
        )

    def get_document_extractions(
        self,
        document_id: str,
        *,
        include_evidence: bool = True,
        actor_id: str = "clinician",
        actor_role: str = "RESIDENT",
    ) -> dict[str, Any]:
        """Retrieve structured clinical observations and evidence for one document."""
        inc = "true" if include_evidence else "false"
        return self._request(
            "GET",
            f"/api/v1/documents/{document_id}/extractions/?include_evidence={inc}",
            actor_id=actor_id,
            actor_role=actor_role,
        )

    def get_patient_extractions(
        self,
        master_patient_id: str,
        *,
        doc_types: list[str] | None = None,
        actor_id: str = "clinician",
        actor_role: str = "RESIDENT",
    ) -> dict[str, Any]:
        """Retrieve available extracted observations for a master patient ID."""
        query = f"?doc_types={','.join(doc_types)}" if doc_types else ""
        return self._request(
            "GET",
            f"/api/v1/patients/{master_patient_id}/available-extractions/{query}",
            actor_id=actor_id,
            actor_role=actor_role,
        )

    def submit_review(
        self,
        *,
        document_id: str,
        decisions: list[dict[str, Any]],
        session_id: str | None = None,
        actor_id: str = "clinician",
        actor_role: str = "RESIDENT",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Submit human-in-the-loop verification decisions back to AI-CDIS."""
        payload: dict[str, Any] = {
            "document_id": document_id,
            "decisions": decisions,
        }
        if session_id:
            payload["session_id"] = session_id
        return self._request(
            "POST",
            "/api/v1/reviews/",
            payload=payload,
            actor_id=actor_id,
            actor_role=actor_role,
            idempotency_key=idempotency_key or str(uuid4()),
        )

    def health_check(self) -> dict[str, Any]:
        """Ping AI-CDIS health endpoint without authentication requirements."""
        self._check_available()
        url = f"{self.config.base_url}/api/v1/health/"
        try:
            resp = (
                self._http_client.request("GET", url, timeout=self.config.timeout_seconds)
                if self._http_client is not None
                else httpx.request("GET", url, timeout=self.config.timeout_seconds)
            )
            if resp.status_code >= 500:
                self._record_failure()
                raise AICDISUnavailableError(f"AI-CDIS returned HTTP {resp.status_code}")
            self._record_success()
            resp.raise_for_status()
            return dict(resp.json())
        except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as exc:
            self._record_failure()
            raise AICDISUnavailableError(f"AI-CDIS unreachable: {type(exc).__name__}") from exc
