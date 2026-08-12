from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from unfold.admin import ModelAdmin
from unfold.contrib.filters.admin import ChoicesDropdownFilter
from unfold.decorators import action, display

from .choices import ContactSource, ContactStatus
from .models import ContactMessage


SOURCE_LABELS = {
    ContactSource.CONTACT_FORM.value: "info",
    ContactSource.BUG_REPORT.value: "warning",
}

STATUS_LABELS = {
    ContactStatus.NEW.value: "info",
    ContactStatus.READ.value: "secondary",
    ContactStatus.RESOLVED.value: "success",
    ContactStatus.SPAM.value: "danger",
}


@admin.register(ContactMessage)
class ContactMessageAdmin(ModelAdmin):
    list_display = (
        "short_id_display",
        "source_badge",
        "status_badge",
        "name",
        "email_link",
        "message_preview",
        "page_url",
        "created_at",
    )
    list_filter = (
        ("status", ChoicesDropdownFilter),
        ("source", ChoicesDropdownFilter),
        "created_at",
    )
    search_fields = ("id", "name", "email", "message", "page_url")
    ordering = ("-created_at",)
    list_per_page = 25
    readonly_fields = (
        "id",
        "name",
        "email",
        "message",
        "source",
        "page_url",
        "actor",
        "created_at",
        "updated_at",
    )

    fieldsets = (
        (
            _("Message"),
            {"fields": ("id", "name", "email", "message")},
        ),
        (
            _("Routing"),
            {"fields": ("source", "page_url", "actor")},
        ),
        (
            _("Triage"),
            {"fields": ("status", "admin_notes")},
        ),
        (
            _("Timestamps"),
            {"fields": ("created_at", "updated_at")},
        ),
    )

    actions = [
        "mark_as_read",
        "mark_as_resolved",
        "mark_as_spam",
        "recompute_actor",
    ]

    # Contact messages are created via the public API - block manual
    # creation in admin (avoids confusion + a missing-from form field).
    def has_add_permission(self, request):
        return False

    @display(description=_("ID"))
    def short_id_display(self, obj):
        return obj.short_id

    @display(
        description=_("Source"),
        ordering="source",
        label=SOURCE_LABELS,
    )
    def source_badge(self, obj):
        return obj.source

    @display(
        description=_("Status"),
        ordering="status",
        label=STATUS_LABELS,
    )
    def status_badge(self, obj):
        return obj.status

    @display(description=_("Email"))
    def email_link(self, obj):
        return format_html(
            '<a href="mailto:{0}" class="text-primary-600 hover:underline">{0}</a>',
            obj.email,
        )

    @display(description=_("Message"))
    def message_preview(self, obj):
        if not obj.message:
            return "-"
        return (
            obj.message[:80] + "…" if len(obj.message) > 80 else obj.message
        )

    @action(description=_("Mark as read"), icon="mark_email_read")
    def mark_as_read(self, request, queryset):
        updated = queryset.exclude(status=ContactStatus.READ).update(
            status=ContactStatus.READ
        )
        self.message_user(
            request, _(f"{updated} message(s) marked read."), messages.SUCCESS
        )

    @action(description=_("Mark as resolved"), icon="task_alt")
    def mark_as_resolved(self, request, queryset):
        updated = queryset.exclude(status=ContactStatus.RESOLVED).update(
            status=ContactStatus.RESOLVED
        )
        self.message_user(
            request,
            _(f"{updated} message(s) marked resolved."),
            messages.SUCCESS,
        )

    @action(description=_("Mark as spam"), icon="report")
    def mark_as_spam(self, request, queryset):
        updated = queryset.exclude(status=ContactStatus.SPAM).update(
            status=ContactStatus.SPAM
        )
        self.message_user(
            request, _(f"{updated} message(s) marked spam."), messages.SUCCESS
        )

    @action(
        description=_("Recompute actor from email"),
        icon="person_search",
    )
    def recompute_actor(self, request, queryset):
        User = get_user_model()
        resolved = 0
        for msg in queryset.filter(actor__isnull=True):
            user = User.objects.filter(email__iexact=msg.email).first()
            if user is not None:
                msg.actor = user
                msg.save(update_fields=["actor", "updated_at"])
                resolved += 1
        self.message_user(
            request,
            _(f"Linked actor on {resolved} message(s)."),
            messages.SUCCESS,
        )
