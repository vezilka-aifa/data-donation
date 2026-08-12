"""The public-donation admin screens actually render.

A broken `@display` method or a bad `list_filter` field does not fail any check or
import - it raises only when someone opens the page. These render the changelists the
sidebar links to, with a row of each shape, so that failure surfaces in CI instead of
in front of whoever went looking for what the API ingested.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from donations.choices import PublicContentType, PublicDonationStatus
from donations.models import PublicApiKey, PublicDonation

User = get_user_model()


@override_settings(SECURE_SSL_REDIRECT=False)
class PublicDonationAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_superuser(
            email="admin@example.com",
            password="x",
            username="admin_user",
            first_name="Ad",
            last_name="Min",
        )
        cls.key_row, _ = PublicApiKey.issue(label="lab agents")

        # A text row attributed to a signed-in donor, as the extension produces.
        cls.text_donation = PublicDonation.objects.create(
            content_type=PublicContentType.TEXT,
            status=PublicDonationStatus.ACCEPTED,
            content_hash="a" * 64,
            source_url="https://example.mk/vest",
            source_domain="example.mk",
            text_content="Владата ја усвои новата стратегија за дигитализација.",
            character_length=52,
            word_count=7,
            detected_language="mk",
            language_confidence=0.97,
            owner=cls.staff,
            awarded_points=20,
        )
        # A media row attributed to an agent key: no text, no language, no points.
        cls.media_donation = PublicDonation.objects.create(
            content_type=PublicContentType.IMAGE,
            status=PublicDonationStatus.ACCEPTED,
            content_hash="b" * 64,
            source_url="https://example.mk/galerija",
            source_domain="example.mk",
            media_url="https://example.mk/slika.jpg",
            api_key=cls.key_row,
            requester_label="lab agents",
        )

    def setUp(self):
        self.client.force_login(self.staff)

    def test_donation_changelist_renders_both_row_shapes(self):
        response = self.client.get(reverse("admin:donations_publicdonation_changelist"))
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        # The preview column falls back to the asset name when there is no text.
        self.assertIn("Владата ја усвои", body)
        self.assertIn("slika.jpg", body)
        # Attribution distinguishes an account from an agent key.
        self.assertIn("key:lab agents", body)
        # Language shows the confidence the gate decided on.
        self.assertIn("mk 0.97", body)

    def test_donation_detail_renders(self):
        response = self.client.get(
            reverse("admin:donations_publicdonation_change", args=[self.text_donation.id])
        )
        self.assertEqual(response.status_code, 200)

    def test_donations_cannot_be_added_by_hand(self):
        """Rows carry a content hash, a language verdict and attribution computed at
        ingest; a hand-made one would have none of it."""
        response = self.client.get(reverse("admin:donations_publicdonation_add"))
        self.assertEqual(response.status_code, 403)

    def test_api_key_changelist_renders(self):
        response = self.client.get(reverse("admin:donations_publicapikey_changelist"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("lab agents", response.content.decode())

    def test_sidebar_links_to_both_screens(self):
        """The Unfold sidebar is an explicitly enumerated list, so registering a model
        in admin.py is not enough to make it reachable - it also needs an entry here."""
        from django.conf import settings

        links = {
            item["link"]
            for section in settings.UNFOLD["SIDEBAR"]["navigation"]
            for item in section["items"]
        }
        self.assertIn("/admin/donations/publicdonation/", links)
        self.assertIn("/admin/donations/publicapikey/", links)
