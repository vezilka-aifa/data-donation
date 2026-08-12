"""Public user profile endpoint: GET /api/users/by-username/<username>/public/ (AllowAny)."""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from groups.models import Group, GroupMembership
from organizations.models import Organization, OrganizationMembership

User = get_user_model()
pytestmark = pytest.mark.django_db


def _user(username, email, **points):
    u = User.objects.create_user(
        email=email, password="StrongPass!123", username=username,
        first_name="F", last_name="L",
    )
    if points:
        for k, v in points.items():
            setattr(u, k, v)
        u.save(update_fields=list(points))
    return u


def _client(user=None):
    c = APIClient()
    if user is not None:
        c.force_authenticate(user)
    return c


def _url(username):
    return f"/api/users/by-username/{username}/public/"


def test_public_profile_anonymous_can_fetch():
    u = _user("donor", "donor@example.com", total_points=120, audio_points=70, ocr_points=50)
    res = _client().get(_url(u.username), secure=True)  # no auth
    assert res.status_code == 200
    data = res.data
    assert data["id"] == str(u.id)
    assert data["username"] == "donor"
    assert data["points"] == {
        "total": 120, "audio": 70, "handwritten": 0,
        "ocr": 50, "scanned_text": 0, "raw_text": 0, "review": 0,
    }
    assert data["organizations"] == []
    assert data["groups"] == []


def test_public_profile_auth_can_fetch_another():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com", total_points=5)
    res = _client(a).get(_url(b.username), secure=True)
    assert res.status_code == 200
    assert res.data["username"] == "b"


def test_public_profile_inactive_404():
    u = _user("ghost", "ghost@example.com")
    u.is_active = False
    u.save(update_fields=["is_active"])
    assert _client().get(_url(u.username), secure=True).status_code == 404


def test_public_profile_unknown_username_404():
    assert _client().get(_url("nobody_here"), secure=True).status_code == 404


def test_public_profile_wrong_case_404():
    # Username uniqueness is case-sensitive; lookup is exact-case.
    _user("CaseUser", "case@example.com")
    assert _client().get(_url("caseuser"), secure=True).status_code == 404


def test_public_profile_lists_groups_with_member_count_no_role():
    owner = _user("owner", "owner@example.com")
    member = _user("member", "member@example.com")
    g = Group.objects.create(name="Тим", owner=owner)
    GroupMembership.objects.create(group=g, user=owner)
    GroupMembership.objects.create(group=g, user=member)

    res = _client().get(_url(member.username), secure=True)
    assert res.status_code == 200
    groups = res.data["groups"]
    assert len(groups) == 1
    row = groups[0]
    assert row["id"] == str(g.id)
    assert row["name"] == "Тим"
    assert row["member_count"] == 2
    assert "role" not in row  # role is not relevant to a public viewer
    assert "avatar_url" in row


def test_public_profile_lists_organizations_with_member_count_no_role():
    owner = _user("owner", "owner@example.com")
    member = _user("member", "member@example.com")
    o = Organization.objects.create(name="Институт", owner=owner)
    OrganizationMembership.objects.create(organization=o, user=owner)
    OrganizationMembership.objects.create(organization=o, user=member)

    res = _client().get(_url(member.username), secure=True)
    assert res.status_code == 200
    organizations = res.data["organizations"]
    assert len(organizations) == 1
    row = organizations[0]
    assert row["id"] == str(o.id)
    assert row["name"] == "Институт"
    assert row["member_count"] == 2
    assert "role" not in row  # role is not relevant to a public viewer
    assert "avatar_url" in row
