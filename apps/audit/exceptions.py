"""Structured error envelope for all DRF API errors."""

from __future__ import annotations

from typing import Any

from rest_framework.response import Response
from rest_framework.views import exception_handler


def aicdis_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """Wrap DRF errors into a consistent structured error JSON envelope."""
    response = exception_handler(exc, context)
    if response is None:
        return None

    request = context.get("request")
    correlation_id = getattr(request, "correlation_id", "") if request else ""
    code = getattr(exc, "default_code", "API_ERROR")
    if isinstance(code, str):
        code = code.upper()

    detail = response.data
    message = "Request failed."
    if isinstance(detail, dict) and "detail" in detail:
        message = str(detail["detail"])

    response.data = {
        "error": {
            "code": code,
            "message": message,
            "correlation_id": str(correlation_id),
            "details": detail,
        }
    }
    return response
