from django.conf import settings
from django.db import models


class AuditEvent(models.Model):
    """An immutable record of a single security- or product-relevant action.

    See `audit.helpers.log()` for the write path; this model should never be
    instantiated directly from view / task code.
    """

    # WHEN
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    # WHO
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    # Frozen snapshot - survives user deletion / email change.
    actor_email_snapshot = models.EmailField(blank=True)
    actor_ip = models.GenericIPAddressField(null=True, blank=True)
    # #127 - DB-level cap matches the 1024-byte slice the helper
    # already enforces (audit.helpers._USER_AGENT_MAX). Before this,
    # the field was a TextField with no DB-side bound; any code path
    # that bypassed `audit.helpers.log` could write an arbitrary blob.
    actor_user_agent = models.CharField(max_length=1024, blank=True)

    # WHAT
    action = models.CharField(max_length=64, db_index=True)
    category = models.CharField(max_length=32, db_index=True)

    # WHERE / TARGET - soft FK so the record survives target deletion.
    target_type = models.CharField(max_length=64, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    target_repr = models.CharField(max_length=255, blank=True)

    # CONTEXT
    metadata = models.JSONField(default=dict, blank=True)
    request_id = models.CharField(max_length=64, blank=True, db_index=True)
    success = models.BooleanField(default=True)
    # #127 - DB-level cap matches the 2048-byte slice the helper
    # already enforces (audit.helpers._ERROR_MAX). Same rationale as
    # actor_user_agent above: keep the contract enforceable when a
    # future code path forgets the helper.
    error_message = models.CharField(max_length=2048, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["category", "action", "-created_at"]),
            models.Index(fields=["actor", "-created_at"]),
        ]

    def __str__(self):
        who = self.actor_email_snapshot or (str(self.actor) if self.actor else "-")
        return f"{self.created_at:%Y-%m-%d %H:%M:%S} {self.category}/{self.action} {who}"
