"""Helpers wired into Unfold sidebar navigation entries.

`badge_new_contact_messages` is referenced by dotted path from
`UNFOLD["SIDEBAR"]["navigation"]` in settings.py - keep the signature
`(request) -> str | None`.
"""

from .choices import ContactStatus
from .models import ContactMessage


def badge_new_contact_messages(request):
    """Return the count of NEW contact messages as a string, or None.

    Unfold hides the badge when the value is falsy (`None` / empty),
    matching the pattern used by `_badge_pending_handwritten` etc.
    """
    count = ContactMessage.objects.filter(status=ContactStatus.NEW).count()
    return str(count) if count else None
