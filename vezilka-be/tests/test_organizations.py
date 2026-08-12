"""Organizations: CRUD, invites (anti-enumeration), membership, donations, leaderboard."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from organizations.models import (
    Organization,
    OrganizationInvitation,
    OrganizationInvitationStatus,
    OrganizationMembership,
)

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


def _make_org(owner, name="Тим"):
    o = Organization.objects.create(name=name, owner=owner)
    OrganizationMembership.objects.create(organization=o, user=owner)
    return o


# --- create / list / detail -------------------------------------------------

def test_create_org_makes_owner_member():
    a = _user("a", "a@example.com")
    res = _client(a).post("/api/organizations/", {"name": "Алфа"}, format="json", secure=True)
    assert res.status_code == 201
    assert res.data["role"] == "owner"
    oid = res.data["id"]
    assert OrganizationMembership.objects.filter(organization_id=oid, user=a).exists()


def test_create_org_duplicate_name_rejected():
    a = _user("a", "a@example.com")
    _make_org(a, "Алфа")
    res = _client(a).post("/api/organizations/", {"name": "алфа"}, format="json", secure=True)
    assert res.status_code == 400


def test_detail_member_only():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    o = _make_org(a)
    assert _client(a).get(f"/api/organizations/{o.id}/", secure=True).status_code == 200
    assert _client(b).get(f"/api/organizations/{o.id}/", secure=True).status_code == 404


def test_rename_and_delete_owner_only():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    o = _make_org(a)
    OrganizationMembership.objects.create(organization=o, user=b)
    # member can't rename/delete
    assert _client(b).patch(f"/api/organizations/{o.id}/", {"name": "X"}, format="json", secure=True).status_code == 404
    assert _client(b).delete(f"/api/organizations/{o.id}/", secure=True).status_code == 404
    # owner can
    assert _client(a).patch(f"/api/organizations/{o.id}/", {"name": "Бета"}, format="json", secure=True).status_code == 200
    assert _client(a).delete(f"/api/organizations/{o.id}/", secure=True).status_code == 204


# --- invites (anti-enumeration) ---------------------------------------------

def test_invite_by_username_creates_pending():
    a = _user("a", "a@example.com")
    b = _user("bob", "bob@example.com")
    o = _make_org(a)
    res = _client(a).post(f"/api/organizations/{o.id}/invite/", {"identifier": "bob"}, format="json", secure=True)
    assert res.status_code == 200
    assert OrganizationInvitation.objects.filter(organization=o, invited_user=b, status="pending").exists()


def test_invite_by_email_creates_pending():
    a = _user("a", "a@example.com")
    b = _user("bob", "BOB@Example.com")
    o = _make_org(a)
    res = _client(a).post(f"/api/organizations/{o.id}/invite/", {"identifier": "bob@example.com"}, format="json", secure=True)
    assert res.status_code == 200
    assert OrganizationInvitation.objects.filter(organization=o, invited_user=b).exists()


def test_invite_unknown_identifier_still_succeeds_no_row():
    a = _user("a", "a@example.com")
    o = _make_org(a)
    res = _client(a).post(f"/api/organizations/{o.id}/invite/", {"identifier": "ghost"}, format="json", secure=True)
    assert res.status_code == 200  # anti-enumeration
    assert OrganizationInvitation.objects.filter(organization=o).count() == 0


def test_invite_owner_only():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    o = _make_org(a)
    OrganizationMembership.objects.create(organization=o, user=b)
    res = _client(b).post(f"/api/organizations/{o.id}/invite/", {"identifier": "a"}, format="json", secure=True)
    assert res.status_code == 404


# --- invitation accept / decline --------------------------------------------

def test_accept_invitation_creates_membership():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    o = _make_org(a)
    inv = OrganizationInvitation.objects.create(organization=o, invited_user=b, invited_by=a)
    listing = _client(b).get("/api/organizations/invitations/", secure=True)
    assert len(listing.data) == 1
    res = _client(b).post(f"/api/organizations/invitations/{inv.id}/accept/", {}, format="json", secure=True)
    assert res.status_code == 200
    assert OrganizationMembership.objects.filter(organization=o, user=b).exists()
    inv.refresh_from_db()
    assert inv.status == OrganizationInvitationStatus.ACCEPTED


def test_decline_invitation_no_membership():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    o = _make_org(a)
    inv = OrganizationInvitation.objects.create(organization=o, invited_user=b, invited_by=a)
    res = _client(b).post(f"/api/organizations/invitations/{inv.id}/decline/", {}, format="json", secure=True)
    assert res.status_code == 204
    assert not OrganizationMembership.objects.filter(organization=o, user=b).exists()


# --- leave / kick -----------------------------------------------------------

def test_member_leaves_owner_cannot():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    o = _make_org(a)
    OrganizationMembership.objects.create(organization=o, user=b)
    assert _client(b).post(f"/api/organizations/{o.id}/leave/", {}, format="json", secure=True).status_code == 204
    assert _client(a).post(f"/api/organizations/{o.id}/leave/", {}, format="json", secure=True).status_code == 403


def test_kick_owner_only_not_self():
    a = _user("a", "a@example.com")
    b = _user("b", "b@example.com")
    o = _make_org(a)
    OrganizationMembership.objects.create(organization=o, user=b)
    # owner can't kick self
    assert _client(a).delete(f"/api/organizations/{o.id}/members/{a.id}/", secure=True).status_code == 400
    # member can't kick
    assert _client(b).delete(f"/api/organizations/{o.id}/members/{a.id}/", secure=True).status_code == 404
    # owner kicks b
    assert _client(a).delete(f"/api/organizations/{o.id}/members/{b.id}/", secure=True).status_code == 204
    assert not OrganizationMembership.objects.filter(organization=o, user=b).exists()


# --- donations (attributed) -------------------------------------------------

def test_org_donations_attributed_and_filtered():
    from donations.models import OCRSubmission

    a = _user("a", "a@example.com")
    b = _user("bob", "bob@example.com")
    o = _make_org(a)
    OrganizationMembership.objects.create(organization=o, user=b)
    OCRSubmission.objects.create(owner=b, status="processing", page_count=3, document_name="d.pdf")

    res = _client(a).get(f"/api/organizations/{o.id}/donations/", secure=True)
    assert res.status_code == 200
    donations = res.data["donations"]
    assert len(donations) == 1
    assert donations[0]["_type"] == "ocr"
    assert donations[0]["owner"]["username"] == "bob"
    # filter by owner a → none
    res2 = _client(a).get(f"/api/organizations/{o.id}/donations/?member={a.id}", secure=True)
    assert len(res2.data["donations"]) == 0


def test_org_donations_mixed_types_and_modality_filter():
    """Regression: ScannedTextCheck has no created_at (it's claimed_at), which
    used to crash the donations endpoint. Also covers the ?type= filter."""
    from datetime import timedelta

    from django.utils import timezone

    from donations.models import OCRSubmission, ScannedTextCheck, ScannedTextDocument

    a = _user("a", "a@example.com")
    b = _user("bob", "bob@example.com")
    o = _make_org(a)
    OrganizationMembership.objects.create(organization=o, user=b)

    OCRSubmission.objects.create(owner=b, status="processing", page_count=3, document_name="d.pdf")
    doc = ScannedTextDocument.objects.create(
        title="Документ", source_file="scanned_text_pool/source/x.pdf", page_count=2,
    )
    ScannedTextCheck.objects.create(
        document=doc, owner=b, claimed_page_indices=[0, 1],
        expires_at=timezone.now() + timedelta(hours=1),
    )

    # Both types come back, newest-first, without the old AttributeError.
    res = _client(a).get(f"/api/organizations/{o.id}/donations/", secure=True)
    assert res.status_code == 200
    assert {d["_type"] for d in res.data["donations"]} == {"ocr", "scanned_checks"}

    # Modality filter narrows to a single type.
    only_checks = _client(a).get(f"/api/organizations/{o.id}/donations/?type=scanned_checks", secure=True)
    assert [d["_type"] for d in only_checks.data["donations"]] == ["scanned_checks"]
    only_ocr = _client(a).get(f"/api/organizations/{o.id}/donations/?type=ocr", secure=True)
    assert [d["_type"] for d in only_ocr.data["donations"]] == ["ocr"]

    # Unknown type falls through to "all".
    bogus = _client(a).get(f"/api/organizations/{o.id}/donations/?type=nope", secure=True)
    assert len(bogus.data["donations"]) == 2


# --- leaderboard ------------------------------------------------------------

def test_org_leaderboard_sums_points():
    a = _user("a", "a@example.com", points=100)
    b = _user("b", "b@example.com", points=50)
    o = _make_org(a)
    OrganizationMembership.objects.create(organization=o, user=b)
    res = APIClient().get("/api/leaderboard/organizations/?metric=total", secure=True)
    assert res.status_code == 200
    assert res.data["top"][0]["points"] == 150
    assert res.data["top"][0]["member_count"] == 2
