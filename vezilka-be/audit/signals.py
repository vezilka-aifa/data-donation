"""Signal handlers that emit audit events for things that happen outside
the request/response views (Django admin actions, in particular).

Wired up in `audit.apps.AuditConfig.ready()`.
"""

import logging

from django.contrib.admin.models import (
    ADDITION,
    CHANGE,
    DELETION,
    LogEntry,
)
from django.db.models.signals import post_save
from django.dispatch import receiver

from . import helpers


logger = logging.getLogger(__name__)


_ACTION_FLAG_MAP = {
    ADDITION: "created",
    CHANGE: "changed",
    DELETION: "deleted",
}


@receiver(post_save, sender=LogEntry)
def _on_admin_log_entry(sender, instance: LogEntry, created: bool, **kwargs):
    """Emit an `admin.<model>.<verb>` event for every Django-admin mutation.

    We don't have access to the HTTP request inside a signal, so the actor
    IP / request_id will be blank; the actor itself, the target, and the
    change message are still captured.
    """
    # #126 - defensive try/except around the whole handler. `helpers.log`
    # already swallows its own exceptions, but the contract is implicit:
    # a future refactor that bypasses `helpers.log` and writes
    # `AuditEvent.objects.create` directly from a signal would crash the
    # admin save it's responding to (post_save receivers run in the same
    # transaction as the save itself). Wrapping the receiver body keeps
    # the safety boundary visible at the call site rather than assumed
    # across the helper.
    try:
        if not created:
            # LogEntry rows are append-only in Django admin; ignore the
            # very rare case of a save that isn't a create.
            return

        verb = _ACTION_FLAG_MAP.get(instance.action_flag, "unknown")
        content_type = instance.content_type
        model_name = (content_type.model if content_type else "unknown").lower()
        target_type = (
            f"{content_type.app_label}.{content_type.model}" if content_type else ""
        )

        helpers.log(
            f"admin.{model_name}.{verb}",
            actor=instance.user,
            target={
                "type": target_type,
                "id": str(instance.object_id or ""),
                "repr": instance.object_repr or "",
            },
            metadata={
                "change_message": instance.change_message[:1024] if instance.change_message else "",
                "action_flag": instance.action_flag,
            },
        )
    except Exception:
        logger.exception(
            "Audit signal _on_admin_log_entry failed; admin save will still commit"
        )
