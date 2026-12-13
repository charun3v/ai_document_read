"""Base Django settings shared across all environments."""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping
from pathlib import Path
from typing import Any

import environ
import structlog

BASE_DIR = Path(__file__).resolve().parents[2]

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    AICDIS_MAX_UPLOAD_MB=(int, 50),
    AICDIS_REQUIRE_HMAC_SIGNATURE=(bool, True),
    AICDIS_TOKEN_TTL_SECONDS=(int, 300),
    AICDIS_INFERENCE_TIMEOUT_SECONDS=(int, 180),
    AICDIS_AUDIT_LOG_REDACT_PHI=(bool, True),
    CLAMAV_ENABLED=(bool, False),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", default="unsafe-dev-only-change-in-production")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["127.0.0.1", "localhost"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",
    "drf_spectacular",
    # AI-CDIS modular apps
    "apps.accounts",
    "apps.application_registry",
    "apps.patients",
    "apps.audit",
    "apps.documents",
    "apps.processing",
    "apps.classification",
    "apps.extraction",
    "apps.evidence",
    "apps.review",
    "apps.integrations",
    "apps.clinical_intelligence",
    "apps.terminology",
    "apps.administration",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.audit.middleware.CorrelationIdMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# Storage paths (gitignored local_data inside project folder by default)
AICDIS_DATA_DIR = Path(env("AICDIS_DATA_DIR", default=str(BASE_DIR / "local_data"))).resolve()
AICDIS_ARTIFACT_DIR = Path(
    env("AICDIS_ARTIFACT_DIR", default=str(AICDIS_DATA_DIR / "artifacts"))
).resolve()
AICDIS_LOG_DIR = Path(env("AICDIS_LOG_DIR", default=str(AICDIS_DATA_DIR / "logs"))).resolve()
AICDIS_MAX_UPLOAD_BYTES = env.int("AICDIS_MAX_UPLOAD_MB") * 1024 * 1024
AICDIS_MAX_PDF_PAGES = env.int("AICDIS_MAX_PDF_PAGES", default=200)

# Security & Service Auth
AICDIS_JWT_ISSUER = env("AICDIS_JWT_ISSUER", default="ai-cdis.local")
AICDIS_JWT_AUDIENCE = env("AICDIS_JWT_AUDIENCE", default="hospital-apps")
AICDIS_REQUIRE_HMAC_SIGNATURE = env.bool("AICDIS_REQUIRE_HMAC_SIGNATURE")
AICDIS_TOKEN_TTL_SECONDS = env.int("AICDIS_TOKEN_TTL_SECONDS")
AICDIS_AUDIT_LOG_REDACT_PHI = env.bool("AICDIS_AUDIT_LOG_REDACT_PHI")

# Local AI Inference (LAN / Localhost only)
OLLAMA_BASE_URL = env("OLLAMA_BASE_URL", default="http://127.0.0.1:11434")
AICDIS_DEFAULT_TEXT_MODEL = env("AICDIS_DEFAULT_TEXT_MODEL", default="qwen2.5:3b")
AICDIS_DEFAULT_VLM_MODEL = env("AICDIS_DEFAULT_VLM_MODEL", default="qwen2.5vl:7b")
AICDIS_INFERENCE_TIMEOUT_SECONDS = env.int("AICDIS_INFERENCE_TIMEOUT_SECONDS")
_RAW_NUM_GPU = env.str("AICDIS_OLLAMA_NUM_GPU", default="").strip()
AICDIS_OLLAMA_NUM_GPU: int | None = int(_RAW_NUM_GPU) if _RAW_NUM_GPU else None

# Optional Malware Scan
CLAMAV_ENABLED = env.bool("CLAMAV_ENABLED")
CLAMAV_HOST = env("CLAMAV_HOST", default="127.0.0.1")
CLAMAV_PORT = env.int("CLAMAV_PORT", default=3310)

# Celery & Valkey
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="valkey://127.0.0.1:6379/0")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="valkey://127.0.0.1:6379/1")
CELERY_TASK_DEFAULT_QUEUE = "ocr_queue"
CELERY_TASK_ROUTES = {
    "apps.processing.tasks.process_document_task": {"queue": "ocr_queue"},
}
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TIME_LIMIT = 300
CELERY_TASK_SOFT_TIME_LIMIT = 240

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.application_registry.authentication.ServiceJWTAndHMACAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "EXCEPTION_HANDLER": "apps.audit.exceptions.aicdis_exception_handler",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "AI Clinical Document Intelligence Service (AI-CDIS) API",
    "DESCRIPTION": "Centralized local clinical document processing API for hospital Django apps.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}


def redact_phi_processor(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> Mapping[str, Any]:
    """Strip sensitive PHI keys from structured operational logs."""
    if not AICDIS_AUDIT_LOG_REDACT_PHI:
        return event_dict
    phi_keys = {
        "patient_name",
        "full_name",
        "uhid",
        "mrn",
        "dob",
        "raw_text",
        "extracted_text",
        "exact_quote",
        "authorization",
        "x_signature",
        "secret",
    }
    return {
        k: ("[REDACTED]" if k.lower() in phi_keys else v) for k, v in event_dict.items()
    }


structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        redact_phi_processor,
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(20),
    cache_logger_on_first_use=True,
)
