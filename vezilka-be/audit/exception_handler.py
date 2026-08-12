"""DRF exception handler that logs `throttle.blocked` events.

Wraps the default DRF exception_handler - falls through to it for the
response, but logs an audit event whenever the exception is `Throttled`.
"""

from rest_framework.exceptions import Throttled
from rest_framework.views import exception_handler as drf_exception_handler

from . import helpers


def audit_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)

    if isinstance(exc, Throttled):
        request = context.get("request") if isinstance(context, dict) else None
        view = context.get("view") if isinstance(context, dict) else None
        view_name = view.__class__.__name__ if view is not None else None
        helpers.log(
            "throttle.blocked",
            request=request,
            metadata={
                "view": view_name,
                "wait_seconds": getattr(exc, "wait", None),
                "detail": str(getattr(exc, "detail", "")) or None,
            },
            success=False,
            error="rate_limited",
        )

    return response
