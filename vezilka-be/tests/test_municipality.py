"""User `municipality` field - register serializer + set-municipality endpoint."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from authorization.serializers import UserRegistrationSerializer

User = get_user_model()
pytestmark = pytest.mark.django_db

SET_URL = "/api/users/me/set-municipality/"


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


def _make_user(**over):
    defaults = dict(
        email="ana@example.com",
        password="StrongPass!123",
        username="ana",
        first_name="Ана",
        last_name="Анева",
    )
    defaults.update(over)
    return User.objects.create_user(**defaults)


def _reg_data(**over):
    data = dict(
        email="nov@example.com",
        username="novuser",
        password="StrongPass!123",
        password_confirm="StrongPass!123",
        first_name="Нов",
        last_name="Корисник",
        terms_accepted=True,
        privacy_accepted=True,
    )
    data.update(over)
    return data


# --- registration serializer ---------------------------------------------

def test_register_accepts_valid_municipality():
    s = UserRegistrationSerializer(data=_reg_data(municipality="Центар"))
    assert s.is_valid(), s.errors
    user = s.save()
    assert user.municipality == "Центар"


def test_register_accepts_outside_sentinel():
    s = UserRegistrationSerializer(data=_reg_data(municipality="outside_mk"))
    assert s.is_valid(), s.errors


def test_register_rejects_invalid_municipality():
    s = UserRegistrationSerializer(data=_reg_data(municipality="Атлантида"))
    assert not s.is_valid()
    assert "municipality" in s.errors


def test_register_without_municipality_ok():
    s = UserRegistrationSerializer(data=_reg_data())
    assert s.is_valid(), s.errors
    user = s.save()
    assert user.municipality == ""


# --- set-municipality endpoint --------------------------------------------

def test_set_municipality_requires_auth():
    res = APIClient().post(SET_URL, {"municipality": "Центар"}, format="json", secure=True)
    assert res.status_code in (401, 403)


def test_set_municipality_valid():
    user = _make_user()
    client = APIClient()
    client.force_authenticate(user)
    res = client.post(SET_URL, {"municipality": "Битола"}, format="json", secure=True)
    assert res.status_code == 200
    user.refresh_from_db()
    assert user.municipality == "Битола"


def test_set_municipality_outside_sentinel():
    user = _make_user(email="b@example.com", username="b")
    client = APIClient()
    client.force_authenticate(user)
    res = client.post(SET_URL, {"municipality": "outside_mk"}, format="json", secure=True)
    assert res.status_code == 200
    user.refresh_from_db()
    assert user.municipality == "outside_mk"


def test_set_municipality_rejects_unknown():
    user = _make_user(email="c@example.com", username="c")
    client = APIClient()
    client.force_authenticate(user)
    res = client.post(SET_URL, {"municipality": "Нешто"}, format="json", secure=True)
    assert res.status_code == 400
