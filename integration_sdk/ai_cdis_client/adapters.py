"""Declarative form mapping adapters keeping host app schemas decoupled."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class FieldMappingRule:
    target_field: str
    concept_code: str
    critical: bool = False
    protected: bool = False


@dataclass(frozen=True)
class FormMappingAdapter:
    """Defines which canonical concepts map into a host Django form."""

    form_code: str
    target_model: str
    allowed_doc_types: list[str]
    rules: list[FieldMappingRule]
    protected_fields: set[str] = field(default_factory=set)

    def to_payload(self) -> list[dict[str, Any]]:
        return [
            {
                "target_field": r.target_field,
                "concept_code": r.concept_code,
                "critical": r.critical,
                "protected": r.protected or (r.target_field in self.protected_fields),
            }
            for r in self.rules
        ]
