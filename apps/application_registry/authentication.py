"""Service JWT + HMAC-SHA256 authentication for hospital applications."""

from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass

import jwt
from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request

from apps.accounts.roles import ClinicalRole
from apps.application_registry.models import RegisteredApplication


@dataclass(frozen=True)
class ServicePrincipal:
    """Authenticated hospital application + acting clinical user context."""

    application: RegisteredApplication
    actor_id: str
    actor_role: str

    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def app_code(self) -> str:
        return str(self.application.app_code)


def compute_request_signature(
    *,
    secret: str,
    method: str,
    path: str,
    timestamp: str,
    body_bytes: bytes,
) -> str:
    """Compute canonical HMAC-SHA256 signature for service-to-service API requests."""
    body_sha256 = hashlib.sha256(body_bytes).hexdigest()
    canonical = f"{method.upper()}\n{path}\n{timestamp}\n{body_sha256}".encode()
    return hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


class ServiceJWTAndHMACAuthentication(BaseAuthentication):
    """Verify Bearer Service JWT, X-App-Id, timestamp freshness, and HMAC signature."""

    def authenticate_header(self, request: Request) -> str:
        return 'Bearer realm="ai-cdis"'

    def authenticate(self, request: Request) -> tuple[ServicePrincipal, None] | None:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header:
            return None

        parts = auth_header.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise AuthenticationFailed("Invalid Authorization header format.")
        token = parts[1]

        app_code = request.headers.get("X-App-Id", "").strip()
        if not app_code:
            raise AuthenticationFailed("Missing X-App-Id header.")

        try:
            application = RegisteredApplication.objects.get(app_code=app_code, is_active=True)
        except RegisteredApplication.DoesNotExist as exc:
            raise AuthenticationFailed("Unknown or inactive application.") from exc

        active_secrets = application.get_active_secrets()
        if not active_secrets:
            raise AuthenticationFailed("Application has no active signing secret.")

        claims, matched_secret = self._verify_jwt(token, app_code, active_secrets)

        if settings.AICDIS_REQUIRE_HMAC_SIGNATURE:
            self._verify_hmac(request, matched_secret)

        actor_id = str(claims.get("actor_id", app_code))
        actor_role = str(claims.get("actor_role", ClinicalRole.FRONT_DESK))
        if actor_role not in ClinicalRole.values:
            raise AuthenticationFailed("Invalid actor_role claim in service JWT.")

        return ServicePrincipal(
            application=application,
            actor_id=actor_id,
            actor_role=actor_role,
        ), None

    def _verify_jwt(
        self, token: str, expected_app_code: str, secrets: list[str]
    ) -> tuple[dict[str, object], str]:
        last_error: Exception | None = None
        for secret in secrets:
            try:
                claims = jwt.decode(
                    token,
                    secret,
                    algorithms=["HS256"],
                    issuer=settings.AICDIS_JWT_ISSUER,
                    audience=settings.AICDIS_JWT_AUDIENCE,
                )
                if claims.get("sub") != expected_app_code:
                    raise AuthenticationFailed("JWT subject does not match X-App-Id.")
                return claims, secret
            except jwt.PyJWTError as exc:
                last_error = exc
        raise AuthenticationFailed("Invalid or expired service JWT.") from last_error

    def _verify_hmac(self, request: Request, secret: str) -> None:
        raw_ts = request.headers.get("X-Timestamp", "").strip()
        signature = request.headers.get("X-Signature", "").strip().lower()
        if not raw_ts or not signature:
            raise AuthenticationFailed("Missing X-Timestamp or X-Signature header.")

        try:
            ts = int(raw_ts)
        except ValueError as exc:
            raise AuthenticationFailed("Invalid X-Timestamp header.") from exc

        if abs(int(time.time()) - ts) > settings.AICDIS_TOKEN_TTL_SECONDS:
            raise AuthenticationFailed("Request timestamp expired or outside allowed drift.")

        expected = compute_request_signature(
            secret=secret,
            method=request.method or "GET",
            path=request.path,
            timestamp=raw_ts,
            body_bytes=request.body or b"",
        )
        if not hmac.compare_digest(expected, signature):
            raise AuthenticationFailed("Invalid X-Signature.")
