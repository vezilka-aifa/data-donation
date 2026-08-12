import json

from django.contrib import admin
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _

from unfold.admin import ModelAdmin
from unfold.contrib.filters.admin import ChoicesDropdownFilter
from unfold.decorators import display

from .models import AuditEvent


# Stable, distinct colour for each category. Anything unknown falls
# through to a muted gray pill so unexpected categories still render
# cleanly without claiming a meaning they don't have.
AUDIT_CATEGORY_COLORS = {
    "auth": ("#e0e7ff", "#3730a3"),
    "session": ("#dbeafe", "#1e40af"),
    "submission": ("#fef3c7", "#92400e"),
    "admin": ("#fee2e2", "#991b1b"),
    "ocr": ("#dcfce7", "#166534"),
    "donation": ("#fde68a", "#78350f"),
    "user": ("#f3e8ff", "#6b21a8"),
}


@admin.register(AuditEvent)
class AuditEventAdmin(ModelAdmin):
    list_display = (
        "created_at",
        "category_badge",
        "action",
        "actor_email_snapshot",
        "actor_ip",
        "success_badge",
        "target_repr",
    )
    list_filter = (
        ("category", ChoicesDropdownFilter),
        "action",
        "success",
        "created_at",
    )
    search_fields = (
        "actor_email_snapshot",
        "actor_ip",
        "request_id",
        "target_repr",
        "target_id",
        "target_type",
    )
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    readonly_fields = (
        "created_at",
        "actor",
        "actor_email_snapshot",
        "actor_ip",
        "actor_user_agent",
        "action",
        "category",
        "target_type",
        "target_id",
        "target_repr",
        "metadata_pretty",
        "request_id",
        "success",
        "error_message",
    )
    exclude = ("metadata",)
    list_per_page = 50

    @display(description=_("Category"))
    def category_badge(self, obj):
        bg, fg = AUDIT_CATEGORY_COLORS.get(
            obj.category, ("#f3f4f6", "#374151")
        )
        return format_html(
            '<span class="vezilka-pill" style="background:{};color:{};">{}</span>',
            bg,
            fg,
            obj.category,
        )

    @display(description=_("Result"))
    def success_badge(self, obj):
        if obj.success:
            return mark_safe(
                '<span class="vezilka-pill" style="background:#d1fae5;color:#065f46;">'
                '<span class="material-symbols-outlined">check_circle</span>ok</span>'
            )
        return mark_safe(
            '<span class="vezilka-pill" style="background:#fee2e2;color:#991b1b;">'
            '<span class="material-symbols-outlined">error</span>fail</span>'
        )

    @display(description=_("Metadata"))
    def metadata_pretty(self, obj):
        try:
            payload = json.dumps(
                obj.metadata, indent=2, ensure_ascii=False, sort_keys=True
            )
        except (TypeError, ValueError):
            payload = str(obj.metadata)
        return format_html(
            '<pre style="margin:0;max-height:480px;overflow:auto;background:#0f0c0a;color:#f5f0e8;'
            'padding:12px;border-radius:8px;font-size:12px;">{}</pre>',
            payload,
        )

    # Audit log is append-only - block create/edit/delete from the admin UI.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    # Audit log carries PII (actor emails + IPs + UA fingerprints + submission
    # metadata). Restrict view to superusers OR users explicitly granted
    # `audit.view_auditevent`. To promote a non-superuser, add them to a
    # Group (e.g. "Audit reviewers") that holds that permission - don't grant
    # it to the default staff group. Per issue #27.
    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser or request.user.has_perm(
            "audit.view_auditevent"
        )

    def has_module_permission(self, request):
        return self.has_view_permission(request)
