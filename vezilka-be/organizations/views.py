from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db.models import Count, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from audit import helpers as audit
from authorization.serializers import avatar_url_for
from donations.leaderboard_windows import WINDOW_PERIODS, points_by_user

from .models import (
    Organization,
    OrganizationInvitation,
    OrganizationInvitationStatus,
    OrganizationMembership,
)
from .serializers import InviteSerializer, OrganizationNameSerializer

User = get_user_model()

# Same metric → User points field map as donations.views.LeaderboardView.
METRIC_TO_FIELD = {
    "total": "total_points",
    "audio": "audio_points",
    "handwritten": "handwritten_points",
    "ocr": "ocr_points",
    "scanned_text": "scanned_text_points",
    "raw_text": "raw_text_points",
}

INVITE_SENT = "Поканата за зачленување е испратена до внесениот корисник."

# Each donation type: (key, model import path is local to avoid an import cycle).


# --- helpers ----------------------------------------------------------------

def _role(organization, user_id):
    return "owner" if organization.owner_id == user_id else "member"


def _member_ids(organization):
    return list(organization.memberships.values_list("user_id", flat=True))


def _member_dict(user, organization, request):
    return {
        "id": str(user.id),
        "username": user.username,
        "avatar_url": avatar_url_for(user, request),
        "role": _role(organization, user.id),
    }


def _my_organization_ids(user):
    return list(
        OrganizationMembership.objects.filter(user=user).values_list(
            "organization_id", flat=True
        )
    )


def _annotated_organizations(organization_ids, field):
    """Organizations with member_count + aggregated `field` points. Annotates on
    a queryset filtered only by id (not by membership) so the Sum/Count joins
    aren't narrowed by an unrelated filter."""
    return Organization.objects.filter(id__in=organization_ids).annotate(
        member_count=Count("memberships", distinct=True),
        points=Coalesce(Sum(f"memberships__user__{field}"), Value(0)),
    )


# --- organizations CRUD -----------------------------------------------------

class OrganizationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        organizations = _annotated_organizations(
            _my_organization_ids(request.user), "total_points"
        ).order_by("-created_at")
        data = [
            {
                "id": str(o.id),
                "name": o.name,
                "avatar_url": avatar_url_for(o, request),
                "member_count": o.member_count,
                "role": _role(o, request.user.id),
                "total_points": int(o.points or 0),
            }
            for o in organizations
        ]
        return Response(data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = OrganizationNameSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["name"]
        if Organization.objects.filter(name__iexact=name).exists():
            return Response(
                {"detail": "Веќе постои организација со ова име.", "code": "name_taken"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        organization = Organization.objects.create(name=name, owner=request.user)
        OrganizationMembership.objects.create(
            organization=organization, user=request.user
        )
        audit.log(
            "organization.created", actor=request.user, target=organization, request=request
        )
        return Response(
            {
                "id": str(organization.id),
                "name": organization.name,
                "avatar_url": None,
                "member_count": 1,
                "role": "owner",
                "total_points": int(request.user.total_points or 0),
            },
            status=status.HTTP_201_CREATED,
        )


class OrganizationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_membership(self, request, pk):
        organization = Organization.objects.filter(pk=pk).first()
        if organization is None:
            return None, None
        is_member = organization.memberships.filter(user=request.user).exists()
        return organization, is_member

    def get(self, request, pk):
        organization, is_member = self._get_membership(request, pk)
        if organization is None or not is_member:
            return Response(status=status.HTTP_404_NOT_FOUND)
        members = User.objects.filter(
            organization_memberships__organization=organization
        ).distinct()
        member_dicts = [_member_dict(u, organization, request) for u in members]
        points = sum(int(getattr(u, "total_points", 0) or 0) for u in members)
        # Rank among all organizations by total points.
        annotated = _annotated_organizations(
            Organization.objects.values_list("id", flat=True), "total_points"
        )
        my_points = next(
            (o.points for o in annotated if o.id == organization.id), points
        )
        rank = sum(1 for o in annotated if (o.points or 0) > (my_points or 0)) + 1
        return Response(
            {
                "id": str(organization.id),
                "name": organization.name,
                "avatar_url": avatar_url_for(organization, request),
                "owner_id": str(organization.owner_id),
                "my_role": _role(organization, request.user.id),
                "member_count": len(member_dicts),
                "total_points": int(points),
                "rank": rank,
                "members": member_dicts,
            },
            status=status.HTTP_200_OK,
        )

    def patch(self, request, pk):
        organization = Organization.objects.filter(pk=pk).first()
        if organization is None or organization.owner_id != request.user.id:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = OrganizationNameSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["name"]
        if (
            Organization.objects.filter(name__iexact=name)
            .exclude(pk=organization.pk)
            .exists()
        ):
            return Response(
                {"detail": "Веќе постои организација со ова име.", "code": "name_taken"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        organization.name = name
        organization.save(update_fields=["name", "updated_at"])
        audit.log(
            "organization.renamed", actor=request.user, target=organization, request=request
        )
        return Response(
            {"id": str(organization.id), "name": organization.name},
            status=status.HTTP_200_OK,
        )

    def delete(self, request, pk):
        organization = Organization.objects.filter(pk=pk).first()
        if organization is None or organization.owner_id != request.user.id:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if organization.avatar:
            organization.avatar.delete(save=False)
        audit.log(
            "organization.deleted", actor=request.user, target=organization, request=request
        )
        organization.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationPublicProfileView(APIView):
    """``GET /api/organizations/<uuid>/public/`` - public, logged-out-viewable
    projection of an organization: avatar, name, the member list (each linkable
    to ``/u/<username>``), and per-modality points summed over its members.
    Mirrors authorization.UserPublicProfileView; no membership required."""

    permission_classes = [AllowAny]

    def get(self, request, pk):
        organization = Organization.objects.filter(pk=pk).first()
        if organization is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        members = User.objects.filter(
            organization_memberships__organization=organization
        ).distinct()
        member_dicts = [_member_dict(u, organization, request) for u in members]
        agg = members.aggregate(
            total=Coalesce(Sum("total_points"), Value(0)),
            audio=Coalesce(Sum("audio_points"), Value(0)),
            handwritten=Coalesce(Sum("handwritten_points"), Value(0)),
            ocr=Coalesce(Sum("ocr_points"), Value(0)),
            scanned_text=Coalesce(Sum("scanned_text_points"), Value(0)),
            raw_text=Coalesce(Sum("raw_text_points"), Value(0)),
            review=Coalesce(Sum("review_points"), Value(0)),
        )
        return Response(
            {
                "id": str(organization.id),
                "name": organization.name,
                "avatar_url": avatar_url_for(organization, request),
                "member_count": len(member_dicts),
                "members": member_dicts,
                "points": {k: int(v or 0) for k, v in agg.items()},
            },
            status=status.HTTP_200_OK,
        )


class OrganizationAvatarView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle]
    parser_classes = (MultiPartParser, FormParser)

    def _owned(self, request, pk):
        organization = Organization.objects.filter(pk=pk).first()
        if organization is None or organization.owner_id != request.user.id:
            return None
        return organization

    def post(self, request, pk):
        from donations.upload_limits import normalize_avatar_image, validate_avatar_upload

        organization = self._owned(request, pk)
        if organization is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        uploaded = request.FILES.get("avatar")
        validate_avatar_upload(uploaded)
        normalized = normalize_avatar_image(uploaded)
        if organization.avatar:
            organization.avatar.delete(save=False)
        organization.avatar.save(
            f"{organization.id}.jpg", ContentFile(normalized), save=True
        )
        audit.log(
            "organization.avatar_uploaded",
            actor=request.user,
            target=organization,
            request=request,
        )
        return Response(
            {"avatar_url": avatar_url_for(organization, request)},
            status=status.HTTP_200_OK,
        )

    def delete(self, request, pk):
        organization = self._owned(request, pk)
        if organization is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if organization.avatar:
            organization.avatar.delete(save=False)
            organization.avatar = None
            organization.save(update_fields=["avatar", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- membership: invite / leave / kick --------------------------------------

class OrganizationInviteView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        organization = Organization.objects.filter(pk=pk).first()
        if organization is None or organization.owner_id != request.user.id:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = InviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["identifier"]

        # Resolve as email first, else username (both case-insensitive). We
        # ALWAYS return the same success below - never reveal whether the
        # identifier matched a real account (anti-enumeration).
        normalized_email = User.objects.normalize_email(identifier)
        target = (
            User.objects.filter(email__iexact=normalized_email).first()
            or User.objects.filter(username__iexact=identifier).first()
        )

        if (
            target is not None
            and target.id != request.user.id
            and not organization.memberships.filter(user=target).exists()
            and not organization.invitations.filter(
                invited_user=target, status=OrganizationInvitationStatus.PENDING
            ).exists()
        ):
            OrganizationInvitation.objects.create(
                organization=organization, invited_user=target, invited_by=request.user
            )
            audit.log(
                "organization.invited",
                actor=request.user,
                target=organization,
                request=request,
                metadata={"invited_user_id": str(target.id)},
            )

        return Response({"detail": INVITE_SENT}, status=status.HTTP_200_OK)


class OrganizationLeaveView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        organization = Organization.objects.filter(pk=pk).first()
        if organization is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        membership = organization.memberships.filter(user=request.user).first()
        if membership is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if organization.owner_id == request.user.id:
            return Response(
                {
                    "detail": "Сопственикот не може да ја напушти организацијата. Избришете ја организацијата наместо тоа.",
                    "code": "owner_cannot_leave",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        membership.delete()
        audit.log(
            "organization.left", actor=request.user, target=organization, request=request
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationKickView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk, user_id):
        organization = Organization.objects.filter(pk=pk).first()
        if organization is None or organization.owner_id != request.user.id:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if str(user_id) == str(request.user.id):
            return Response(
                {"detail": "Не можете да се отстраните себеси.", "code": "cannot_kick_self"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        membership = organization.memberships.filter(user_id=user_id).first()
        if membership is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        membership.delete()
        audit.log(
            "organization.member_removed",
            actor=request.user,
            target=organization,
            request=request,
            metadata={"removed_user_id": str(user_id)},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- open search + self-service join ----------------------------------------

class OrganizationSearchView(APIView):
    """``GET /api/organizations/search/?q=<name>`` - open name search across
    ALL organizations (not membership-scoped) so a user can discover and
    join one during onboarding. Case-insensitive substring; capped set.
    """

    permission_classes = [IsAuthenticated]
    LIMIT = 10

    def get(self, request):
        q = str(request.query_params.get("q", "")).strip()
        if not q:
            return Response([], status=status.HTTP_200_OK)
        my_ids = set(_my_organization_ids(request.user))
        organizations = (
            Organization.objects.filter(name__icontains=q)
            .annotate(member_count=Count("memberships", distinct=True))
            .order_by("-member_count", "name")[: self.LIMIT]
        )
        data = [
            {
                "id": str(o.id),
                "name": o.name,
                "avatar_url": avatar_url_for(o, request),
                "member_count": o.member_count,
                "is_member": o.id in my_ids,
            }
            for o in organizations
        ]
        return Response(data, status=status.HTTP_200_OK)


class OrganizationJoinView(APIView):
    """``POST /api/organizations/<uuid>/join/`` - open self-service join.
    Adds the current user as a member (idempotent). Distinct from the invite
    flow: anyone may join any organization by id.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        organization = Organization.objects.filter(pk=pk).first()
        if organization is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        _, created = OrganizationMembership.objects.get_or_create(
            organization=organization, user=request.user
        )
        if created:
            audit.log(
                "organization.joined",
                actor=request.user,
                target=organization,
                request=request,
            )
        member_count = organization.memberships.count()
        return Response(
            {
                "id": str(organization.id),
                "name": organization.name,
                "role": _role(organization, request.user.id),
                "member_count": member_count,
            },
            status=status.HTTP_200_OK,
        )


# --- organization donations (all members' submissions, attributed) ----------

class OrganizationDonationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        organization = Organization.objects.filter(pk=pk).first()
        if (
            organization is None
            or not organization.memberships.filter(user=request.user).exists()
        ):
            return Response(status=status.HTTP_404_NOT_FOUND)

        from donations.models import (
            AudioSubmission,
            HandwrittenSubmission,
            OCRSubmission,
            RawTextDonation,
            ScannedTextCheck,
        )
        from donations.serializers import (
            AudioSubmissionSerializer,
            HandwrittenSubmissionSerializer,
            OCRSubmissionProfileSerializer,
            RawTextDonationProfileSerializer,
            ScannedTextCheckProfileSerializer,
        )

        member_ids = _member_ids(organization)
        member_filter = request.query_params.get("member")
        if member_filter and member_filter != "all" and member_filter in [str(m) for m in member_ids]:
            owner_ids = [member_filter]
        else:
            owner_ids = member_ids

        members = User.objects.filter(id__in=member_ids)
        owner_map = {
            u.id: {
                "id": str(u.id),
                "username": u.username,
                "avatar_url": avatar_url_for(u, request),
            }
            for u in members
        }

        # Each entry: (type_key, queryset, serializer, sort_field). The sort
        # field is the per-model "created" timestamp - ScannedTextCheck has no
        # created_at (it's claimed_at, the moment the page lease was taken).
        #
        # Perf (#groups): the profile serializers never output the multi-MB OCR
        # JSON blobs, but a naive SELECT * pulls + JSON-decodes them anyway. The
        # worst offender was ScannedTextCheck.select_related("document"), which
        # joins the document's initial_ocr_json/preprocessed_images onto EVERY
        # check row (only document.title is used) - ~2.7s for 11 rows. Deferring
        # the heavy columns drops the whole endpoint from ~3.1s to a few ms.
        types = [
            ("audio", AudioSubmission.objects.all(), AudioSubmissionSerializer, "created_at"),
            (
                "handwritten",
                HandwrittenSubmission.objects.prefetch_related("images"),
                HandwrittenSubmissionSerializer,
                "created_at",
            ),
            (
                "ocr",
                OCRSubmission.objects.defer(
                    "initial_ocr_json", "latest_ocr_json", "preprocessed_images"
                ),
                OCRSubmissionProfileSerializer,
                "created_at",
            ),
            (
                "raw_text",
                RawTextDonation.objects.prefetch_related("files"),
                RawTextDonationProfileSerializer,
                "created_at",
            ),
            (
                "scanned_checks",
                ScannedTextCheck.objects.select_related("document").defer(
                    "latest_ocr_json",
                    "document__initial_ocr_json",
                    "document__preprocessed_images",
                ),
                ScannedTextCheckProfileSerializer,
                "claimed_at",
            ),
        ]

        # Optional modality filter (?type=audio|handwritten|ocr|raw_text|
        # scanned_checks). Anything else (incl. "all"/missing) = every type.
        type_filter = request.query_params.get("type")
        valid_types = {t[0] for t in types}
        if type_filter in valid_types:
            types = [t for t in types if t[0] == type_filter]

        items = []
        for type_key, base_qs, Serializer, sort_field in types:
            qs = base_qs.filter(owner_id__in=owner_ids)
            for obj in qs:
                data = Serializer(obj, context={"request": request}).data
                data["_type"] = type_key
                data["owner"] = owner_map.get(obj.owner_id)
                items.append((getattr(obj, sort_field), data))

        items.sort(key=lambda pair: pair[0], reverse=True)
        return Response(
            {
                "organization": {"id": str(organization.id), "name": organization.name},
                "donations": [data for _, data in items],
            },
            status=status.HTTP_200_OK,
        )


# --- invitations / notification bell ----------------------------------------

class MyInvitationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        invites = (
            OrganizationInvitation.objects.filter(
                invited_user=request.user, status=OrganizationInvitationStatus.PENDING
            )
            .select_related("organization", "invited_by")
            .order_by("-created_at")
        )
        data = [
            {
                "id": str(inv.id),
                "organization": {
                    "id": str(inv.organization_id),
                    "name": inv.organization.name,
                    "avatar_url": avatar_url_for(inv.organization, request),
                },
                "invited_by_username": inv.invited_by.username if inv.invited_by else None,
                "created_at": inv.created_at.isoformat(),
            }
            for inv in invites
        ]
        return Response(data, status=status.HTTP_200_OK)


class InvitationRespondView(APIView):
    permission_classes = [IsAuthenticated]

    def _get(self, request, pk):
        return (
            OrganizationInvitation.objects.filter(
                pk=pk,
                invited_user=request.user,
                status=OrganizationInvitationStatus.PENDING,
            )
            .select_related("organization")
            .first()
        )

    def accept(self, request, pk):
        inv = self._get(request, pk)
        if inv is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        OrganizationMembership.objects.get_or_create(
            organization=inv.organization, user=request.user
        )
        inv.status = OrganizationInvitationStatus.ACCEPTED
        inv.responded_at = timezone.now()
        inv.save(update_fields=["status", "responded_at"])
        audit.log(
            "organization.invite_accepted",
            actor=request.user,
            target=inv.organization,
            request=request,
        )
        return Response(
            {"detail": "Се зачленивте во организацијата."}, status=status.HTTP_200_OK
        )

    def decline(self, request, pk):
        inv = self._get(request, pk)
        if inv is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        inv.status = OrganizationInvitationStatus.DECLINED
        inv.responded_at = timezone.now()
        inv.save(update_fields=["status", "responded_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvitationAcceptView(InvitationRespondView):
    def post(self, request, pk):
        return self.accept(request, pk)


class InvitationDeclineView(InvitationRespondView):
    def post(self, request, pk):
        return self.decline(request, pk)


# --- public organization leaderboard ----------------------------------------

class OrganizationLeaderboardView(APIView):
    permission_classes = [AllowAny]
    LIMIT = 20

    def get(self, request):
        metric = str(request.query_params.get("metric", "total")).strip().lower()
        period = str(request.query_params.get("period", "all")).strip().lower()
        if period in WINDOW_PERIODS:
            return self._windowed(request, metric, period)
        field = METRIC_TO_FIELD.get(metric, "total_points")

        qs = (
            Organization.objects.annotate(
                member_count=Count("memberships", distinct=True),
                points=Coalesce(Sum(f"memberships__user__{field}"), Value(0)),
            )
            .order_by("-points", "name")
        )
        all_organizations = list(qs)
        top_organizations = all_organizations[: self.LIMIT]
        top_ids = {o.id for o in top_organizations}

        def row(o, rank):
            return {
                "id": str(o.id),
                "name": o.name,
                "avatar_url": avatar_url_for(o, request),
                "member_count": o.member_count,
                "points": int(o.points or 0),
                "rank": rank,
            }

        top = [row(o, idx + 1) for idx, o in enumerate(top_organizations)]

        viewer = None
        if request.user.is_authenticated:
            my_ids = set(_my_organization_ids(request.user))
            mine = [
                o for o in all_organizations if o.id in my_ids and o.id not in top_ids
            ]
            if mine:
                best = max(mine, key=lambda o: o.points or 0)
                rank = (
                    sum(1 for o in all_organizations if (o.points or 0) > (best.points or 0))
                    + 1
                )
                viewer = row(best, rank)

        return Response(
            {"top": top, "viewer": viewer, "metric": metric, "period": "all",
             "limit": self.LIMIT},
            status=status.HTTP_200_OK,
        )

    def _windowed(self, request, metric, period):
        """Rank organizations by the sum of their members' points earned in the
        window (reuses the cached per-user windowed map)."""
        agg = points_by_user(metric, period)  # {user_id: points}
        org_pts = {}
        for oid, uid in OrganizationMembership.objects.values_list(
            "organization_id", "user_id"
        ):
            p = agg.get(uid)
            if p:
                org_pts[oid] = org_pts.get(oid, 0) + p
        ranked = sorted(org_pts.items(), key=lambda x: (-x[1], str(x[0])))
        top_slice = ranked[: self.LIMIT]
        top_ids = {oid for oid, _ in top_slice}
        orgs_by_id = {
            o.id: o
            for o in Organization.objects.filter(id__in=list(top_ids)).annotate(
                member_count=Count("memberships", distinct=True)
            )
        }

        def row(o, pts, rank):
            return {
                "id": str(o.id),
                "name": o.name,
                "avatar_url": avatar_url_for(o, request),
                "member_count": o.member_count,
                "points": int(pts),
                "rank": rank,
            }

        top = []
        for idx, (oid, pts) in enumerate(top_slice):
            o = orgs_by_id.get(oid)
            if o is not None:
                top.append(row(o, pts, idx + 1))

        viewer = None
        if request.user.is_authenticated:
            my_ids = [
                oid
                for oid in _my_organization_ids(request.user)
                if oid not in top_ids
            ]
            if my_ids:
                best_oid = max(my_ids, key=lambda oid: org_pts.get(oid, 0))
                best_pts = org_pts.get(best_oid, 0)
                rank = sum(1 for _, p in ranked if p > best_pts) + 1
                o = (
                    Organization.objects.filter(id=best_oid)
                    .annotate(member_count=Count("memberships", distinct=True))
                    .first()
                )
                if o is not None:
                    viewer = row(o, best_pts, rank)

        return Response(
            {"top": top, "viewer": viewer, "metric": metric, "period": period,
             "limit": self.LIMIT},
            status=status.HTTP_200_OK,
        )
