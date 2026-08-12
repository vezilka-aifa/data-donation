"""Unit tests for the audit foundation.

PR1 scope: helper + middleware only. Integration tests for each capture
point land with PR2 alongside the wiring changes.
"""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.http import HttpResponse
from django.test import RequestFactory, TestCase

import audit
from audit.middleware import RequestIdMiddleware
from audit.models import AuditEvent

User = get_user_model()


def _make_request(path: str = "/", user=None, headers: dict | None = None):
    factory = RequestFactory()
    meta = {}
    for key, value in (headers or {}).items():
        meta[f"HTTP_{key.replace('-', '_').upper()}"] = value
    request = factory.get(path, **meta)
    if user is not None:
        request.user = user
    return request


class AuditLogHelperTests(TestCase):
    def test_log_writes_event_with_minimal_args(self):
        event = audit.log("auth.user.created")

        self.assertIsNotNone(event)
        self.assertEqual(AuditEvent.objects.count(), 1)
        saved = AuditEvent.objects.first()
        self.assertEqual(saved.action, "auth.user.created")
        self.assertEqual(saved.category, "auth")
        self.assertTrue(saved.success)
        self.assertEqual(saved.metadata, {})
        self.assertEqual(saved.actor_email_snapshot, "")
        self.assertIsNone(saved.actor)

    def test_log_derives_category_from_action_prefix(self):
        audit.log("donation.uploaded")
        audit.log("ocr.completed")
        audit.log("standalone")

        categories = list(
            AuditEvent.objects.order_by("created_at").values_list(
                "category", flat=True
            )
        )
        self.assertEqual(categories, ["donation", "ocr", "standalone"])

    def test_log_with_request_extracts_ip_ua_and_request_id(self):
        request = _make_request(
            headers={
                "X-Real-IP": "203.0.113.7",
                "User-Agent": "pytest-runner/1.0",
                "X-Request-ID": "rid-deadbeef",
            }
        )
        # Apply middleware so request.audit_request_id is set.
        RequestIdMiddleware(lambda r: HttpResponse("ok"))(request)

        audit.log("test.event", request=request)

        saved = AuditEvent.objects.first()
        self.assertEqual(saved.actor_ip, "203.0.113.7")
        self.assertEqual(saved.actor_user_agent, "pytest-runner/1.0")
        self.assertEqual(saved.request_id, "rid-deadbeef")

    def test_log_uses_x_forwarded_for_when_x_real_ip_missing(self):
        request = _make_request(
            headers={"X-Forwarded-For": "198.51.100.42, 10.0.0.1, 10.0.0.2"}
        )

        audit.log("test.event", request=request)

        saved = AuditEvent.objects.first()
        self.assertEqual(saved.actor_ip, "198.51.100.42")

    def test_log_records_authenticated_actor(self):
        user = User.objects.create_user(
            email="alice@example.com", username="alice", password="x"
        )
        request = _make_request(user=user)

        audit.log("auth.user.login.success", request=request)

        saved = AuditEvent.objects.first()
        self.assertEqual(saved.actor, user)
        self.assertEqual(saved.actor_email_snapshot, "alice@example.com")

    def test_log_anonymous_donation_metadata(self):
        audit.log(
            "donation.uploaded",
            metadata={
                "reservation_token_prefix": "abcd1234",
                "size_bytes": 1234,
                "mime": "audio/webm",
            },
        )

        saved = AuditEvent.objects.first()
        self.assertIsNone(saved.actor)
        self.assertEqual(saved.metadata["reservation_token_prefix"], "abcd1234")
        self.assertEqual(saved.metadata["size_bytes"], 1234)

    def test_log_freezes_target_repr_through_deletion(self):
        user = User.objects.create_user(
            email="bob@example.com", username="bob", password="x"
        )

        audit.log("admin.user.viewed", target=user)

        saved = AuditEvent.objects.first()
        self.assertEqual(saved.target_type, "authorization.user")
        self.assertEqual(saved.target_id, str(user.pk))
        self.assertTrue(saved.target_repr)

        # Deleting the target must not blank the audit row.
        frozen_repr = saved.target_repr
        user.delete()
        saved.refresh_from_db()
        self.assertEqual(saved.target_repr, frozen_repr)

    def test_log_accepts_target_dict(self):
        audit.log(
            "ocr.completed",
            target={"type": "donations.ocrsubmission", "id": "abc", "repr": "job abc"},
        )

        saved = AuditEvent.objects.first()
        self.assertEqual(saved.target_type, "donations.ocrsubmission")
        self.assertEqual(saved.target_id, "abc")
        self.assertEqual(saved.target_repr, "job abc")

    def test_log_records_failure_with_error_message(self):
        audit.log(
            "auth.user.login.failed",
            success=False,
            error=ValueError("bad credentials"),
            metadata={"email_attempted": "x@y.z"},
        )

        saved = AuditEvent.objects.first()
        self.assertFalse(saved.success)
        self.assertEqual(saved.error_message, "bad credentials")

    def test_log_is_fail_soft_on_db_error(self):
        with patch.object(
            AuditEvent.objects, "create", side_effect=RuntimeError("boom")
        ):
            result = audit.log("test.event")

        self.assertIsNone(result)
        self.assertEqual(AuditEvent.objects.count(), 0)

    def test_actor_kw_overrides_request_user(self):
        anon = _make_request()
        actor = User.objects.create_user(
            email="explicit@example.com", username="explicit", password="x"
        )

        audit.log("auth.user.password_reset.requested", actor=actor, request=anon)

        saved = AuditEvent.objects.first()
        self.assertEqual(saved.actor, actor)


class RequestIdMiddlewareTests(TestCase):
    def test_generates_fresh_uuid_when_header_missing(self):
        request = _make_request()
        middleware = RequestIdMiddleware(lambda r: HttpResponse("ok"))

        response = middleware(request)

        self.assertTrue(hasattr(request, "audit_request_id"))
        self.assertEqual(len(request.audit_request_id), 32)
        self.assertEqual(response["X-Request-ID"], request.audit_request_id)

    def test_propagates_incoming_request_id(self):
        request = _make_request(headers={"X-Request-ID": "client-supplied-id"})
        middleware = RequestIdMiddleware(lambda r: HttpResponse("ok"))

        response = middleware(request)

        self.assertEqual(request.audit_request_id, "client-supplied-id")
        self.assertEqual(response["X-Request-ID"], "client-supplied-id")
