from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import ContactMessage


def _valid_payload(**overrides):
    data = {
        "name": "Test User",
        "email": "test@example.com",
        "message": "Hello, this is a contact message.",
        "source": "contact_form",
        # PAGE_URL_VALIDATOR requires the path-only form starting with "/".
        "page_url": "/contact",
    }
    data.update(overrides)
    return data


class ContactMessageThrottlePerIPTests(APITestCase):
    """Regression for #119 - DRF's NUM_PROXIES was unset, so per-IP
    throttles (ContactMessageThrottle and friends) collapsed every
    external client into ONE global bucket behind nginx. With
    REST_FRAMEWORK.NUM_PROXIES=1, BaseThrottle.get_ident now reads the
    last entry of X-Forwarded-For (which nginx populates via
    `$proxy_add_x_forwarded_for`, so spoofed XFF is harmlessly
    overridden by the real peer IP).
    """

    def setUp(self):
        cache.clear()
        self.url = reverse("contact:message-create")

    def tearDown(self):
        cache.clear()

    @override_settings(CONTACT_MESSAGE_THROTTLE_RATE="2/hour")
    def test_each_client_ip_has_its_own_throttle_bucket(self):
        # Client A: 2 successful posts (= the budget), then 429 on the third.
        for i in range(2):
            r = self.client.post(
                self.url,
                _valid_payload(message=f"msg {i}"),
                format="json",
                HTTP_X_FORWARDED_FOR="203.0.113.10",
            )
            self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)

        burned = self.client.post(
            self.url,
            _valid_payload(message="overflow"),
            format="json",
            HTTP_X_FORWARDED_FOR="203.0.113.10",
        )
        self.assertEqual(burned.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        # Client B (different IP) must still have its full budget.
        fresh = self.client.post(
            self.url,
            _valid_payload(message="client B first"),
            format="json",
            HTTP_X_FORWARDED_FOR="198.51.100.42",
        )
        self.assertEqual(fresh.status_code, status.HTTP_201_CREATED)

    @override_settings(CONTACT_MESSAGE_THROTTLE_RATE="1/hour")
    def test_spoofed_prefix_in_xff_does_not_grant_fresh_bucket(self):
        # The fix relies on nginx appending the real peer IP to whatever
        # the client sent via $proxy_add_x_forwarded_for. With NUM_PROXIES=1,
        # DRF reads the LAST entry. A spoofer who sends
        # `X-Forwarded-For: 1.2.3.4` and arrives from nginx will have
        # XFF = `1.2.3.4, <nginx-peer-ip>`, and the last entry wins.
        # Simulate that here: same trailing peer IP across two requests
        # with different spoofed prefixes - they must share the bucket.
        first = self.client.post(
            self.url,
            _valid_payload(),
            format="json",
            HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.99",
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)

        second = self.client.post(
            self.url,
            _valid_payload(message="second attempt"),
            format="json",
            HTTP_X_FORWARDED_FOR="5.6.7.8, 203.0.113.99",
        )
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_get_ident_reads_xff_last_entry(self):
        # Direct check on DRF's get_ident - proves the NUM_PROXIES wiring
        # without depending on view behaviour.
        from rest_framework.request import Request
        from rest_framework.throttling import BaseThrottle
        from django.test import RequestFactory

        rf = RequestFactory()
        http_request = rf.get(
            "/api/contact/messages/",
            HTTP_X_FORWARDED_FOR="1.2.3.4, 198.51.100.7",
            REMOTE_ADDR="172.18.0.5",  # nginx container IP shape
        )
        request = Request(http_request)
        self.assertEqual(BaseThrottle().get_ident(request), "198.51.100.7")


class ContactMessageHoneypotTests(APITestCase):
    """Coverage smoke test for the honeypot path so the rate-limit fix
    doesn't accidentally regress it."""

    def setUp(self):
        cache.clear()
        self.url = reverse("contact:message-create")

    def tearDown(self):
        cache.clear()

    def test_honeypot_field_short_circuits_with_synthetic_201_and_no_row(self):
        before = ContactMessage.objects.count()
        response = self.client.post(
            self.url,
            _valid_payload(website="https://buy-cheap-pills.example"),
            format="json",
            HTTP_X_FORWARDED_FOR="203.0.113.50",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(response.data["id"])
        self.assertEqual(ContactMessage.objects.count(), before)
