"""Admin registration for review sessions, events, and identity overrides."""

from django.contrib import admin
from django.http import HttpRequest

from apps.review.models import FieldReviewEvent, IdentityOverrideEvent, ReviewSession


@admin.register(ReviewSession)
class ReviewSessionAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("id", "segment", "reviewer_id", "reviewer_role", "status", "lock_expires_at")
    list_filter = ("status", "reviewer_role")


@admin.register(FieldReviewEvent)
class FieldReviewEventAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("id", "observation", "action", "reviewer_id", "created_at")
    list_filter = ("action", "reviewer_role")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False


@admin.register(IdentityOverrideEvent)
class IdentityOverrideEventAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("document", "previous_status", "resolved_status", "reviewer_id", "created_at")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False
