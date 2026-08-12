import uuid

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

from .choices import ContactSource, ContactStatus


PAGE_URL_VALIDATOR = RegexValidator(
    regex=r"^/[A-Za-z0-9_\-/?&=.%~+]*$",
    message=(
        "page_url must start with '/' and contain only URL-safe characters."
    ),
)


class ContactMessage(models.Model):
    """A single user-submitted contact message or bug report.

    Submissions arrive via `POST /api/contact/messages/`. User fields are
    immutable after creation (read-only in admin); admins only edit
    `status` and `admin_notes` for triage.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    email = models.EmailField()
    message = models.TextField(max_length=5000)
    source = models.CharField(
        max_length=24,
        choices=ContactSource.choices,
        default=ContactSource.CONTACT_FORM,
    )
    status = models.CharField(
        max_length=16,
        choices=ContactStatus.choices,
        default=ContactStatus.NEW,
    )
    page_url = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        validators=[PAGE_URL_VALIDATOR],
        db_comment=(
            "Path the user was on when submitting (bug widget only); "
            "always begins with '/'. Query strings stripped client-side."
        ),
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="contact_messages",
        db_comment=(
            "Set iff the submitter was authenticated. SET_NULL preserves "
            "the message after user deletion."
        ),
    )
    admin_notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"]),
            models.Index(fields=["source", "-created_at"]),
            models.Index(fields=["email"]),
        ]

    def __str__(self):
        return f"{self.get_source_display()} from {self.email} ({self.status})"

    @property
    def short_id(self):
        return str(self.id)[:8]
