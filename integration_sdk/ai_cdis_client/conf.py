"""Configuration helpers for ai_cdis_client in host Django applications."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True)
class AICDISConfig:
    enabled: bool
    base_url: str
    app_id: str
    secret: str
    jwt_issuer: str
    jwt_audience: str
    timeout_seconds: float
    circuit_breaker_seconds: int


def is_aicdis_enabled() -> bool:
    """Global kill-switch: when False, host app hides AI buttons and skips outbound calls."""
    return bool(getattr(settings, "AI_CDIS_ENABLED", False))


def get_aicdis_config() -> AICDISConfig:
    return AICDISConfig(
        enabled=is_aicdis_enabled(),
        base_url=str(getattr(settings, "AI_CDIS_BASE_URL", "http://127.0.0.1:8000")).rstrip("/"),
        app_id=str(getattr(settings, "AI_CDIS_APP_ID", "")),
        secret=str(getattr(settings, "AI_CDIS_SECRET", "")),
        jwt_issuer=str(getattr(settings, "AI_CDIS_JWT_ISSUER", "ai-cdis.local")),
        jwt_audience=str(getattr(settings, "AI_CDIS_JWT_AUDIENCE", "hospital-apps")),
        timeout_seconds=float(getattr(settings, "AI_CDIS_TIMEOUT_SECONDS", 3.0)),
        circuit_breaker_seconds=int(getattr(settings, "AI_CDIS_CIRCUIT_BREAKER_SECONDS", 60)),
    )
