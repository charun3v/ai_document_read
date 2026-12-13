"""REST API & web console views for correction analytics and guideline KB."""

from __future__ import annotations

from uuid import UUID

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import render
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.roles import ClinicalRole
from apps.administration.analytics import compute_correction_analytics
from apps.administration.models import ClinicalGuidelineDocument
from apps.administration.services import (
    activate_guideline,
    create_guideline_draft,
    query_active_guidelines,
    rollback_guideline,
)
from apps.application_registry.authentication import ServicePrincipal
from apps.review.ui_views import _resolve_ui_role


class GuidelineCreateSerializer(serializers.Serializer):  # type: ignore[type-arg]
    slug = serializers.SlugField(max_length=96)
    title = serializers.CharField(max_length=255)
    version = serializers.CharField(max_length=32)
    source_attribution = serializers.CharField(max_length=255)
    effective_date = serializers.DateField()
    content_text = serializers.CharField()
    activate = serializers.BooleanField(default=False)


class CorrectionAnalyticsView(APIView):
    """GET /api/v1/admin/correction-analytics/"""

    def get(self, request: Request) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        if principal.actor_role not in {ClinicalRole.ADMIN, ClinicalRole.CONSULTANT}:
            raise PermissionDenied("Administrator or Consultant role required.")
        return Response(compute_correction_analytics())


class GuidelineListCreateView(APIView):
    """GET/POST /api/v1/admin/guidelines/"""

    def get(self, request: Request) -> Response:
        q = request.query_params.get("q", "").strip()
        if q:
            return Response({"results": query_active_guidelines(q)})
        items = [
            {
                "guideline_id": str(g.id),
                "slug": g.slug,
                "title": g.title,
                "version": g.version,
                "lifecycle_state": g.lifecycle_state,
                "effective_date": g.effective_date.isoformat(),
            }
            for g in ClinicalGuidelineDocument.objects.all()[:50]
        ]
        return Response({"results": items})

    def post(self, request: Request) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        serializer = GuidelineCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        doc = create_guideline_draft(
            slug=data["slug"],
            title=data["title"],
            version=data["version"],
            source_attribution=data["source_attribution"],
            effective_date=data["effective_date"],
            content_text=data["content_text"],
            actor_id=principal.actor_id,
            actor_role=principal.actor_role,
        )
        if data["activate"]:
            doc = activate_guideline(
                guideline_id=doc.id,
                actor_id=principal.actor_id,
                actor_role=principal.actor_role,
            )
        return Response(
            {
                "guideline_id": str(doc.id),
                "slug": doc.slug,
                "version": doc.version,
                "lifecycle_state": doc.lifecycle_state,
            },
            status=status.HTTP_201_CREATED,
        )


class GuidelineRollbackView(APIView):
    """POST /api/v1/admin/guidelines/{guideline_id}/rollback/"""

    def post(self, request: Request, guideline_id: UUID) -> Response:
        principal: ServicePrincipal = request.user  # type: ignore[assignment]
        doc = rollback_guideline(
            guideline_id=guideline_id,
            actor_id=principal.actor_id,
            actor_role=principal.actor_role,
        )
        return Response({"guideline_id": str(doc.id), "lifecycle_state": doc.lifecycle_state})


@login_required
def admin_analytics_dashboard_view(request: HttpRequest) -> HttpResponse:
    """PHI-free administrative extraction quality & guideline dashboard."""
    role = _resolve_ui_role(request)
    if role not in {ClinicalRole.ADMIN, ClinicalRole.CONSULTANT}:
        return HttpResponseForbidden("Administrator or Consultant access required.")
    analytics = compute_correction_analytics()
    guidelines = list(ClinicalGuidelineDocument.objects.all()[:20])
    return render(
        request,
        "administration/analytics.html",
        {"analytics": analytics, "guidelines": guidelines},
    )
