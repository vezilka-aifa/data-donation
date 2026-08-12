import unittest

from django.core.exceptions import ImproperlyConfigured

from tests.test_settings_config import load_settings_with_env


_ENGINE_ENV = [
    "OCR_RECOGNITION_BACKEND",
    "OCR_ENGINE_URL",
    "OCR_ENGINE_INTERNAL_KEY",
    "OCR_SERVICE_SHARED_KEYS",
]


class OcrSettingsConfigTests(unittest.TestCase):
    def test_default_keeps_local_recognition_without_engine_credentials(self):
        settings = load_settings_with_env(
            env_updates={"SECRET_KEY": "dev-only-ocr-settings-test"},
            env_unset=_ENGINE_ENV,
        )

        self.assertEqual(settings.OCR_RECOGNITION_BACKEND, "tesseract")
        self.assertEqual(settings.OCR_ENGINE_URL, "")
        self.assertEqual(settings.OCR_SERVICE_SHARED_KEYS, [])

    def test_rejects_unknown_recognition_backend(self):
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    "SECRET_KEY": "dev-only-ocr-settings-test",
                    "OCR_RECOGNITION_BACKEND": "unknown",
                },
                env_unset=[
                    "OCR_ENGINE_URL",
                    "OCR_ENGINE_INTERNAL_KEY",
                    "OCR_SERVICE_SHARED_KEYS",
                ],
            )

    def test_remote_recognition_requires_engine_url_and_key(self):
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    "SECRET_KEY": "dev-only-ocr-settings-test",
                    "OCR_RECOGNITION_BACKEND": "remote",
                },
                env_unset=[
                    "OCR_ENGINE_URL",
                    "OCR_ENGINE_INTERNAL_KEY",
                    "OCR_SERVICE_SHARED_KEYS",
                ],
            )

    def test_shared_service_keys_require_private_engine_credentials(self):
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    "SECRET_KEY": "dev-only-ocr-settings-test",
                    "OCR_RECOGNITION_BACKEND": "tesseract",
                    "OCR_SERVICE_SHARED_KEYS": "professor-key",
                },
                env_unset=["OCR_ENGINE_URL", "OCR_ENGINE_INTERNAL_KEY"],
            )

    def test_remote_recognition_loads_when_fully_configured(self):
        settings = load_settings_with_env(
            env_updates={
                "SECRET_KEY": "dev-only-ocr-settings-test",
                "OCR_RECOGNITION_BACKEND": "remote",
                "OCR_ENGINE_URL": "http://100.64.0.10:8080",
                "OCR_ENGINE_INTERNAL_KEY": "internal-key",
            },
            env_unset=["OCR_SERVICE_SHARED_KEYS"],
        )

        self.assertEqual(settings.OCR_RECOGNITION_BACKEND, "remote")
        self.assertEqual(settings.OCR_ENGINE_URL, "http://100.64.0.10:8080")
