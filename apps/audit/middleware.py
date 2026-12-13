"""Middleware binding correlation IDs across requests and structured logs."""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

import structlog
from django.http import HttpRequest, HttpResponse


class CorrelationIdMiddleware:
    """Attach or generate X-Correlation-Id on every request and response."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        raw_corr = request.headers.get("X-Correlation-Id", "")
        try:
            corr_id = str(UUID(raw_corr))
        except (ValueError, TypeError):
            corr_id = str(uuid4())

        request.correlation_id = corr_id  # type: ignore[attr-defined]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(correlation_id=corr_id)
        try:
            response = self.get_response(request)
        finally:
            structlog.contextvars.clear_contextvars()
        response["X-Correlation-Id"] = corr_id
        return response
