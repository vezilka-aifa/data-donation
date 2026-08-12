"""Coverage for the partner-support contact variant: the new source is
accepted + persisted, the honeypot still drops bots, and the notification
email renders a DIFFERENT format than the regular contact form (same
mailbox, different template).
"""

from unittest.mock import MagicMock, patch

from django.test import TestCase

from contact.choices import ContactSource
from contact.emails import send_contact_notification_email
from contact.models import ContactMessage

ENDPOINT = "/api/contact/messages/"


def _ctx(source):
    return {
        "name": "Марко",
        "email": "marko@example.com",
        "message": "Сакаме да помогнеме со ресурси.",
        "source": source,
        "source_label": ContactSource(source).label,
        "page_url": None,
        "created_at": "2026-06-19T10:00:00",
        "actor_email": None,
    }


class PartnerSupportApiTests(TestCase):
    @patch("contact.views.send_contact_notification_email_task.delay")
    def test_partner_support_source_accepted_and_persisted(self, _delay):
        res = self.client.post(
            ENDPOINT,
            data={
                "name": "Партнер",
                "email": "partner@example.com",
                "message": "Како можеме да ве поддржиме?",
                "source": "partner_support",
            },
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        msg = ContactMessage.objects.get()
        self.assertEqual(msg.source, ContactSource.PARTNER_SUPPORT)
        _delay.assert_called_once_with(str(msg.id))

    @patch("contact.views.send_contact_notification_email_task.delay")
    def test_honeypot_still_drops(self, _delay):
        res = self.client.post(
            ENDPOINT,
            data={
                "name": "Bot",
                "email": "bot@example.com",
                "message": "spam spam spam",
                "source": "partner_support",
                "website": "http://spam.example",
            },
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(ContactMessage.objects.count(), 0)
        _delay.assert_not_called()


class PartnerSupportEmailFormatTests(TestCase):
    def _send_and_capture(self, source):
        with patch(
            "vezilka_data_donations.emailing.send_email", return_value="msg-id"
        ) as mock_send:
            send_contact_notification_email(
                to_email="doniraj@vezilka.ai",
                context=_ctx(source),
                reply_to="marko@example.com",
                idempotency_key=f"contact:{source}",
            )
        return mock_send.call_args.kwargs

    def test_partner_email_format_differs_from_contact(self):
        contact_kwargs = self._send_and_capture(ContactSource.CONTACT_FORM)
        partner_kwargs = self._send_and_capture(ContactSource.PARTNER_SUPPORT)

        # Different subject line per source.
        self.assertNotEqual(contact_kwargs["subject"], partner_kwargs["subject"])
        self.assertIn("Партнерска поддршка", partner_kwargs["subject"])
        # Partner body uses its own framing, not the generic contact-form one.
        self.assertIn("партнерство", partner_kwargs["text"].lower())
        self.assertNotIn("формата за контакт", partner_kwargs["text"])
        # Same mailbox for both.
        self.assertEqual(contact_kwargs["to"], partner_kwargs["to"])
        self.assertEqual(partner_kwargs["to"], "doniraj@vezilka.ai")
