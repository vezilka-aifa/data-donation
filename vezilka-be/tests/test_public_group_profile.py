"""Public group/organization profile endpoints (AllowAny): the member list (with
usernames for linking) + per-modality points summed over members."""

import uuid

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


def _user(username, **points):
    u = User.objects.create_user(
        email=f"{username}@example.com", password="StrongPass!123",
        username=username, first_name="F", last_name="L",
    )
    if points:
        for k, v in points.items():
            setattr(u, k, v)
        u.save(update_fields=list(points))
    return u


def test_group_public_profile_anonymous_members_and_points():
    owner = _user("owner", audio_points=10, total_points=10)
    _user("member", handwritten_points=5, raw_text_points=3, total_points=8)
    member = User.objects.get(username="member")
    g = Group.objects.create(name="Тест група", owner=owner)
    GroupMembership.objects.create(group=g, user=owner)
    GroupMembership.objects.create(group=g, user=member)

    # Works logged-out (AllowAny).
    res = APIClient().get(f"/api/groups/{g.id}/public/", secure=True)
    assert res.status_code == 200
    body = res.data
    assert body["name"] == "Тест група"
    assert body["member_count"] == 2
    assert {m["username"] for m in body["members"]} == {"owner", "member"}
    roles = {m["username"]: m["role"] for m in body["members"]}
    assert roles["owner"] == "owner" and roles["member"] == "member"
    # Per-modality points summed over members.
    assert body["points"]["audio"] == 10
    assert body["points"]["handwritten"] == 5
    assert body["points"]["raw_text"] == 3
    assert body["points"]["total"] == 18
    assert body["points"]["ocr"] == 0


def test_group_public_profile_404_for_missing():
    res = APIClient().get(f"/api/groups/{uuid.uuid4()}/public/", secure=True)
    assert res.status_code == 404


def test_organization_public_profile_anonymous():
    owner = _user("oowner", ocr_points=7, total_points=7)
    o = Organization.objects.create(name="Тест орг", owner=owner)
    OrganizationMembership.objects.create(organization=o, user=owner)

    res = APIClient().get(f"/api/organizations/{o.id}/public/", secure=True)
    assert res.status_code == 200
    assert res.data["name"] == "Тест орг"
    assert res.data["member_count"] == 1
    assert res.data["members"][0]["username"] == "oowner"
    assert res.data["points"]["ocr"] == 7
    assert res.data["points"]["total"] == 7
