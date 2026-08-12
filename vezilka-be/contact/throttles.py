from django.conf import settings
from rest_framework.throttling import SimpleRateThrottle


class ContactMessageThrottle(SimpleRateThrottle):
    """IP-keyed throttle on inbound contact messages.

    Mirrors `authorization.throttles.RegistrationThrottle`. Default rate
    is `5/hour`; override via env `CONTACT_MESSAGE_THROTTLE_RATE`.
    """

    scope = "contact_message"

    def get_rate(self):
        return getattr(settings, "CONTACT_MESSAGE_THROTTLE_RATE", "5/hour")

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }
