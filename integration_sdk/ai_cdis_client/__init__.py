"""Reusable Django integration SDK for AI-CDIS host hospital applications."""

from ai_cdis_client.adapters import FieldMappingRule, FormMappingAdapter
from ai_cdis_client.client import AICDISClient, AICDISUnavailableError
from ai_cdis_client.conf import is_aicdis_enabled

__all__ = [
    "AICDISClient",
    "AICDISUnavailableError",
    "FieldMappingRule",
    "FormMappingAdapter",
    "is_aicdis_enabled",
]
