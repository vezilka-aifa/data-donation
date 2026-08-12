import hashlib
import io
from unittest.mock import Mock, patch

import requests
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from donations.choices import OcrServiceJobStatus
from donations.models import OcrServiceJob


CREATE_URL = "/api/ocr-service/jobs/"


def _image_upload(name="page.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (20, 20), "white").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def _response(status_code, payload):
    response = Mock()
    response.status_code = status_code
    response.json.return_value = payload
    return response


@override_settings(
    OCR_SERVICE_SHARED_KEYS=["key-a", "key-b"],
    OCR_ENGINE_URL="http://ocr-engine:8080",
    OCR_ENGINE_INTERNAL_KEY="internal-secret",
    OCR_ENGINE_CONNECT_TIMEOUT_SECONDS=2,
    OCR_ENGINE_READ_TIMEOUT_SECONDS=4,
    OCR_SERVICE_UPLOAD_THROTTLE_RATE="1000/minute",
    OCR_SERVICE_STATUS_THROTTLE_RATE="1000/minute",
    OCR_SERVICE_MAX_UPLOAD_SIZE_BYTES=1024 * 1024,
)
class OcrServiceApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _post(self, *, key="key-a"):
        return self.client.post(
            CREATE_URL,
            {"file": _image_upload()},
            format="multipart",
            HTTP_X_OCR_SERVICE_KEY=key,
        )

    @patch("donations.views_ocr_service.audit.log")
    @patch("donations.views_ocr_service.requests.post")
    def test_submit_tracks_hashed_requester_and_private_engine_job(
        self,
        engine_post,
        audit_log,
    ):
        engine_post.return_value = _response(
            201,
            {"jobId": "engine-job-1", "status": "queued"},
        )

        response = self._post()

        self.assertEqual(response.status_code, 201)
        job = OcrServiceJob.objects.get(id=response.data["jobId"])
        self.assertEqual(job.engine_job_id, "engine-job-1")
        self.assertEqual(job.status, OcrServiceJobStatus.PROCESSING)
        self.assertEqual(
            job.requester_label,
            hashlib.sha256(b"key-a").hexdigest(),
        )
        self.assertEqual(
            engine_post.call_args.kwargs["headers"],
            {"X-API-Key": "internal-secret"},
        )
        self.assertEqual(engine_post.call_args.kwargs["timeout"], (2, 4))
        audit_log.assert_called_once()

    @patch("donations.views_ocr_service.audit.log")
    @patch("donations.views_ocr_service.requests.post")
    def test_submit_file_can_be_encoded_as_multipart(
        self,
        engine_post,
        _audit_log,
    ):
        def prepare_multipart(url, **kwargs):
            prepared = requests.Request(
                "POST",
                url,
                files=kwargs["files"],
                headers=kwargs["headers"],
            ).prepare()
            self.assertIsInstance(prepared.body, bytes)
            return _response(201, {"jobId": "engine-job-1", "status": "queued"})

        engine_post.side_effect = prepare_multipart

        response = self._post()

        self.assertEqual(response.status_code, 201)

    def test_missing_or_invalid_key_is_forbidden(self):
        missing = self.client.post(
            CREATE_URL,
            {"file": _image_upload()},
            format="multipart",
        )
        invalid = self._post(key="not-a-key")

        self.assertEqual(missing.status_code, 403)
        self.assertEqual(invalid.status_code, 403)
        self.assertEqual(OcrServiceJob.objects.count(), 0)

    def test_jobs_are_scoped_to_the_key_that_created_them(self):
        job = OcrServiceJob.objects.create(
            engine_job_id="engine-job-1",
            status=OcrServiceJobStatus.READY,
            requester_label=hashlib.sha256(b"key-a").hexdigest(),
            document_name="page.png",
        )
        url = f"{CREATE_URL}{job.id}/"

        own = self.client.get(url, HTTP_X_OCR_SERVICE_KEY="key-a")
        other = self.client.get(url, HTTP_X_OCR_SERVICE_KEY="key-b")

        self.assertEqual(own.status_code, 200)
        self.assertEqual(other.status_code, 404)

    @patch(
        "donations.views_ocr_service.requests.post",
        side_effect=requests.ConnectionError("offline"),
    )
    def test_engine_unreachable_is_recorded_and_returns_bad_gateway(self, _post):
        response = self._post()

        self.assertEqual(response.status_code, 502)
        job = OcrServiceJob.objects.get()
        self.assertEqual(job.status, OcrServiceJobStatus.FAILED)
        self.assertIn("unreachable", job.error_message)

    @patch("donations.views_ocr_service.requests.post")
    def test_invalid_engine_submission_response_is_recorded(self, engine_post):
        engine_post.return_value = _response(201, {"status": "queued"})

        response = self._post()

        self.assertEqual(response.status_code, 502)
        job = OcrServiceJob.objects.get()
        self.assertEqual(job.status, OcrServiceJobStatus.FAILED)
        self.assertIn("no job id", job.error_message)

    @override_settings(OCR_SERVICE_MAX_UPLOAD_SIZE_BYTES=1)
    @patch("donations.views_ocr_service.requests.post")
    def test_upload_size_is_checked_before_engine_submission(self, engine_post):
        response = self._post()

        self.assertEqual(response.status_code, 400)
        engine_post.assert_not_called()
        self.assertEqual(OcrServiceJob.objects.count(), 0)

    @patch("donations.views_ocr_service.requests.get")
    def test_status_syncs_progress_from_engine(self, engine_get):
        job = OcrServiceJob.objects.create(
            engine_job_id="engine-job-1",
            status=OcrServiceJobStatus.PROCESSING,
            requester_label=hashlib.sha256(b"key-a").hexdigest(),
            document_name="page.png",
        )
        engine_get.return_value = _response(
            200,
            {
                "status": "ready",
                "pageCount": 3,
                "processedPages": 3,
                "error": None,
            },
        )

        response = self.client.get(
            f"{CREATE_URL}{job.id}/",
            HTTP_X_OCR_SERVICE_KEY="key-a",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "ready")
        self.assertEqual(response.data["pageCount"], 3)
        self.assertEqual(response.data["processedPages"], 3)
