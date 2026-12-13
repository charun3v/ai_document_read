"""PHI-free extraction correction analytics (Section 39)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from apps.review.models import FieldReviewEvent, ReviewAction


def compute_correction_analytics() -> dict[str, Any]:
    """Aggregate human corrections across models, schemas, and concepts without exposing PHI."""
    events = list(
        FieldReviewEvent.objects.select_related(
            "observation__extraction_run__schema_version",
            "observation__extraction_run__model_registry",
            "observation__segment__document_type",
        )
    )
    total = len(events)
    accepted = sum(1 for e in events if e.action == ReviewAction.ACCEPT)
    edited = sum(1 for e in events if e.action == ReviewAction.EDIT)
    rejected = sum(1 for e in events if e.action == ReviewAction.REJECT)
    escalated = sum(1 for e in events if e.action == ReviewAction.ESCALATE)

    by_concept: dict[str, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "edited": 0, "rejected": 0}
    )
    by_model: dict[str, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "accepted": 0, "edited": 0, "rejected": 0}
    )

    for ev in events:
        obs = ev.observation
        c_stats = by_concept[obs.concept_code]
        c_stats["total"] += 1
        if ev.action == ReviewAction.EDIT:
            c_stats["edited"] += 1
        elif ev.action == ReviewAction.REJECT:
            c_stats["rejected"] += 1

        mod_reg = obs.extraction_run.model_registry
        mod_name = mod_reg.model_identifier if mod_reg else "unknown"
        m_stats = by_model[mod_name]
        m_stats["total"] += 1
        if ev.action == ReviewAction.ACCEPT:
            m_stats["accepted"] += 1
        elif ev.action == ReviewAction.EDIT:
            m_stats["edited"] += 1
        elif ev.action == ReviewAction.REJECT:
            m_stats["rejected"] += 1

    correction_rate = round(((edited + rejected) / total) * 100.0, 2) if total else 0.0
    return {
        "total_review_events": total,
        "accepted": accepted,
        "edited": edited,
        "rejected": rejected,
        "escalated": escalated,
        "correction_rate_percent": correction_rate,
        "by_concept": dict(sorted(by_concept.items())),
        "by_model": dict(sorted(by_model.items())),
    }
