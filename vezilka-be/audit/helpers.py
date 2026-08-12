"""Single-entry write helper for audit events.

Design notes:
- Fails soft. Any exception during the audit write is logged via Python
  logging and swallowed; the caller's request / task is never broken by an
  audit failure.
- Accepts both a `request` (Django HttpRequest) and an `actor` (User). If
  `actor` is omitted but the request carries an authenticated user, we use
  that. Otherwise the event is anonymous.
- `target` can be a Django model instance, a dict
  (`{"type": "...", "id": "...", "repr": "..."}`), or `None`.
- `category` is derived from the leading segment of `action`
  ("auth.user.created" → "auth").
"""

from __future__ import annotations

import logging
from typing import Any, Mapping, Optional

from django.db import models

logger = logging.getLogger(__name__)

_USER_AGENT_MAX = 1024
_ERROR_MAX = 2048


def log(
    action: str,
    *,
    actor: Optional[Any] = None,
    target: Optional[Any] = None,
    metadata: Optional[Mapping[str, Any]] = None,
    request: Optional[Any] = None,
    success: bool = True,
    error: Optional[Any] = None,
):
    """Record an audit event. Returns the saved instance, or `None` on failure."""
    try:
        # Local import keeps the model out of module import time (avoids
        # AppRegistryNotReady when this helper is imported very early).
        from .models import AuditEvent

        category = action.split(".", 1)[0] if "." in action else action

        # Resolve actor
        if actor is None and request is not None:
            user = getattr(request, "user", None)
            if user is not None and getattr(user, "is_authenticated", False):
                actor = user

        actor_pk = getattr(actor, "pk", None)
        if actor_pk is None:
            actor = None
        actor_email = (getattr(actor, "email", "") or "") if actor else ""

        # Request-bound context
        actor_ip: Optional[str] = None
        actor_user_agent = ""
        request_id = ""
        if request is not None:
            actor_ip = _client_ip(request)
            actor_user_agent = (request.META.get("HTTP_USER_AGENT", "") or "")[
                :_USER_AGENT_MAX
            ]
            request_id = getattr(request, "audit_request_id", "") or ""

        # Target
        target_type, target_id, target_repr = _resolve_target(target)

        # Error
        error_message = ""
        if error is not None:
            error_message = (str(error) or "")[:_ERROR_MAX]

        return AuditEvent.objects.create(
            action=action[:64],
            category=category[:32],
            actor=actor,
            actor_email_snapshot=actor_email[:254],
            actor_ip=actor_ip,
            actor_user_agent=actor_user_agent,
            target_type=target_type[:64],
            target_id=target_id[:64],
            target_repr=target_repr[:255],
            metadata=dict(metadata) if metadata else {},
            request_id=request_id[:64],
            success=bool(success),
            error_message=error_message,
        )
    except Exception:
        logger.exception(
            "audit.log failed for action=%r; event NOT recorded", action
        )
        return None


def _resolve_target(target: Any) -> tuple[str, str, str]:
    if target is None:
        return "", "", ""
    if isinstance(target, models.Model):
        try:
            from django.contrib.contenttypes.models import ContentType

            ct = ContentType.objects.get_for_model(target.__class__)
            label = f"{ct.app_label}.{ct.model}"
        except Exception:
            label = target.__class__.__name__.lower()
        pk = target.pk
        return label, ("" if pk is None else str(pk)), str(target)[:255]
    if isinstance(target, Mapping):
        return (
            str(target.get("type", "")),
            str(target.get("id", "")),
            str(target.get("repr", "")),
        )
    return "", "", str(target)[:255]


def _client_ip(request: Any) -> Optional[str]:
    """Read the client IP. Trusts a single nginx hop in front of the app.

    Reads `X-Real-IP` (set by our nginx) first, then falls back to the
    left-most `X-Forwarded-For` entry, then `REMOTE_ADDR`.
    """
    real_ip = request.META.get("HTTP_X_REAL_IP")
    if real_ip:
        return real_ip.strip()
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR")
