"""Groups: CRUD, invites (anti-enumeration), membership, donations, leaderboard."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from groups.models import Group, GroupInvitation, GroupInvitationStatus, GroupMembership

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _user(username, email, points=0):
    u = User.objects.create_user(
        email=email, password="StrongPass!123", username=username,
        first_name="F", last_name="L",
    )
    if points:
        u.total_points = points
        u.save(update_fields=["total_points"])
    return u


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def _make_group(owner, name="Тим"):
    g = Group.objects.create(name=name, owner=owner)
    GroupMembership.objects.create(group=g, user=owner)
    return g


# --- create / list / detail -------------------------------------------------

def test_create_group_makes_owner_member():
    a = _user("a", "a@example.com")
    res = _client(a).post("/api/groups/", {"name": "Алфа"}, format="json", secure=True)
    assert res.status_code == 201
    assert res.data["role"] == "owner"
    gid = res.data["id"]
    assert GroupMembership.objects.filter(group_id=gid, user=a).exists()


def test_create_group_duplicate_name_rejected():
    a = _user("a", "a@example.com")
    _make_group(a, "Алфа")
    res = _client(a).post("/api/groups/", {"name": "алфа"}, format="json", secure=True)
    assert res.status_code == 400


def test_detail_member_only():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    g = _make_group(a)
    assert _client(a).get(f"/api/groups/{g.id}/", secure=True).status_code == 200
    assert _client(b).get(f"/api/groups/{g.id}/", secure=True).status_code == 404


def test_rename_and_delete_owner_only():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    g = _make_group(a)
    GroupMembership.objects.create(group=g, user=b)
    # member can't rename/delete
    assert _client(b).patch(f"/api/groups/{g.id}/", {"name": "X"}, format="json", secure=True).status_code == 404
    assert _client(b).delete(f"/api/groups/{g.id}/", secure=True).status_code == 404
    # owner can
    assert _client(a).patch(f"/api/groups/{g.id}/", {"name": "Бета"}, format="json", secure=True).status_code == 200
    assert _client(a).delete(f"/api/groups/{g.id}/", secure=True).status_code == 204


# --- invites (anti-enumeration) ---------------------------------------------

def test_invite_by_username_creates_pending():
    a = _user("a", "a@example.com")
    b = _user("bob", "bob@example.com")
    g = _make_group(a)
    res = _client(a).post(f"/api/groups/{g.id}/invite/", {"identifier": "bob"}, format="json", secure=True)
    assert res.status_code == 200
    assert GroupInvitation.objects.filter(group=g, invited_user=b, status="pending").exists()


def test_invite_by_email_creates_pending():
    a = _user("a", "a@example.com")
    b = _user("bob", "BOB@Example.com")
    g = _make_group(a)
    res = _client(a).post(f"/api/groups/{g.id}/invite/", {"identifier": "bob@example.com"}, format="json", secure=True)
    assert res.status_code == 200
    assert GroupInvitation.objects.filter(group=g, invited_user=b).exists()


def test_invite_unknown_identifier_still_succeeds_no_row():
    a = _user("a", "a@example.com")
    g = _make_group(a)
    res = _client(a).post(f"/api/groups/{g.id}/invite/", {"identifier": "ghost"}, format="json", secure=True)
    assert res.status_code == 200  # anti-enumeration
    assert GroupInvitation.objects.filter(group=g).count() == 0


def test_invite_owner_only():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    g = _make_group(a)
    GroupMembership.objects.create(group=g, user=b)
    res = _client(b).post(f"/api/groups/{g.id}/invite/", {"identifier": "a"}, format="json", secure=True)
    assert res.status_code == 404


# --- invitation accept / decline --------------------------------------------

def test_accept_invitation_creates_membership():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    g = _make_group(a)
    inv = GroupInvitation.objects.create(group=g, invited_user=b, invited_by=a)
    listing = _client(b).get("/api/groups/invitations/", secure=True)
    assert len(listing.data) == 1
    res = _client(b).post(f"/api/groups/invitations/{inv.id}/accept/", {}, format="json", secure=True)
    assert res.status_code == 200
    assert GroupMembership.objects.filter(group=g, user=b).exists()
    inv.refresh_from_db()
    assert inv.status == GroupInvitationStatus.ACCEPTED


def test_decline_invitation_no_membership():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    g = _make_group(a)
    inv = GroupInvitation.objects.create(group=g, invited_user=b, invited_by=a)
    res = _client(b).post(f"/api/groups/invitations/{inv.id}/decline/", {}, format="json", secure=True)
    assert res.status_code == 204
    assert not GroupMembership.objects.filter(group=g, user=b).exists()


# --- leave / kick -----------------------------------------------------------

def test_member_leaves_owner_cannot():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    g = _make_group(a)
    GroupMembership.objects.create(group=g, user=b)
    assert _client(b).post(f"/api/groups/{g.id}/leave/", {}, format="json", secure=True).status_code == 204
    assert _client(a).post(f"/api/groups/{g.id}/leave/", {}, format="json", secure=True).status_code == 403


def test_kick_owner_only_not_self():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    g = _make_group(a)
    GroupMembership.objects.create(group=g, user=b)
    # owner can't kick self
    assert _client(a).delete(f"/api/groups/{g.id}/members/{a.id}/", secure=True).status_code == 400
    # member can't kick
    assert _client(b).delete(f"/api/groups/{g.id}/members/{a.id}/", secure=True).status_code == 404
    # owner kicks b
    assert _client(a).delete(f"/api/groups/{g.id}/members/{b.id}/", secure=True).status_code == 204
    assert not GroupMembership.objects.filter(group=g, user=b).exists()


# --- donations (attributed) -------------------------------------------------

def test_group_donations_attributed_and_filtered():
    from donations.models import OCRSubmission

    a = _user("a", "a@example.com")
    b = _user("bob", "bob@example.com")
    g = _make_group(a)
    GroupMembership.objects.create(group=g, user=b)
    OCRSubmission.objects.create(owner=b, status="processing", page_count=3, document_name="d.pdf")

    res = _client(a).get(f"/api/groups/{g.id}/donations/", secure=True)
    assert res.status_code == 200
    donations = res.data["donations"]
    assert len(donations) == 1
    assert donations[0]["_type"] == "ocr"
    assert donations[0]["owner"]["username"] == "bob"
    # filter by owner a → none
    res2 = _client(a).get(f"/api/groups/{g.id}/donations/?member={a.id}", secure=True)
    assert len(res2.data["donations"]) == 0


def test_group_donations_mixed_types_and_modality_filter():
    """Regression: ScannedTextCheck has no created_at (it's claimed_at), which
    used to crash the donations endpoint. Also covers the ?type= filter."""
    from datetime import timedelta

    from django.utils import timezone

    from donations.models import OCRSubmission, ScannedTextCheck, ScannedTextDocument

    a = _user("a", "a@example.com")
    b = _user("bob", "bob@example.com")
    g = _make_group(a)
    GroupMembership.objects.create(group=g, user=b)

    OCRSubmission.objects.create(owner=b, status="processing", page_count=3, document_name="d.pdf")
    doc = ScannedTextDocument.objects.create(
        title="Документ", source_file="scanned_text_pool/source/x.pdf", page_count=2,
    )
    ScannedTextCheck.objects.create(
        document=doc, owner=b, claimed_page_indices=[0, 1],
        expires_at=timezone.now() + timedelta(hours=1),
    )

    # Both types come back, newest-first, without the old AttributeError.
    res = _client(a).get(f"/api/groups/{g.id}/donations/", secure=True)
    assert res.status_code == 200
    assert {d["_type"] for d in res.data["donations"]} == {"ocr", "scanned_checks"}

    # Modality filter narrows to a single type.
    only_checks = _client(a).get(f"/api/groups/{g.id}/donations/?type=scanned_checks", secure=True)
    assert [d["_type"] for d in only_checks.data["donations"]] == ["scanned_checks"]
    only_ocr = _client(a).get(f"/api/groups/{g.id}/donations/?type=ocr", secure=True)
    assert [d["_type"] for d in only_ocr.data["donations"]] == ["ocr"]

    # Unknown type falls through to "all".
    bogus = _client(a).get(f"/api/groups/{g.id}/donations/?type=nope", secure=True)
    assert len(bogus.data["donations"]) == 2


# --- leaderboard ------------------------------------------------------------

def test_group_leaderboard_sums_points():
    a = _user("a", "a@example.com", points=100)
    b = _user("b", "b@example.com", points=50)
    g = _make_group(a)
    GroupMembership.objects.create(group=g, user=b)
    res = APIClient().get("/api/leaderboard/groups/?metric=total", secure=True)
    assert res.status_code == 200
    assert res.data["top"][0]["points"] == 150
    assert res.data["top"][0]["member_count"] == 2
