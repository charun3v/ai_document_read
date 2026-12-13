"""Reusable Django integration SDK for AI-CDIS host hospital applications."""

from ai_cdis_client.adapters import FieldMappingRule, FormMappingAdapter
from ai_cdis_client.client import AICDISClient, AICDISUnavailableError
from ai_cdis_client.conf import AICDISConfig, is_aicdis_enabled
from ai_cdis_client.outbox import register_with_fail_open_outbox, retry_outbox_entry

__all__ = [
    "AICDISClient",
    "AICDISConfig",
    "AICDISUnavailableError",
    "FieldMappingRule",
    "FormMappingAdapter",
    "is_aicdis_enabled",
    "register_with_fail_open_outbox",
    "retry_outbox_entry",
]
