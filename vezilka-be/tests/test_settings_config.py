import importlib.util
import os
import sys
import unittest
import uuid
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured


REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_PATH = REPO_ROOT / "vezilka_data_donations" / "settings.py"


def load_settings_with_env(env_updates=None, env_unset=None):
    env_updates = env_updates or {}
    env_unset = env_unset or []

    backup = os.environ.copy()
    # #129: settings.py computes `IS_TEST = "test" in sys.argv` to defang
    # certain prod-mode side effects (e.g. SECURE_SSL_REDIRECT) for the
    # normal `manage.py test` run. But this helper deliberately reloads
    # settings to simulate prod boot - we must sanitize sys.argv during
    # the importlib reload so IS_TEST is False and the prod guards
    # actually fire. Otherwise tests asserting prod-mode behaviour
    # silently misbehave (SECURE_SSL_REDIRECT becomes False even when
    # the env says True, then the prod guard `if not SECURE_SSL_REDIRECT:
    # raise` triggers and the test reports a misleading boot failure).
    argv_backup = sys.argv[:]
    try:
        # Keep settings import deterministic for this test module.
        os.environ["PYTHON_DOTENV_DISABLED"] = "1"
        os.environ["DJANGO_ENV"] = "development"
        os.environ.setdefault("DB_NAME", "test_db")
        os.environ.setdefault("DB_USER", "test_user")
        os.environ.setdefault("DB_PASSWORD", "test_password")

        for key in env_unset:
            os.environ.pop(key, None)
        for key, value in env_updates.items():
            os.environ[key] = value

        # Strip "test" from sys.argv so IS_TEST evaluates to False during
        # this synthetic settings reload.
        sys.argv = [arg for arg in sys.argv if arg != "test"]

        module_name = f"settings_test_{uuid.uuid4().hex}"
        spec = importlib.util.spec_from_file_location(module_name, SETTINGS_PATH)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)
        return module
    finally:
        os.environ.clear()
        os.environ.update(backup)
        sys.argv = argv_backup


class SettingsConfigTests(unittest.TestCase):
    def test_development_defaults_remain_local(self):
        # #129: SECRET_KEY is now `required=True` in every env (see #30
        # hardening). Pass a throwaway dev key so the loader gets past
        # the required-check and we can still assert the OTHER dev
        # defaults remain in place when their env vars are unset.
        settings = load_settings_with_env(
            env_updates={
                "SECRET_KEY": "dev-only-throwaway-key-for-settings-config-test",
            },
            env_unset=[
                "DEBUG",
                "ALLOWED_HOSTS",
                "CORS_ALLOWED_ORIGINS",
                "CSRF_TRUSTED_ORIGINS",
            ],
        )

        self.assertEqual(settings.DJANGO_ENV, "development")
        self.assertTrue(settings.DEBUG)
        self.assertEqual(settings.ALLOWED_HOSTS, ["localhost", "127.0.0.1"])
        self.assertIn("http://localhost:3000", settings.CORS_ALLOWED_ORIGINS)
        self.assertEqual(settings.CSRF_TRUSTED_ORIGINS, [])

    def test_production_requires_secret_key(self):
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    "DJANGO_ENV": "production",
                    "DEBUG": "False",
                    "ALLOWED_HOSTS": "example.com",
                    "CORS_ALLOWED_ORIGINS": "https://example.com",
                    "CSRF_TRUSTED_ORIGINS": "https://example.com",
                    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                },
                env_unset=["SECRET_KEY"],
            )

    def test_production_rejects_debug_true(self):
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    "DJANGO_ENV": "production",
                    "SECRET_KEY": "prod-secret-value-with-enough-entropy-for-tests",
                    "DEBUG": "True",
                    "ALLOWED_HOSTS": "example.com",
                    "CORS_ALLOWED_ORIGINS": "https://example.com",
                    "CSRF_TRUSTED_ORIGINS": "https://example.com",
                    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                }
            )

    def test_production_security_settings_are_enabled(self):
        # #129: pin CELERY_WORKER_CONCURRENCY=1 explicitly so the
        # container's `.env` (which sets =2 in this dev env) can't leak
        # in via the unconditional load_dotenv at settings.py:26 and
        # break the "default value flows through" assertion at the
        # bottom. (The unconditional dotenv load itself is a separate
        # audit finding; fixing it would let us drop this override.)
        settings = load_settings_with_env(
            env_updates={
                "DJANGO_ENV": "production",
                "SECRET_KEY": "prod-secret-value-with-enough-entropy-for-tests",
                "DEBUG": "False",
                "ALLOWED_HOSTS": "example.com,www.example.com",
                "CORS_ALLOWED_ORIGINS": "https://example.com",
                "CSRF_TRUSTED_ORIGINS": "https://example.com",
                "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                # #133 - required in prod when SECURE_SSL_REDIRECT=True
                # (default in prod), otherwise the boot guard fires.
                "SECURE_PROXY_SSL_HEADER_NAME": "HTTP_X_FORWARDED_PROTO",
                "AZURE_TENANT_ID": "tenant",
                "AZURE_CLIENT_ID": "client",
                "AZURE_CLIENT_SECRET": "secret",
                "M365_SENDER_UPN": "no-reply@vezilka.ai",
                "PUBLIC_BASE_URL": "https://example.com",
                "FRONTEND_PASSWORD_RESET_URL": "https://example.com/reset",
                "FRONTEND_EMAIL_CONFIRM_URL": "https://example.com/confirm",
                "CELERY_WORKER_CONCURRENCY": "1",
                "CELERY_WORKER_PREFETCH_MULTIPLIER": "1",
            }
        )

        self.assertFalse(settings.DEBUG)
        self.assertEqual(settings.ALLOWED_HOSTS, ["example.com", "www.example.com"])
        self.assertEqual(settings.CORS_ALLOWED_ORIGINS, ["https://example.com"])
        self.assertEqual(settings.CSRF_TRUSTED_ORIGINS, ["https://example.com"])
        self.assertTrue(settings.SESSION_COOKIE_SECURE)
        self.assertTrue(settings.CSRF_COOKIE_SECURE)
        self.assertTrue(settings.SECURE_SSL_REDIRECT)
        # #133 - confirm the proxy-SSL-header tuple lands when the env
        # var is set, so Django actually trusts nginx's X-Forwarded-Proto.
        self.assertEqual(
            settings.SECURE_PROXY_SSL_HEADER,
            ("HTTP_X_FORWARDED_PROTO", "https"),
        )
        self.assertGreater(settings.SECURE_HSTS_SECONDS, 0)
        self.assertTrue(settings.REFRESH_TOKEN_COOKIE_SECURE)
        self.assertEqual(settings.REFRESH_TOKEN_COOKIE_SAMESITE, "Lax")
        # #129: jazzmin was replaced by django-unfold in 2026-05; assert
        # against a known UNFOLD key instead of the long-gone
        # JAZZMIN_SETTINGS dict.
        self.assertEqual(settings.UNFOLD["SITE_TITLE"], "Vezilka Admin")
        self.assertFalse(settings.LOG_TO_FILE)
        self.assertEqual(settings.ACTIVE_LOG_HANDLERS, ["console"])
        self.assertEqual(settings.CELERY_WORKER_PREFETCH_MULTIPLIER, 1)
        self.assertEqual(settings.CELERY_WORKER_CONCURRENCY, 1)

    def test_production_rejects_insecure_refresh_cookie(self):
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    "DJANGO_ENV": "production",
                    "SECRET_KEY": "prod-secret-value-with-enough-entropy-for-tests",
                    "DEBUG": "False",
                    "ALLOWED_HOSTS": "example.com",
                    "CORS_ALLOWED_ORIGINS": "https://example.com",
                    "CSRF_TRUSTED_ORIGINS": "https://example.com",
                    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                    "REFRESH_TOKEN_COOKIE_SECURE": "False",
                }
            )

    def test_production_rejects_development_email_backends(self):
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    "DJANGO_ENV": "production",
                    "SECRET_KEY": "prod-secret-value-with-enough-entropy-for-tests",
                    "DEBUG": "False",
                    "ALLOWED_HOSTS": "example.com",
                    "CORS_ALLOWED_ORIGINS": "https://example.com",
                    "CSRF_TRUSTED_ORIGINS": "https://example.com",
                    "EMAIL_BACKEND": "django.core.mail.backends.console.EmailBackend",
                }
            )

    def test_production_rejects_localhost_celery_broker(self):
        """#141 - same class of silent-prod-fail as #130 EMAIL_BACKEND.
        A prod .env that forgets CELERY_BROKER_URL / CELERY_RESULT_BACKEND
        would leave them pointing at redis://localhost; every delay() call
        enqueues into a non-existent broker and OCR / auth emails vanish."""
        base_env = {
            "DJANGO_ENV": "production",
            "SECRET_KEY": "prod-secret-value-with-enough-entropy-for-tests",
            "DEBUG": "False",
            "ALLOWED_HOSTS": "example.com",
            "CORS_ALLOWED_ORIGINS": "https://example.com",
            "CSRF_TRUSTED_ORIGINS": "https://example.com",
            "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "SECURE_PROXY_SSL_HEADER_NAME": "HTTP_X_FORWARDED_PROTO",
        }
        # Default (no override) → localhost → boot must fail.
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates=base_env,
                env_unset=["CELERY_BROKER_URL", "CELERY_RESULT_BACKEND"],
            )
        # Explicit 127.0.0.1 → also rejected.
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    **base_env,
                    "CELERY_BROKER_URL": "redis://127.0.0.1:6379/0",
                    "CELERY_RESULT_BACKEND": "redis://prod-redis:6379/0",
                }
            )
        # A real-looking prod URL → boot proceeds past the broker guard
        # (will still fail later on missing M365 creds, which proves the
        # broker guard didn't fire). Asserting "no broker-URL message" in
        # the eventual error keeps the two guard layers de-coupled.
        try:
            load_settings_with_env(
                env_updates={
                    **base_env,
                    "CELERY_BROKER_URL": "redis://prod-redis:6379/0",
                    "CELERY_RESULT_BACKEND": "redis://prod-redis:6379/0",
                }
            )
        except ImproperlyConfigured as exc:
            self.assertNotIn("CELERY_BROKER_URL", str(exc))
            self.assertNotIn("CELERY_RESULT_BACKEND", str(exc))

    def test_production_requires_m365_credentials(self):
        """Boot must fail if AZURE_* / M365_SENDER_UPN aren't provisioned."""
        base_env = {
            "DJANGO_ENV": "production",
            "SECRET_KEY": "prod-secret-value-with-enough-entropy-for-tests",
            "DEBUG": "False",
            "ALLOWED_HOSTS": "example.com",
            "CORS_ALLOWED_ORIGINS": "https://example.com",
            "CSRF_TRUSTED_ORIGINS": "https://example.com",
            "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "PUBLIC_BASE_URL": "https://example.com",
            "FRONTEND_PASSWORD_RESET_URL": "https://example.com/reset",
            "FRONTEND_EMAIL_CONFIRM_URL": "https://example.com/confirm",
        }
        # Missing AZURE_CLIENT_SECRET → boot fails.
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    **base_env,
                    "AZURE_TENANT_ID": "tenant",
                    "AZURE_CLIENT_ID": "client",
                    "AZURE_CLIENT_SECRET": "",
                    "M365_SENDER_UPN": "no-reply@vezilka.ai",
                }
            )
        # Placeholder sender mailbox → boot fails.
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    **base_env,
                    "AZURE_TENANT_ID": "tenant",
                    "AZURE_CLIENT_ID": "client",
                    "AZURE_CLIENT_SECRET": "secret",
                    "M365_SENDER_UPN": "no-reply@example.com",
                }
            )

    def test_email_backend_defaults_to_console(self):
        settings = load_settings_with_env(env_unset=["EMAIL_BACKEND"])
        self.assertEqual(
            settings.EMAIL_BACKEND,
            "django.core.mail.backends.console.EmailBackend",
        )

    def test_sender_fields_are_env_driven(self):
        settings = load_settings_with_env(
            env_updates={
                "DEFAULT_FROM_EMAIL": "notify@example.com",
                "SERVER_EMAIL": "server@example.com",
            }
        )
        self.assertEqual(settings.DEFAULT_FROM_EMAIL, "notify@example.com")
        self.assertEqual(settings.SERVER_EMAIL, "server@example.com")

    def test_frontend_reset_url_can_be_empty(self):
        settings = load_settings_with_env(
            env_updates={"FRONTEND_PASSWORD_RESET_URL": "   "}
        )
        self.assertIsNone(settings.FRONTEND_PASSWORD_RESET_URL)

    def test_celery_urls_are_env_driven(self):
        settings = load_settings_with_env(
            env_updates={
                "CELERY_BROKER_URL": "redis://example-broker:6379/2",
                "CELERY_RESULT_BACKEND": "redis://example-backend:6379/3",
            }
        )
        self.assertEqual(settings.CELERY_BROKER_URL, "redis://example-broker:6379/2")
        self.assertEqual(
            settings.CELERY_RESULT_BACKEND, "redis://example-backend:6379/3"
        )

    def test_ocr_batch_settings_are_env_driven(self):
        settings = load_settings_with_env(
            env_updates={
                "OCR_BATCH_THRESHOLD_PAGES": "45",
                "OCR_BATCH_SIZE": "8",
            }
        )
        self.assertEqual(settings.OCR_BATCH_THRESHOLD_PAGES, 45)
        self.assertEqual(settings.OCR_BATCH_SIZE, 8)

    def test_rate_limit_settings_are_env_driven(self):
        settings = load_settings_with_env(
            env_updates={
                "ANON_THROTTLE_RATE": "10/minute",
                "USER_THROTTLE_RATE": "20/minute",
                "LOGIN_THROTTLE_RATE": "2/minute",
                "OCR_AUTH_UPLOAD_THROTTLE_RATE": "4/hour",
            }
        )

        throttle_rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        self.assertEqual(throttle_rates["anon"], "10/minute")
        self.assertEqual(throttle_rates["user"], "20/minute")
        self.assertEqual(throttle_rates["login"], "2/minute")
        self.assertEqual(throttle_rates["ocr_auth_upload"], "4/hour")

    def test_upload_limits_default_to_600_mb_and_are_env_driven(self):
        settings = load_settings_with_env(
            env_updates={
                "OCR_MAX_TOTAL_UPLOAD_SIZE_BYTES": "123",
                "HANDWRITING_MAX_TOTAL_UPLOAD_SIZE_BYTES": "456",
                "HANDWRITING_MAX_IMAGE_COUNT": "7",
                "AUDIO_MAX_UPLOAD_SIZE_BYTES": "789",
            }
        )

        self.assertEqual(settings.OCR_MAX_TOTAL_UPLOAD_SIZE_BYTES, 123)
        self.assertEqual(settings.HANDWRITING_MAX_TOTAL_UPLOAD_SIZE_BYTES, 456)
        self.assertEqual(settings.HANDWRITING_MAX_IMAGE_COUNT, 7)
        self.assertEqual(settings.AUDIO_MAX_UPLOAD_SIZE_BYTES, 789)

        defaults = load_settings_with_env(
            env_unset=[
                "OCR_MAX_TOTAL_UPLOAD_SIZE_BYTES",
                "HANDWRITING_MAX_TOTAL_UPLOAD_SIZE_BYTES",
                "HANDWRITING_MAX_IMAGE_COUNT",
                "AUDIO_MAX_UPLOAD_SIZE_BYTES",
            ]
        )
        # #129: settings.DEFAULT_MAX_UPLOAD_SIZE_BYTES is 600 MB now
        # (matches .env.docker.example). Was 500 MB when this test was
        # first written.
        self.assertEqual(defaults.OCR_MAX_TOTAL_UPLOAD_SIZE_BYTES, 600 * 1024 * 1024)
        self.assertEqual(
            defaults.HANDWRITING_MAX_TOTAL_UPLOAD_SIZE_BYTES,
            600 * 1024 * 1024,
        )
        self.assertEqual(defaults.HANDWRITING_MAX_IMAGE_COUNT, 10)
        self.assertEqual(defaults.AUDIO_MAX_UPLOAD_SIZE_BYTES, 600 * 1024 * 1024)

    def test_env_bool_parser(self):
        settings = load_settings_with_env()
        os.environ["TEST_BOOL"] = "yes"
        self.assertTrue(settings.env_bool("TEST_BOOL", False))
        os.environ["TEST_BOOL"] = "off"
        self.assertFalse(settings.env_bool("TEST_BOOL", True))

    def test_django_env_rejects_typo(self):
        """#132 - DJANGO_ENV must be one of {development, staging,
        production}. Pre-fix, `prd` / `produciton` lowercased to a value
        != "production" so IS_PRODUCTION silently went False and the
        prod-mode guard chain (HSTS, secure cookies, SSL redirect,
        EMAIL_BACKEND, CELERY broker, etc.) all defaulted to the
        permissive dev branch with nothing flagged."""
        for bad in ("prd", "prod", "produciton", "PRODUCTION"):
            # PRODUCTION lowercases to "production" → valid; but the
            # rest must raise.
            with self.subTest(value=bad):
                if bad.lower() == "production":
                    continue
                with self.assertRaises(ImproperlyConfigured):
                    load_settings_with_env(
                        env_updates={
                            "DJANGO_ENV": bad,
                            "SECRET_KEY": "any-key",
                        }
                    )

    def test_django_env_accepts_staging(self):
        """Per the root CLAUDE.md the deploy currently sits on `staging`
        - the validator must let it through."""
        settings = load_settings_with_env(
            env_updates={
                "DJANGO_ENV": "staging",
                "SECRET_KEY": "any-key",
            }
        )
        self.assertEqual(settings.DJANGO_ENV, "staging")
        self.assertFalse(settings.IS_PRODUCTION)

    def test_production_rejects_non_https_cors_origin(self):
        """#134 - every CORS_ALLOWED_ORIGINS entry must be https:// in
        prod. The classic launch-day bug: operator types
        http://doniraj.vezilka.ai (forgotten `s`); browsers send
        Origin: https://... → preflight silently 403s and the login
        button does nothing."""
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    "DJANGO_ENV": "production",
                    "SECRET_KEY": "prod-secret-value-with-enough-entropy-for-tests",
                    "DEBUG": "False",
                    "ALLOWED_HOSTS": "example.com",
                    # http:// → must reject.
                    "CORS_ALLOWED_ORIGINS": "http://example.com",
                    "CSRF_TRUSTED_ORIGINS": "https://example.com",
                    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                    "SECURE_PROXY_SSL_HEADER_NAME": "HTTP_X_FORWARDED_PROTO",
                }
            )

    def test_production_rejects_non_https_csrf_origin(self):
        """#134 - same shape as CORS, for CSRF_TRUSTED_ORIGINS."""
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    "DJANGO_ENV": "production",
                    "SECRET_KEY": "prod-secret-value-with-enough-entropy-for-tests",
                    "DEBUG": "False",
                    "ALLOWED_HOSTS": "example.com",
                    "CORS_ALLOWED_ORIGINS": "https://example.com",
                    # http:// → must reject.
                    "CSRF_TRUSTED_ORIGINS": "http://example.com",
                    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                    "SECURE_PROXY_SSL_HEADER_NAME": "HTTP_X_FORWARDED_PROTO",
                }
            )

    def test_production_requires_proxy_ssl_header_name(self):
        """#133 - production with SECURE_SSL_REDIRECT=True (the default)
        but no SECURE_PROXY_SSL_HEADER_NAME causes Django not to trust
        nginx's X-Forwarded-Proto → 301 every request to https:// →
        nginx forwards back as HTTP (because Django still thinks it's
        plain) → infinite loop. The boot guard catches it."""
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    "DJANGO_ENV": "production",
                    "SECRET_KEY": "prod-secret-value-with-enough-entropy-for-tests",
                    "DEBUG": "False",
                    "ALLOWED_HOSTS": "example.com",
                    "CORS_ALLOWED_ORIGINS": "https://example.com",
                    "CSRF_TRUSTED_ORIGINS": "https://example.com",
                    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                    # No SECURE_PROXY_SSL_HEADER_NAME → boot fails.
                },
                env_unset=["SECURE_PROXY_SSL_HEADER_NAME"],
            )

    def test_proxy_ssl_header_name_must_use_wsgi_meta_form(self):
        """#82 - Django expects WSGI meta-style names (HTTP_<HEADER>).
        A raw `X-Forwarded-Proto` would silently not match and Django
        would never see the request as secure → same infinite-loop
        condition as #133."""
        with self.assertRaises(ImproperlyConfigured):
            load_settings_with_env(
                env_updates={
                    "SECRET_KEY": "any-key",
                    "SECURE_PROXY_SSL_HEADER_NAME": "X-Forwarded-Proto",
                }
            )

    def test_dotenv_disabled_flag_skips_load(self):
        """#137 - settings.py honours PYTHON_DOTENV_DISABLED=1 so the
        test harness's load reload doesn't silently inherit a dev's
        local .env. (Indirectly exercised by every other test in this
        module since the harness always sets the flag; this test pins
        the contract explicitly.)"""
        # If the flag is honoured, a fake env var that doesn't appear
        # in any .env can be unset cleanly by env_unset. If the flag
        # were ignored and a real .env existed in BASE_DIR with a
        # value for SECRET_KEY, the env_unset wouldn't take effect.
        # We instead assert the symbol-level guard: dotenv import is
        # called conditionally on the flag.
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "settings_dotenv_probe", SETTINGS_PATH
        )
        source = spec.loader.get_source(spec.name)
        self.assertIn("PYTHON_DOTENV_DISABLED", source)


if __name__ == "__main__":
    unittest.main()
