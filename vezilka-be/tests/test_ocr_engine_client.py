import json
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from donations.ocr_engine_client import RemoteOCRError, recognize_page


def _response(status_code, payload):
    response = Mock()
    response.status_code = status_code
    response.json.return_value = payload
    return response


def _result_payload(*, width=2480, confidence=91):
    return {
        "pageCount": 1,
        "pages": [
            {
                "page": 1,
                "imageWidth": width,
                "imageHeight": 3508,
                "words": [
                    {
                        "id": "word_1",
                        "text": "тест",
                        "bbox": {"x": 10, "y": 20, "w": 80, "h": 30},
                        "confidence": confidence,
                    }
                ],
            }
        ],
    }


@override_settings(
    OCR_ENGINE_URL="http://ocr-engine:8080",
    OCR_ENGINE_INTERNAL_KEY="internal-secret",
    OCR_ENGINE_CONNECT_TIMEOUT_SECONDS=2,
    OCR_ENGINE_READ_TIMEOUT_SECONDS=4,
    OCR_ENGINE_POLL_INTERVAL_SECONDS=1,
    OCR_ENGINE_JOB_TIMEOUT_SECONDS=10,
)
class RemoteOcrEngineClientTests(SimpleTestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.image_path = Path(self.tempdir.name) / "page_1_standard.png"
        self.image_path.write_bytes(b"png")
        self.sidecar = self.image_path.with_suffix(".remote_job.json")

    @patch("donations.ocr_engine_client.requests.get")
    @patch("donations.ocr_engine_client.requests.post")
    def test_submits_polls_and_validates_page_json(self, post, get):
        post.return_value = _response(201, {"jobId": "engine-job-1"})
        get.side_effect = [
            _response(200, {"status": "ready"}),
            _response(200, _result_payload()),
        ]

        result = recognize_page(self.image_path, page_number=7)

        self.assertEqual(result["page"], 7)
        self.assertEqual(result["words"][0]["text"], "тест")
        self.assertEqual(
            json.loads(self.sidecar.read_text(encoding="utf-8")),
            {"jobId": "engine-job-1"},
        )
        self.assertEqual(
            post.call_args.kwargs["headers"],
            {"X-API-Key": "internal-secret"},
        )
        self.assertEqual(post.call_args.kwargs["timeout"], (2, 4))
        self.assertEqual(
            get.call_args_list[-1].args[0],
            "http://ocr-engine:8080/v1/jobs/engine-job-1/json",
        )

    @patch("donations.ocr_engine_client.requests.get")
    @patch("donations.ocr_engine_client.requests.post")
    def test_reuses_persisted_job_on_celery_redelivery(self, post, get):
        self.sidecar.write_text(
            json.dumps({"jobId": "existing-engine-job"}),
            encoding="utf-8",
        )
        get.side_effect = [
            _response(200, {"status": "ready"}),
            _response(200, _result_payload()),
        ]

        recognize_page(self.image_path, page_number=1)

        post.assert_not_called()
        self.assertIn("existing-engine-job", get.call_args_list[0].args[0])

    @patch("donations.ocr_engine_client.requests.get")
    @patch("donations.ocr_engine_client.requests.post")
    def test_rejects_incompatible_coordinate_space(self, post, get):
        post.return_value = _response(201, {"jobId": "engine-job-1"})
        get.side_effect = [
            _response(200, {"status": "ready"}),
            _response(200, _result_payload(width=1200)),
        ]

        with self.assertRaisesRegex(RemoteOCRError, "coordinate space"):
            recognize_page(self.image_path, page_number=1)

    @patch("donations.ocr_engine_client.requests.get")
    @patch("donations.ocr_engine_client.requests.post")
    def test_rejects_non_finite_geometry(self, post, get):
        post.return_value = _response(201, {"jobId": "engine-job-1"})
        get.side_effect = [
            _response(200, {"status": "ready"}),
            _response(200, _result_payload(confidence=float("nan"))),
        ]

        with self.assertRaisesRegex(RemoteOCRError, "geometry"):
            recognize_page(self.image_path, page_number=1)

    @patch("donations.ocr_engine_client.requests.get")
    @patch("donations.ocr_engine_client.requests.post")
    def test_lost_engine_job_removes_sidecar_for_retry(self, post, get):
        self.sidecar.write_text(
            json.dumps({"jobId": "lost-engine-job"}),
            encoding="utf-8",
        )
        get.return_value = _response(404, {"detail": "not found"})

        with self.assertRaisesRegex(RemoteOCRError, "lost"):
            recognize_page(self.image_path, page_number=1)

        post.assert_not_called()
        self.assertFalse(self.sidecar.exists())

    @patch("donations.ocr_engine_client.requests.post")
    def test_checks_local_cancellation_before_submitting(self, post):
        def cancel():
            raise RuntimeError("cancelled")

        with self.assertRaisesRegex(RuntimeError, "cancelled"):
            recognize_page(
                self.image_path,
                page_number=1,
                check_cancelled=cancel,
            )

        post.assert_not_called()
