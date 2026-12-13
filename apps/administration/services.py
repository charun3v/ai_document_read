"""Version-controlled clinical guideline KB services (isolated from patient records)."""

from __future__ import annotations

import hashlib
import re
from datetime import date
from typing import Any
from uuid import UUID

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied

from apps.accounts.roles import ClinicalRole
from apps.administration.models import ClinicalGuidelineDocument, GuidelineLifecycleState
from apps.audit.services import record_audit_event


def _require_admin_or_consultant(role: str) -> None:
    if role not in {ClinicalRole.ADMIN, ClinicalRole.CONSULTANT}:
        raise PermissionDenied("Administrator or Consultant role required.")


def create_guideline_draft(
    *,
    slug: str,
    title: str,
    version: str,
    source_attribution: str,
    effective_date: date,
    content_text: str,
    actor_id: str,
    actor_role: str,
) -> ClinicalGuidelineDocument:
    _require_admin_or_consultant(actor_role)
    doc = ClinicalGuidelineDocument.objects.create(
        slug=slug,
        title=title,
        version=version,
        source_attribution=source_attribution,
        effective_date=effective_date,
        lifecycle_state=GuidelineLifecycleState.DRAFT,
        content_text=content_text,
        checksum_sha256=hashlib.sha256(content_text.encode("utf-8")).hexdigest(),
    )
    record_audit_event(
        action="GUIDELINE_DRAFT_CREATED",
        target_type="ClinicalGuidelineDocument",
        target_id=doc.id,
        actor_type="USER",
        actor_id=actor_id,
        actor_role=actor_role,
        metadata={"slug": slug, "version": version},
    )
    return doc


def activate_guideline(
    *, guideline_id: UUID, actor_id: str, actor_role: str
) -> ClinicalGuidelineDocument:
    """Activate a guideline version (archiving previous active versions of same slug)."""
    _require_admin_or_consultant(actor_role)
    with transaction.atomic():
        doc = get_object_or_404(ClinicalGuidelineDocument, id=guideline_id)
        ClinicalGuidelineDocument.objects.filter(
            slug=doc.slug, lifecycle_state=GuidelineLifecycleState.ACTIVE
        ).exclude(id=doc.id).update(lifecycle_state=GuidelineLifecycleState.ARCHIVED)
        doc.lifecycle_state = GuidelineLifecycleState.ACTIVE
        doc.approved_by = actor_id
        doc.save(update_fields=["lifecycle_state", "approved_by", "updated_at"])
    record_audit_event(
        action="GUIDELINE_ACTIVATED",
        target_type="ClinicalGuidelineDocument",
        target_id=doc.id,
        actor_type="USER",
        actor_id=actor_id,
        actor_role=actor_role,
        metadata={"slug": doc.slug, "version": doc.version},
    )
    return doc


def rollback_guideline(
    *, guideline_id: UUID, actor_id: str, actor_role: str
) -> ClinicalGuidelineDocument:
    """Roll back an active guideline version without touching patient records."""
    _require_admin_or_consultant(actor_role)
    with transaction.atomic():
        doc = get_object_or_404(ClinicalGuidelineDocument, id=guideline_id)
        doc.lifecycle_state = GuidelineLifecycleState.ROLLED_BACK
        doc.save(update_fields=["lifecycle_state", "updated_at"])
    record_audit_event(
        action="GUIDELINE_ROLLED_BACK",
        target_type="ClinicalGuidelineDocument",
        target_id=doc.id,
        actor_type="USER",
        actor_id=actor_id,
        actor_role=actor_role,
        metadata={"slug": doc.slug, "version": doc.version},
    )
    return doc


def query_active_guidelines(query: str) -> list[dict[str, Any]]:
    """Retrieve matching excerpts strictly from ACTIVE clinical reference guidelines."""
    tokens = [t for t in re.findall(r"[a-z0-9\-]+", query.lower()) if len(t) >= 3]
    results: list[dict[str, Any]] = []
    for g in ClinicalGuidelineDocument.objects.filter(
        lifecycle_state=GuidelineLifecycleState.ACTIVE
    ):
        score = sum(1 for t in tokens if t in g.content_text.lower() or t in g.title.lower())
        if score > 0:
            results.append(
                {
                    "guideline_id": str(g.id),
                    "title": g.title,
                    "version": g.version,
                    "source_attribution": g.source_attribution,
                    "effective_date": g.effective_date.isoformat(),
                    "score": score,
                }
            )
    results.sort(key=lambda r: r["score"], reverse=True)
    return results
