"""Test settings supporting local SQLite (when Postgres not running) or Postgres."""

from __future__ import annotations

import tempfile
from pathlib import Path

from config.settings.base import *  # noqa: F403
from config.settings.base import env

DEBUG = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

_TEST_TMP_DIR = Path(tempfile.gettempdir()) / "aicdis_test_artifacts"
AICDIS_DATA_DIR = _TEST_TMP_DIR
AICDIS_ARTIFACT_DIR = _TEST_TMP_DIR / "artifacts"
AICDIS_LOG_DIR = _TEST_TMP_DIR / "logs"

if env.bool("USE_POSTGRES_FOR_TESTS", default=False):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("POSTGRES_DB", default="aicdis_test_db"),
            "USER": env("POSTGRES_USER", default="aicdis_user"),
            "PASSWORD": env("POSTGRES_PASSWORD", default="aicdis_dev_password"),
            "HOST": env("POSTGRES_HOST", default="127.0.0.1"),
            "PORT": env("POSTGRES_PORT", default="5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }

CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = None
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

INSTALLED_APPS = [*INSTALLED_APPS, "ai_cdis_client"]  # noqa: F405
