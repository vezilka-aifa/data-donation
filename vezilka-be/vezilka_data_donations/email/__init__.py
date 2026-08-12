"""Provider-neutral re-export for the project's transactional email transport.

Callers import ``send_email`` and ``TRANSIENT_EMAIL_ERRORS`` from this
package, not from the underlying client module - so swapping providers
in the future only touches this file.
"""

from .m365_client import TRANSIENT_EMAIL_ERRORS, send_email

__all__ = ["TRANSIENT_EMAIL_ERRORS", "send_email"]
