"""Integration tests for the audit capture points wired in PR 2.

One end-to-end test per taxonomy category. Each test hits a real DRF
endpoint and asserts that the expected `AuditEvent` row(s) land.

PR 1's unit tests (`tests/test_audit.py`) already cover the helper +
middleware in isolation.
"""

from unittest.mock import patch

from django.contrib.admin.models import ADDITION, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from audit.models import AuditEvent

User = get_user_model()


class AuthAuditTests(TestCase):
    """`auth.*` events at the registration + login surfaces."""

    def test_user_registration_emits_auth_user_created(self):
        client = APIClient()
        with patch("authorization.views._enqueue_confirmation_email"):
            response = client.post(
                reverse("user-register"),
                {
                    "email": "alice@example.com",
                    "username": "alice",
                    "password": "Tr0ub4dor&3xyz",
                    "password_confirm": "Tr0ub4dor&3xyz",
                    "first_name": "Alice",
                    "last_name": "Tester",
                    "terms_accepted": True,
                    "privacy_accepted": True,
                },
                format="json",
            )
        self.assertEqual(response.status_code, 201)
        event = AuditEvent.objects.get(action="auth.user.created")
        self.assertEqual(event.category, "auth")
        self.assertEqual(event.actor_email_snapshot, "alice@example.com")
        self.assertEqual(event.metadata.get("via"), "password")
        self.assertTrue(event.success)

    def test_login_failure_records_event(self):
        User.objects.create_user(
            email="bob@example.com",
            username="bob",
            password="correct horse battery staple",
            is_active=True,
        )
        # Confirm the email so the failure path is "bad credentials", not
        # "email not confirmed".
        User.objects.filter(email="bob@example.com").update(
            email_confirmed_at="2026-01-01T00:00:00Z"
        )

        client = APIClient()
        response = client.post(
            reverse("token_obtain_pair"),
            {"email": "bob@example.com", "password": "wrong-password"},
            format="json",
        )

        self.assertNotEqual(response.status_code, 200)
        event = AuditEvent.objects.filter(action="auth.user.login.failed").first()
        self.assertIsNotNone(event)
        self.assertFalse(event.success)
        self.assertEqual(event.error_message, "invalid_credentials")
        self.assertEqual(event.metadata.get("email_attempted"), "bob@example.com")


class DonationAuditTests(TestCase):
    """`donation.*` events on the submission endpoints."""

    def test_handwritten_submission_emits_uploaded_and_created(self):
        # Exercise `_audit_submission_created` directly with a stand-in
        # submission + serializer; the helper only reads attributes off
        # both, so we don't need the heavy real-upload path. #89 changed
        # the helper to read mime/size off the serializer (which captures
        # them from the in-flight UploadedFile during validate()) instead
        # of off the post-save FieldFile, which had no `content_type`
        # attribute and made `mime` permanently None in the audit log.
        from types import SimpleNamespace
        from donations.choices import DonationModality
        from donations.views import _audit_submission_created
        from django.test import RequestFactory

        fake_submission = SimpleNamespace(
            pk="00000000-0000-0000-0000-000000000abc",
            audio_file=None,
            image_file=None,
            character_length=250,
            source_digital_text_id="11111111-1111-1111-1111-111111111111",
            _meta=None,
        )
        # Stub serializer in the shape the view-layer code now passes -
        # validate() stashes `_audit_mime` + `_audit_size_bytes` from the
        # in-flight UploadedFile.
        fake_serializer = SimpleNamespace(
            _audit_mime="image/png",
            _audit_size_bytes=1234,
        )
        request = RequestFactory().post("/submissions/handwritten/")

        _audit_submission_created(
            request=request,
            submission=fake_submission,
            modality=DonationModality.HANDWRITTEN,
            serializer=fake_serializer,
        )

        actions = list(
            AuditEvent.objects.order_by("created_at").values_list(
                "action", flat=True
            )
        )
        self.assertIn("donation.uploaded", actions)
        self.assertIn("donation.created", actions)

        uploaded = AuditEvent.objects.get(action="donation.uploaded")
        self.assertEqual(uploaded.metadata["modality"], str(DonationModality.HANDWRITTEN))
        self.assertEqual(uploaded.metadata["size_bytes"], 1234)
        # #89 regression: mime used to be None here; now flows through.
        self.assertEqual(uploaded.metadata["mime"], "image/png")
        self.assertEqual(uploaded.metadata["character_length"], 250)

    def test_handwritten_submission_audit_falls_back_when_serializer_absent(
        self,
    ):
        """Legacy callers that don't pass `serializer=` shouldn't crash -
        mime stays None (the historical broken-but-tolerated value), size
        falls back to the FieldFile.size read."""
        from types import SimpleNamespace
        from donations.choices import DonationModality
        from donations.views import _audit_submission_created
        from django.test import RequestFactory

        fake_file = SimpleNamespace(size=2048)
        fake_submission = SimpleNamespace(
            pk="00000000-0000-0000-0000-000000000bcd",
            audio_file=None,
            image_file=fake_file,
            character_length=42,
            source_digital_text_id=None,
            _meta=None,
        )
        request = RequestFactory().post("/submissions/handwritten/")
        _audit_submission_created(
            request=request,
            submission=fake_submission,
            modality=DonationModality.HANDWRITTEN,
        )
        uploaded = AuditEvent.objects.get(action="donation.uploaded")
        self.assertEqual(uploaded.metadata["size_bytes"], 2048)
        self.assertIsNone(uploaded.metadata["mime"])


class OCRAuditTests(TestCase):
    """`ocr.*` events from the Celery task."""

    def test_ocr_completed_event_shape(self):
        # We log `ocr.completed` directly to validate the row shape; the
        # full Celery integration path is exercised by the OCR-pipeline
        # tests separately.
        import audit
        from donations.choices import OCRSubmissionStatus
        from donations.models import OCRSubmission

        owner = User.objects.create_user(
            email="charlie@example.com", username="charlie", password="x"
        )
        submission = OCRSubmission.objects.create(
            owner=owner,
            status=OCRSubmissionStatus.COMPLETED,
            page_count=12,
        )
        audit.log(
            "ocr.completed",
            actor=submission.owner,
            target=submission,
            metadata={
                "submission_id": str(submission.id),
                "page_count": submission.page_count,
                "language": "mkd",
                "celery_task_id": "task-abc",
            },
        )

        event = AuditEvent.objects.get(action="ocr.completed")
        self.assertEqual(event.category, "ocr")
        self.assertEqual(event.actor, owner)
        self.assertEqual(event.target_type, "donations.ocrsubmission")
        self.assertEqual(event.metadata["page_count"], 12)
        self.assertEqual(event.metadata["language"], "mkd")


class DjangoAdminReviewAuditTests(TestCase):
    """#87 - admin bulk actions + save_model on Handwritten/Audio/OCR
    submissions must emit the same audit events the DRF admin API does,
    so the dashboard's "recent audit feed" and post-incident "who
    approved this?" searches see the most common review surface (Django
    admin UI), not just the rarely-used API path.
    """

    def _admin_request(self, user):
        from django.contrib.messages.storage.fallback import FallbackStorage
        from django.test import RequestFactory
        request = RequestFactory().post("/admin/")
        request.user = user
        # Admin actions call `self.message_user(...)` which needs a
        # message storage; absent middleware in unit tests we install
        # FallbackStorage directly. CookieStorage is the production
        # default but it needs a session, which we'd have to fake too.
        request.session = {}
        request._messages = FallbackStorage(request)
        return request

    def test_approve_submissions_emits_status_changed(self):
        from donations.admin import (
            HandwrittenSubmissionAdmin,
            AudioSubmissionAdmin,
        )
        from donations.choices import (
            DonationModality,
            SubmissionStatus,
        )
        from donations.models import (
            AudioSubmission,
            HandwrittenSubmission,
        )
        from django.contrib.admin.sites import site

        staff = User.objects.create_user(
            email="reviewer@example.com",
            username="reviewer",
            password="x",
            is_staff=True,
        )
        request = self._admin_request(staff)

        h = HandwrittenSubmission.objects.create(
            digital_text="x", status=SubmissionStatus.PENDING
        )
        admin = HandwrittenSubmissionAdmin(HandwrittenSubmission, site)
        admin.approve_submissions(
            request, HandwrittenSubmission.objects.filter(pk=h.pk)
        )
        event = AuditEvent.objects.get(action="donation.status_changed")
        self.assertEqual(event.metadata["from"], SubmissionStatus.PENDING)
        self.assertEqual(event.metadata["to"], SubmissionStatus.ACCEPTED)
        self.assertEqual(event.metadata["modality"], str(DonationModality.HANDWRITTEN))
        self.assertEqual(event.metadata["via"], "django_admin")

        a = AudioSubmission.objects.create(
            digital_text="y", status=SubmissionStatus.PENDING
        )
        admin_a = AudioSubmissionAdmin(AudioSubmission, site)
        admin_a.reject_submissions(
            request, AudioSubmission.objects.filter(pk=a.pk)
        )
        audio_event = AuditEvent.objects.filter(
            action="donation.status_changed",
            target_id=str(a.pk),
        ).get()
        self.assertEqual(audio_event.metadata["from"], SubmissionStatus.PENDING)
        self.assertEqual(audio_event.metadata["to"], SubmissionStatus.REJECTED)
        self.assertEqual(audio_event.metadata["modality"], str(DonationModality.AUDIO))

    def test_approve_emits_nothing_when_status_unchanged(self):
        from donations.admin import HandwrittenSubmissionAdmin
        from donations.choices import SubmissionStatus
        from donations.models import HandwrittenSubmission
        from django.contrib.admin.sites import site

        staff = User.objects.create_user(
            email="reviewer2@example.com",
            username="reviewer2",
            password="x",
            is_staff=True,
        )
        request = self._admin_request(staff)
        h = HandwrittenSubmission.objects.create(
            digital_text="x", status=SubmissionStatus.ACCEPTED
        )
        admin = HandwrittenSubmissionAdmin(HandwrittenSubmission, site)
        # The queryset .exclude(status=ACCEPTED) in approve_submissions
        # short-circuits the loop, so no event is emitted.
        admin.approve_submissions(
            request, HandwrittenSubmission.objects.filter(pk=h.pk)
        )
        self.assertFalse(
            AuditEvent.objects.filter(action="donation.status_changed").exists()
        )

    def test_ocr_cancel_processing_emits_ocr_cancelled(self):
        from donations.admin import OCRSubmissionAdmin
        from donations.choices import OCRSubmissionStatus
        from donations.models import OCRSubmission
        from django.contrib.admin.sites import site

        staff = User.objects.create_user(
            email="reviewer3@example.com",
            username="reviewer3",
            password="x",
            is_staff=True,
        )
        request = self._admin_request(staff)
        sub = OCRSubmission.objects.create(
            status=OCRSubmissionStatus.PROCESSING,
            celery_task_id="task-xyz",
        )
        admin = OCRSubmissionAdmin(OCRSubmission, site)
        admin.cancel_processing(
            request, OCRSubmission.objects.filter(pk=sub.pk)
        )
        sub.refresh_from_db()
        self.assertEqual(sub.status, OCRSubmissionStatus.CANCELLED)
        event = AuditEvent.objects.get(action="ocr.cancelled")
        self.assertEqual(event.metadata["submission_id"], str(sub.id))
        self.assertEqual(event.metadata["celery_task_id"], "task-xyz")
        self.assertEqual(event.metadata["via"], "django_admin")

    def test_ocr_mark_as_failed_emits_ocr_failed(self):
        from donations.admin import OCRSubmissionAdmin
        from donations.choices import OCRSubmissionStatus
        from donations.models import OCRSubmission
        from django.contrib.admin.sites import site

        staff = User.objects.create_user(
            email="reviewer4@example.com",
            username="reviewer4",
            password="x",
            is_staff=True,
        )
        request = self._admin_request(staff)
        a = OCRSubmission.objects.create(status=OCRSubmissionStatus.PROCESSING)
        b = OCRSubmission.objects.create(status=OCRSubmissionStatus.FAILED)
        admin = OCRSubmissionAdmin(OCRSubmission, site)
        admin.mark_as_failed(
            request, OCRSubmission.objects.filter(pk__in=[a.pk, b.pk])
        )
        # `b` was already FAILED → no event. `a` flips → one event.
        events = AuditEvent.objects.filter(action="ocr.failed")
        self.assertEqual(events.count(), 1)
        self.assertEqual(events.first().metadata["submission_id"], str(a.id))


class AdminLogEntrySignalTests(TestCase):
    """`admin.*` events from the LogEntry post_save signal."""

    def test_logentry_creation_emits_admin_event(self):
        admin_user = User.objects.create_superuser(
            email="root@example.com", username="root", password="x"
        )
        target_user = User.objects.create_user(
            email="dan@example.com", username="dan", password="x"
        )
        ct = ContentType.objects.get_for_model(target_user.__class__)

        LogEntry.objects.create(
            user=admin_user,
            content_type=ct,
            object_id=str(target_user.pk),
            object_repr=str(target_user),
            action_flag=ADDITION,
            change_message="created via admin",
        )

        event = AuditEvent.objects.filter(category="admin").first()
        self.assertIsNotNone(event)
        self.assertTrue(event.action.startswith("admin."))
        self.assertTrue(event.action.endswith(".created"))
        self.assertEqual(event.actor, admin_user)
        self.assertEqual(event.target_id, str(target_user.pk))
        self.assertEqual(event.metadata["action_flag"], ADDITION)


class AuditShowCommandTests(TestCase):
    """Smoke tests for `python manage.py audit_show`."""

    def _seed(self):
        import audit
        audit.log("auth.user.login.failed", success=False, error="bad creds")
        audit.log("ocr.started", metadata={"page_count": 3})
        audit.log("donation.uploaded", metadata={"size_bytes": 1024})

    def test_show_with_no_filters_prints_full_rows(self):
        from io import StringIO
        from django.core.management import call_command

        self._seed()
        out = StringIO()
        call_command("audit_show", stdout=out)
        output = out.getvalue()
        # Heading separator + at least one event field appears per row.
        self.assertIn("event:", output)
        self.assertIn("metadata:", output)
        # All three seeded actions show up.
        self.assertIn("auth.user.login.failed", output)
        self.assertIn("ocr.started", output)
        self.assertIn("donation.uploaded", output)

    def test_show_filters_by_action(self):
        from io import StringIO
        from django.core.management import call_command

        self._seed()
        out = StringIO()
        call_command("audit_show", "--action", "ocr.started", stdout=out)
        output = out.getvalue()
        self.assertIn("ocr.started", output)
        self.assertNotIn("auth.user.login.failed", output)
        self.assertNotIn("donation.uploaded", output)

    def test_show_failures_only(self):
        from io import StringIO
        from django.core.management import call_command

        self._seed()
        out = StringIO()
        call_command("audit_show", "--failures-only", stdout=out)
        output = out.getvalue()
        self.assertIn("auth.user.login.failed", output)
        self.assertNotIn("ocr.started", output)


class ThrottleBlockedTests(TestCase):
    """`throttle.blocked` event via the custom exception handler."""

    def test_throttled_exception_emits_audit_event(self):
        from rest_framework.exceptions import Throttled
        from audit.exception_handler import audit_exception_handler

        class _FakeView:
            pass

        context = {"request": None, "view": _FakeView()}
        exc = Throttled(wait=42, detail="Request was throttled.")
        # Run the handler; we don't care about its response value here.
        audit_exception_handler(exc, context)

        event = AuditEvent.objects.get(action="throttle.blocked")
        self.assertFalse(event.success)
        self.assertEqual(event.metadata["view"], "_FakeView")
        self.assertEqual(event.metadata["wait_seconds"], 42)
