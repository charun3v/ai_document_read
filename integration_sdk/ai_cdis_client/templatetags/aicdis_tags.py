"""Reusable template tags for designated hospital clinical forms."""

from __future__ import annotations

from django import template

from ai_cdis_client.conf import is_aicdis_enabled

register = template.Library()


@register.inclusion_tag("ai_cdis_client/populate_button.html")
def aicdis_populate_button(
    *,
    patient_uhid: str,
    form_code: str,
    populate_url: str,
    label: str = "Populate from Documents",
) -> dict[str, object]:
    """Render the Populate from Documents button only when AI_CDIS_ENABLED=True."""
    return {
        "enabled": is_aicdis_enabled(),
        "patient_uhid": patient_uhid,
        "form_code": form_code,
        "populate_url": populate_url,
        "label": label,
    }


@register.inclusion_tag("ai_cdis_client/upload_widget.html")
def aicdis_upload_widget(
    *,
    patient_uhid: str,
    upload_url: str,
) -> dict[str, object]:
    """Render drag-and-drop, multi-file, camera-capture, and clipboard-paste upload UI."""
    return {
        "patient_uhid": patient_uhid,
        "upload_url": upload_url,
    }
