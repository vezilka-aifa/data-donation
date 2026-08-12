"""Coverage for OCRConcurrentSubmissionThrottle.

Tests the throttle in isolation (no view, no URL routing) - wire-up
against the upload view is exercised in the integration tests."""

from unittest.mock import MagicMock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from donations.choices import OCRSubmissionStatus
from donations.models import OCRSubmission
from donations.throttles import OCRConcurrentSubmissionThrottle, hash_client_ip


User = get_user_model()


def _fake_request(*, user=None, ip="203.0.113.1"):
    """Minimal stand-in for an HttpRequest sufficient for the throttle's
    `request.user` + `BaseThrottle.get_ident()` access. Both REMOTE_ADDR
    and X-Forwarded-For are set to the same IP so the test outcome is
    independent of REST_FRAMEWORK.NUM_PROXIES (production sets it to 1
    to read the last X-Forwarded-For entry behind nginx)."""
    req = MagicMock()
    if user is None:
        req.user.is_authenticated = False
    else:
        req.user.is_authenticated = True
        req.user = user
    req.META = {"REMOTE_ADDR": ip, "HTTP_X_FORWARDED_FOR": ip}
    return req


@override_settings(
    OCR_MAX_CONCURRENT_PER_IP_ANON=1,
    OCR_MAX_CONCURRENT_PER_USER_AUTH=3,
)
class OCRConcurrentSubmissionThrottleTests(TestCase):
    def setUp(self):
        self.throttle = OCRConcurrentSubmissionThrottle()
        self.user = User.objects.create_user(
            email="test@example.com",
            password="x",
            username="ocr_throttle_primary",
            first_name="Throttle",
            last_name="Primary",
        )

    def test_anon_first_submission_allowed(self):
        req = _fake_request(ip="203.0.113.1")
        self.assertTrue(self.throttle.allow_request(req, view=None))

    def test_anon_second_concurrent_blocked(self):
        OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            owner_ip_hash=hash_client_ip("203.0.113.1"),
            page_count=5,
        )
        req = _fake_request(ip="203.0.113.1")
        self.assertFalse(self.throttle.allow_request(req, view=None))

    def test_anon_different_ip_not_blocked(self):
        OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            owner_ip_hash=hash_client_ip("203.0.113.1"),
            page_count=5,
        )
        req = _fake_request(ip="203.0.113.2")
        self.assertTrue(self.throttle.allow_request(req, view=None))

    def test_anon_terminal_status_does_not_count(self):
        for status in (
            OCRSubmissionStatus.READY,
            OCRSubmissionStatus.COMPLETED,
            OCRSubmissionStatus.FAILED,
            OCRSubmissionStatus.CANCELLED,
            OCRSubmissionStatus.EDITED,
        ):
            OCRSubmission.objects.create(
                status=status,
                owner_ip_hash=hash_client_ip("203.0.113.1"),
                page_count=5,
            )
        req = _fake_request(ip="203.0.113.1")
        self.assertTrue(self.throttle.allow_request(req, view=None))

    def test_auth_user_higher_cap(self):
        # Two PROCESSING jobs in flight - still under the auth cap of 3
        for _ in range(2):
            OCRSubmission.objects.create(
                status=OCRSubmissionStatus.PROCESSING,
                owner=self.user,
                page_count=5,
            )
        req = _fake_request(user=self.user)
        self.assertTrue(self.throttle.allow_request(req, view=None))

    def test_auth_user_third_concurrent_blocked(self):
        for _ in range(3):
            OCRSubmission.objects.create(
                status=OCRSubmissionStatus.PROCESSING,
                owner=self.user,
                page_count=5,
            )
        req = _fake_request(user=self.user)
        self.assertFalse(self.throttle.allow_request(req, view=None))

    def test_auth_users_dont_share_a_bucket(self):
        other = User.objects.create_user(
            email="other@example.com",
            password="x",
            username="ocr_throttle_other",
            first_name="Throttle",
            last_name="Other",
        )
        for _ in range(3):
            OCRSubmission.objects.create(
                status=OCRSubmissionStatus.PROCESSING,
                owner=other,
                page_count=5,
            )
        req = _fake_request(user=self.user)
        self.assertTrue(self.throttle.allow_request(req, view=None))

    def test_wait_returns_none(self):
        self.assertIsNone(self.throttle.wait())


class HashClientIpTests(TestCase):
    def test_stable_across_calls(self):
        a = hash_client_ip("203.0.113.1")
        b = hash_client_ip("203.0.113.1")
        self.assertEqual(a, b)
        self.assertEqual(len(a), 64)

    def test_different_inputs_different_hashes(self):
        self.assertNotEqual(
            hash_client_ip("203.0.113.1"),
            hash_client_ip("203.0.113.2"),
        )
