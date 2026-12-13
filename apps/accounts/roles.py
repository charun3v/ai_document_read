"""Role-based access control definitions for hospital clinical workflows."""

from __future__ import annotations

from django.db import models


class ClinicalRole(models.TextChoices):
    FRONT_DESK = "FRONT_DESK", "Front Desk / Registration"
    NURSING = "NURSING", "Nursing Staff"
    DATA_ENTRY = "DATA_ENTRY", "Data Entry Operator"
    RESIDENT = "RESIDENT", "Resident Doctor"
    CONSULTANT = "CONSULTANT", "Consultant"
    ADMIN = "ADMIN", "System Administrator"


UPLOAD_ALLOWED_ROLES: frozenset[str] = frozenset(
    {
        ClinicalRole.FRONT_DESK,
        ClinicalRole.NURSING,
        ClinicalRole.DATA_ENTRY,
        ClinicalRole.RESIDENT,
        ClinicalRole.CONSULTANT,
    }
)

ROUTINE_APPROVAL_ROLES: frozenset[str] = frozenset(
    {
        ClinicalRole.RESIDENT,
        ClinicalRole.CONSULTANT,
    }
)

CRITICAL_APPROVAL_ROLES: frozenset[str] = frozenset(
    {
        ClinicalRole.CONSULTANT,
    }
)


def can_upload_documents(role: str) -> bool:
    return role in UPLOAD_ALLOWED_ROLES


def can_approve_routine(role: str) -> bool:
    return role in ROUTINE_APPROVAL_ROLES


def can_approve_critical(role: str) -> bool:
    return role in CRITICAL_APPROVAL_ROLES
