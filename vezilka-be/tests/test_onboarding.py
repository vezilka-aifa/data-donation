"""Post-signup onboarding: group/org open search + self-service join, and the
finish-onboarding flag."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from groups.models import Group, GroupMembership
from organizations.models import Organization, OrganizationMembership

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _user(username, email):
    return User.objects.create_user(
        email=email, password="StrongPass!123", username=username,
        first_name="F", last_name="L",
    )


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


# --- group search -----------------------------------------------------------

def test_group_search_icontains_and_is_member():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    mine = Group.objects.create(name="Мојот Тим", owner=a)
    GroupMembership.objects.create(group=mine, user=a)
    other = Group.objects.create(name="Друг Тим", owner=b)
    GroupMembership.objects.create(group=other, user=b)

    res = _client(a).get("/api/groups/search/?q=тим", secure=True)
    assert res.status_code == 200
    by_id = {r["id"]: r for r in res.data}
    assert str(mine.id) in by_id and str(other.id) in by_id
    assert by_id[str(mine.id)]["is_member"] is True
    assert by_id[str(other.id)]["is_member"] is False


def test_group_search_empty_query_returns_empty():
    a = _user("a", "a@example.com")
    Group.objects.create(name="Тим", owner=a)
    res = _client(a).get("/api/groups/search/?q=", secure=True)
    assert res.status_code == 200
    assert res.data == []


# --- group join (self-service, idempotent) ----------------------------------

def test_group_join_creates_membership_idempotent():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    g = Group.objects.create(name="Тим", owner=a)
    GroupMembership.objects.create(group=g, user=a)

    res = _client(b).post(f"/api/groups/{g.id}/join/", {}, format="json", secure=True)
    assert res.status_code == 200
    assert res.data["role"] == "member"
    assert GroupMembership.objects.filter(group=g, user=b).count() == 1

    # idempotent - second join doesn't duplicate
    res2 = _client(b).post(f"/api/groups/{g.id}/join/", {}, format="json", secure=True)
    assert res2.status_code == 200
    assert GroupMembership.objects.filter(group=g, user=b).count() == 1


# --- organization search + join ---------------------------------------------

def test_organization_search_and_join():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    o = Organization.objects.create(name="Институт", owner=a)
    OrganizationMembership.objects.create(organization=o, user=a)

    found = _client(b).get("/api/organizations/search/?q=инсти", secure=True)
    assert found.status_code == 200
    assert any(r["id"] == str(o.id) and r["is_member"] is False for r in found.data)

    res = _client(b).post(
        f"/api/organizations/{o.id}/join/", {}, format="json", secure=True
    )
    assert res.status_code == 200
    assert OrganizationMembership.objects.filter(organization=o, user=b).exists()


# --- finish onboarding flag -------------------------------------------------

def test_finish_onboarding_stamps_once():
    a = _user("a", "a@example.com")
    assert a.onboarding_completed_at is None
    res = _client(a).post("/api/users/me/finish-onboarding/", {}, format="json", secure=True)
    assert res.status_code == 204
    a.refresh_from_db()
    first = a.onboarding_completed_at
    assert first is not None

    # idempotent - timestamp is not overwritten on a repeat call
    res2 = _client(a).post("/api/users/me/finish-onboarding/", {}, format="json", secure=True)
    assert res2.status_code == 204
    a.refresh_from_db()
    assert a.onboarding_completed_at == first


def test_me_exposes_onboarding_completed_at():
    a = _user("a", "a@example.com")
    res = _client(a).get("/api/users/me/", secure=True)
    assert res.status_code == 200
    assert "onboarding_completed_at" in res.data["user"]
