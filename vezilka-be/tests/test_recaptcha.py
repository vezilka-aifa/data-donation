"""reCAPTCHA verifier + RecaptchaRequired permission wiring."""

from unittest import mock

import pytest
import requests
from django.test import override_settings
from rest_framework.test import APIClient

from authorization.recaptcha import verify_recaptcha_token

pytestmark = pytest.mark.django_db


def _siteverify(json_data, status_code=200):
    resp = mock.Mock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    return resp


# --- verifier unit tests ------------------------------------------------------

@override_settings(RECAPTCHA_SECRET_KEY="")
def test_dormant_passes_without_token():
    assert verify_recaptcha_token("") is True
    assert verify_recaptcha_token(None) is True


@override_settings(RECAPTCHA_SECRET_KEY="secret")
def test_missing_token_fails_when_enabled():
    assert verify_recaptcha_token("") is False
    assert verify_recaptcha_token(None) is False


@override_settings(RECAPTCHA_SECRET_KEY="secret")
@mock.patch("authorization.recaptcha.requests.post")
def test_success_true_passes(post):
    post.return_value = _siteverify({"success": True})
    assert verify_recaptcha_token("tok", remote_ip="203.0.113.5") is True


@override_settings(RECAPTCHA_SECRET_KEY="secret")
@mock.patch("authorization.recaptcha.requests.post")
def test_success_false_fails(post):
    post.return_value = _siteverify(
        {"success": False, "error-codes": ["invalid-input-response"]}
    )
    assert verify_recaptcha_token("tok") is False


@override_settings(RECAPTCHA_SECRET_KEY="secret")
@mock.patch(
    "authorization.recaptcha.requests.post",
    side_effect=requests.RequestException("boom"),
)
def test_network_error_fails_open(_post):
    # A reCAPTCHA outage must not lock users out - throttles remain the backstop.
    assert verify_recaptcha_token("tok") is True


# --- permission wiring (contact + auth endpoints) -----------------------------

CONTACT_URL = "/api/contact/messages/"
REGISTER_URL = "/api/register/"
LOGIN_URL = "/api/token/"


def _contact_payload(**over):
    payload = {
        "name": "Ана",
        "email": "ana@example.com",
        "message": "Здраво, ова е тест порака за контакт.",
    }
    payload.update(over)
    return payload


@override_settings(RECAPTCHA_SECRET_KEY="")
def test_contact_works_when_dormant():
    res = APIClient().post(CONTACT_URL, _contact_payload(), format="json", secure=True)
    assert res.status_code == 201


@override_settings(RECAPTCHA_SECRET_KEY="secret")
def test_contact_blocked_without_token_when_enabled():
    res = APIClient().post(CONTACT_URL, _contact_payload(), format="json", secure=True)
    assert res.status_code == 400


@override_settings(RECAPTCHA_SECRET_KEY="secret")
@mock.patch("authorization.recaptcha.requests.post")
def test_contact_passes_with_valid_token(post):
    post.return_value = _siteverify({"success": True})
    res = APIClient().post(
        CONTACT_URL, _contact_payload(recaptcha_token="tok"), format="json", secure=True
    )
    assert res.status_code == 201


@override_settings(RECAPTCHA_SECRET_KEY="secret")
def test_register_blocked_without_token_when_enabled():
    # Permission runs before serializer validation, so an empty body still 400s.
    res = APIClient().post(REGISTER_URL, {}, format="json", secure=True)
    assert res.status_code == 400


@override_settings(RECAPTCHA_SECRET_KEY="secret")
def test_login_blocked_without_token_when_enabled():
    res = APIClient().post(LOGIN_URL, {}, format="json", secure=True)
    assert res.status_code == 400
