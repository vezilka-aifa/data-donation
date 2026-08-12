from django.contrib import admin
from django.db.models import Count
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import display
from unfold.contrib.filters.admin import ChoicesDropdownFilter

from .models import Organization, OrganizationInvitation, OrganizationMembership

ORG_INVITE_STATUS_LABELS = {
    "pending": "warning",
    "accepted": "success",
    "declined": "danger",
}


def _owner_link(obj):
    if obj.owner_id is None:
        return "-"
    label = getattr(obj.owner, "email", None) or getattr(obj.owner, "username", None)
    return format_html(
        '<a href="{}" class="text-primary-600 hover:underline">{}</a>',
        reverse("admin:authorization_user_change", args=[obj.owner_id]),
        label or str(obj.owner_id),
    )


class OrganizationMembershipInline(TabularInline):
    model = OrganizationMembership
    extra = 0
    raw_id_fields = ("user",)
    readonly_fields = ("joined_at",)


@admin.register(Organization)
class OrganizationAdmin(ModelAdmin):
    list_display = ("name", "owner_link", "member_count", "created_at")
    search_fields = ("name", "owner__username", "owner__email")
    list_select_related = ("owner",)
    raw_id_fields = ("owner",)
    readonly_fields = ("id", "created_at", "updated_at")
    ordering = ("-created_at",)
    list_per_page = 25
    inlines = [OrganizationMembershipInline]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(_member_count=Count("memberships", distinct=True))
        )

    @display(description=_("Owner"))
    def owner_link(self, obj):
        return _owner_link(obj)

    @display(description=_("Members"), ordering="_member_count")
    def member_count(self, obj):
        return getattr(obj, "_member_count", obj.memberships.count())


@admin.register(OrganizationInvitation)
class OrganizationInvitationAdmin(ModelAdmin):
    list_display = (
        "organization",
        "invited_user",
        "status_badge",
        "invited_by",
        "created_at",
    )
    list_filter = (("status", ChoicesDropdownFilter), "created_at")
    search_fields = (
        "organization__name",
        "invited_user__username",
        "invited_user__email",
    )
    list_select_related = ("organization", "invited_user", "invited_by")
    raw_id_fields = ("organization", "invited_user", "invited_by")
    readonly_fields = ("id", "created_at", "responded_at")
    ordering = ("-created_at",)
    list_per_page = 50

    # Invitations are created via the API; admin is for inspection only.
    def has_add_permission(self, request):
        return False

    @display(description=_("Status"), ordering="status", label=ORG_INVITE_STATUS_LABELS)
    def status_badge(self, obj):
        return obj.status
