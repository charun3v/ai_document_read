"""Local single-workstation SQLite + synchronous Celery pilot settings for AI-CDIS."""

from __future__ import annotations

from config.settings.base import *  # noqa: F403
from config.settings.base import BASE_DIR, env

DEBUG = env.bool("DJANGO_DEBUG", default=True)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["127.0.0.1", "localhost"])

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "local_pilot.sqlite3",
        "OPTIONS": {"timeout": 30},
    }
}

CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = None
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = False

# In SQLite/Ollama single-machine pilot mode, use CPU fallback cleanly if CUDA stalls.
AICDIS_OLLAMA_NUM_GPU = env.int("AICDIS_OLLAMA_NUM_GPU", default=0)
