"""Audit logging app.

Public surface is intentionally tiny: import the `log` helper from
`audit` and call it from your view / task / signal.

    from audit import log

    log("auth.user.created", actor=user, request=request)
"""

from .helpers import log

__all__ = ["log"]
