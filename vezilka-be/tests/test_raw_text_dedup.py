"""Raw-text donation 1:1 duplicate detection (SHA-256 content hash).

Rejects byte-for-byte replica uploads with „Овој документ веќе е дониран.",
while still allowing re-donation of a file whose only prior donation was
rejected. Runs against a throwaway MEDIA_ROOT.
"""

import hashlib
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from donations.choices import SubmissionStatus
from donations.models import RawTextDonation, RawTextDonationFile
from donations.views_raw_text import RAW_TEXT_DUPLICATE_ERROR

User = get_user_model()
URL = "/api/donations/raw-text/"
_MEDIA_TMP = tempfile.mkdtemp(prefix="vezilka-rtd-test-")


def png(name, data):
    return SimpleUploadedFile(name, data, content_type="image/png")


@override_settings(MEDIA_ROOT=_MEDIA_TMP)
class RawTextDedupTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(_MEDIA_TMP, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        cache.clear()  # reset throttle counters between tests
        self.user = User.objects.create_user(
            email="rtd@example.com",
            password="x",
            username="rtd_user",
            first_name="Raw",
            last_name="Text",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def _post(self, *files):
        return self.client.post(URL, {"files": list(files)}, format="multipart")

    def test_first_upload_ok_and_hash_persisted(self):
        res = self._post(png("a.png", b"hello-doc-1"))
        self.assertEqual(res.status_code, 201, res.content)
        f = RawTextDonationFile.objects.get()
        self.assertEqual(f.content_hash, hashlib.sha256(b"hello-doc-1").hexdigest())
        self.assertEqual(len(f.content_hash), 64)

    def test_exact_duplicate_rejected(self):
        self.assertEqual(self._post(png("a.png", b"dup-bytes")).status_code, 201)
        res = self._post(png("b.png", b"dup-bytes"))  # same bytes, different name
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["files"][0], RAW_TEXT_DUPLICATE_ERROR)
        self.assertEqual(RawTextDonationFile.objects.count(), 1)

    def test_intra_batch_duplicate_rejected(self):
        res = self._post(png("a.png", b"same"), png("b.png", b"same"))
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["files"][0], RAW_TEXT_DUPLICATE_ERROR)
        self.assertEqual(RawTextDonation.objects.count(), 0)  # nothing written

    def test_different_file_ok(self):
        self.assertEqual(self._post(png("a.png", b"one")).status_code, 201)
        self.assertEqual(self._post(png("b.png", b"two")).status_code, 201)
        self.assertEqual(RawTextDonationFile.objects.count(), 2)

    def test_rejected_donation_does_not_block(self):
        data = b"rejected-doc"
        rejected = RawTextDonation.objects.create(
            owner=self.user, status=SubmissionStatus.REJECTED
        )
        RawTextDonationFile.objects.create(
            donation=rejected,
            file=png("r.png", data),
            original_filename="r.png",
            mime_type="image/png",
            size_bytes=len(data),
            content_hash=hashlib.sha256(data).hexdigest(),
            position=0,
        )
        res = self._post(png("r2.png", data))
        self.assertEqual(res.status_code, 201, res.content)
