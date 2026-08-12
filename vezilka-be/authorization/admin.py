from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from unfold.admin import ModelAdmin, StackedInline
from unfold.decorators import action, display
from unfold.forms import (
    AdminPasswordChangeForm,
    UserChangeForm,
    UserCreationForm,
)

from donations.leaderboard_points import recalculate_user_points
from donations.models import AudioSubmission, HandwrittenSubmission

from .models import SocialAccount, User


class HandwrittenSubmissionInline(StackedInline):
    model = HandwrittenSubmission
    fk_name = "owner"
    extra = 0
    fields = (
        "id",
        "status",
        "type_of_text",
        "character_length",
        "awarded_points",
        "created_at",
    )
    readonly_fields = ("id", "character_length", "awarded_points", "created_at")
    show_change_link = True
    can_delete = False
    verbose_name = _("Handwritten submission")
    verbose_name_plural = _("Handwritten submissions")


class AudioSubmissionInline(StackedInline):
    model = AudioSubmission
    fk_name = "owner"
    extra = 0
    fields = (
        "id",
        "status",
        "audio_duration",
        "character_length",
        "awarded_points",
        "created_at",
    )
    readonly_fields = ("id", "character_length", "awarded_points", "created_at")
    show_change_link = True
    can_delete = False
    verbose_name = _("Audio submission")
    verbose_name_plural = _("Audio submissions")


@admin.register(User)
class UserAdmin(ModelAdmin, BaseUserAdmin):
    """Django's `UserAdmin` provides the password-change plumbing; Unfold
    layers on the modern shell. MRO matters - Unfold must come first so
    its `change_user_password_template` etc. take precedence.
    """

    # Pull in Unfold's drop-in form replacements so password fields render
    # in the Unfold styling instead of the stock Django admin look.
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm

    list_display = (
        "email",
        "username",
        "full_name",
        "points_summary",
        "is_staff",
        "is_active",
        "created_at",
    )
    list_filter = (
        "is_staff",
        "is_superuser",
        "is_active",
        ("onboarding_completed_at", admin.EmptyFieldListFilter),
        "created_at",
    )
    search_fields = ("email", "username", "first_name", "last_name")
    ordering = ("-created_at",)
    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
        "last_login",
        "email_setup_completed_at",
        "onboarding_completed_at",
        "terms_accepted_at",
        "terms_version",
        "privacy_accepted_at",
        "privacy_version",
    )
    list_per_page = 25
    actions = ["recalculate_points"]

    fieldsets = (
        (
            _("Account"),
            {
                "fields": (
                    "id",
                    "email",
                    "password",
                    "username",
                    "first_name",
                    "last_name",
                ),
            },
        ),
        (
            _("Points"),
            {
                "fields": (
                    "audio_points",
                    "handwritten_points",
                    "ocr_points",
                    "scanned_text_points",
                    "raw_text_points",
                    "review_points",
                    "total_points",
                    "leaderboard_points",
                ),
            },
        ),
        (
            _("Permissions"),
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                ),
            },
        ),
        (
            _("Dates"),
            {
                "fields": (
                    "last_login",
                    "created_at",
                    "updated_at",
                    "email_setup_completed_at",
                    "onboarding_completed_at",
                    "terms_accepted_at",
                    "terms_version",
                    "privacy_accepted_at",
                    "privacy_version",
                ),
                "classes": ("collapse",),
            },
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "username",
                    "first_name",
                    "last_name",
                    "password1",
                    "password2",
                ),
            },
        ),
    )

    inlines = [HandwrittenSubmissionInline, AudioSubmissionInline]

    @display(description=_("Name"))
    def full_name(self, obj):
        full = f"{obj.first_name or ''} {obj.last_name or ''}".strip()
        return full or "-"

    @display(description=_("Points"))
    def points_summary(self, obj):
        return format_html(
            '<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">'
            '<span class="vezilka-pill" style="background:#fef3c7;color:#92400e;">'
            '<span class="material-symbols-outlined">mic</span>{}</span>'
            '<span class="vezilka-pill" style="background:#fee2e2;color:#991b1b;">'
            '<span class="material-symbols-outlined">edit_note</span>{}</span>'
            '<span class="vezilka-pill" style="background:#e0e7ff;color:#3730a3;">'
            '<span class="material-symbols-outlined">document_scanner</span>{}</span>'
            '<span class="vezilka-pill" style="background:#dcfce7;color:#166534;">'
            '<span class="material-symbols-outlined">fact_check</span>{}</span>'
            '<strong style="margin-left:4px;">{}</strong>'
            "</div>",
            obj.audio_points,
            obj.handwritten_points,
            obj.ocr_points,
            obj.review_points,
            int(obj.leaderboard_points or 0),
        )

    @action(description=_("Recalculate points"), icon="restart_alt")
    def recalculate_points(self, request, queryset):
        for user in queryset:
            recalculate_user_points(user.pk)
        self.message_user(
            request,
            _(f"Recalculated points for {queryset.count()} user(s)."),
            messages.SUCCESS,
        )


@admin.register(SocialAccount)
class SocialAccountAdmin(ModelAdmin):
    """Read-only listing of linked OAuth identities.

    `provider_uid` is sensitive (it's the third-party stable identifier) so
    we expose it only to superusers. Everything is read-only - admins should
    not mutate identity links.
    """

    list_display = (
        "user_link",
        "provider_badge",
        "email_at_link",
        "created_at",
        "last_login_at",
    )
    # `user_link` accesses obj.user.email; without this, each row in the
    # changelist fires +1 query.
    list_select_related = ("user",)
    list_filter = ("provider", "created_at")
    search_fields = ("user__email", "user__username", "email_at_link")
    ordering = ("-created_at",)
    readonly_fields = (
        "id",
        "user",
        "provider",
        "provider_uid",
        "email_at_link",
        "created_at",
        "last_login_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def get_fields(self, request, obj=None):
        base = [
            "id",
            "user",
            "provider",
            "email_at_link",
            "created_at",
            "last_login_at",
        ]
        if request.user.is_superuser:
            base.insert(3, "provider_uid")
        return base

    @display(description=_("User"))
    def user_link(self, obj):
        if obj.user_id is None:
            return "-"
        return format_html(
            '<a href="{}" class="text-primary-600 hover:underline">{}</a>',
            reverse("admin:authorization_user_change", args=[obj.user_id]),
            obj.user.email,
        )

    @display(description=_("Provider"))
    def provider_badge(self, obj):
        icon = {"google": "g_translate", "facebook": "facebook"}.get(
            obj.provider, "share"
        )
        return format_html(
            '<span class="vezilka-pill" style="background:#f3f4f6;color:#374151;">'
            '<span class="material-symbols-outlined">{}</span>{}</span>',
            icon,
            obj.provider,
        )
