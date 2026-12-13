"""Development settings using PostgreSQL 16+ by default."""

from __future__ import annotations

from config.settings.base import *  # noqa: F403
from config.settings.base import env

DEBUG = env.bool("DJANGO_DEBUG", default=True)

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", default="aicdis_db"),
        "USER": env("POSTGRES_USER", default="aicdis_user"),
        "PASSWORD": env("POSTGRES_PASSWORD", default="aicdis_dev_password"),
        "HOST": env("POSTGRES_HOST", default="127.0.0.1"),
        "PORT": env("POSTGRES_PORT", default="5432"),
    }
}
