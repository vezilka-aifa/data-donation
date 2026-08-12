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

from .models import Group, GroupInvitation, GroupInvitationStatus, GroupMembership
from .serializers import GroupNameSerializer, InviteSerializer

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

def _role(group, user_id):
    return "owner" if group.owner_id == user_id else "member"


def _member_ids(group):
    return list(group.memberships.values_list("user_id", flat=True))


def _member_dict(user, group, request):
    return {
        "id": str(user.id),
        "username": user.username,
        "avatar_url": avatar_url_for(user, request),
        "role": _role(group, user.id),
    }


def _my_group_ids(user):
    return list(
        GroupMembership.objects.filter(user=user).values_list("group_id", flat=True)
    )


def _annotated_groups(group_ids, field):
    """Groups with member_count + aggregated `field` points. Annotates on a
    queryset filtered only by id (not by membership) so the Sum/Count joins
    aren't narrowed by an unrelated filter."""
    return Group.objects.filter(id__in=group_ids).annotate(
        member_count=Count("memberships", distinct=True),
        points=Coalesce(Sum(f"memberships__user__{field}"), Value(0)),
    )


# --- groups CRUD ------------------------------------------------------------

class GroupListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        groups = _annotated_groups(_my_group_ids(request.user), "total_points").order_by(
            "-created_at"
        )
        data = [
            {
                "id": str(g.id),
                "name": g.name,
                "avatar_url": avatar_url_for(g, request),
                "member_count": g.member_count,
                "role": _role(g, request.user.id),
                "total_points": int(g.points or 0),
            }
            for g in groups
        ]
        return Response(data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = GroupNameSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["name"]
        if Group.objects.filter(name__iexact=name).exists():
            return Response(
                {"detail": "Веќе постои група со ова име.", "code": "name_taken"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        group = Group.objects.create(name=name, owner=request.user)
        GroupMembership.objects.create(group=group, user=request.user)
        audit.log("group.created", actor=request.user, target=group, request=request)
        return Response(
            {
                "id": str(group.id),
                "name": group.name,
                "avatar_url": None,
                "member_count": 1,
                "role": "owner",
                "total_points": int(request.user.total_points or 0),
            },
            status=status.HTTP_201_CREATED,
        )


class GroupDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_membership(self, request, pk):
        group = Group.objects.filter(pk=pk).first()
        if group is None:
            return None, None
        is_member = group.memberships.filter(user=request.user).exists()
        return group, is_member

    def get(self, request, pk):
        group, is_member = self._get_membership(request, pk)
        if group is None or not is_member:
            return Response(status=status.HTTP_404_NOT_FOUND)
        members = User.objects.filter(group_memberships__group=group).distinct()
        member_dicts = [_member_dict(u, group, request) for u in members]
        points = sum(int(getattr(u, "total_points", 0) or 0) for u in members)
        # Rank among all groups by total points.
        annotated = _annotated_groups(
            Group.objects.values_list("id", flat=True), "total_points"
        )
        my_points = next((g.points for g in annotated if g.id == group.id), points)
        rank = sum(1 for g in annotated if (g.points or 0) > (my_points or 0)) + 1
        return Response(
            {
                "id": str(group.id),
                "name": group.name,
                "avatar_url": avatar_url_for(group, request),
                "owner_id": str(group.owner_id),
                "my_role": _role(group, request.user.id),
                "member_count": len(member_dicts),
                "total_points": int(points),
                "rank": rank,
                "members": member_dicts,
            },
            status=status.HTTP_200_OK,
        )

    def patch(self, request, pk):
        group = Group.objects.filter(pk=pk).first()
        if group is None or group.owner_id != request.user.id:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = GroupNameSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["name"]
        if Group.objects.filter(name__iexact=name).exclude(pk=group.pk).exists():
            return Response(
                {"detail": "Веќе постои група со ова име.", "code": "name_taken"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        group.name = name
        group.save(update_fields=["name", "updated_at"])
        audit.log("group.renamed", actor=request.user, target=group, request=request)
        return Response({"id": str(group.id), "name": group.name}, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        group = Group.objects.filter(pk=pk).first()
        if group is None or group.owner_id != request.user.id:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if group.avatar:
            group.avatar.delete(save=False)
        audit.log("group.deleted", actor=request.user, target=group, request=request)
        group.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class GroupPublicProfileView(APIView):
    """``GET /api/groups/<uuid>/public/`` - public, logged-out-viewable
    projection of a group: avatar, name, the member list (each linkable to
    ``/u/<username>``), and the group's per-modality points summed over its
    members. Mirrors authorization.UserPublicProfileView; no membership required.
    Everything here is already public via the AllowAny leaderboard."""

    permission_classes = [AllowAny]

    def get(self, request, pk):
        group = Group.objects.filter(pk=pk).first()
        if group is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        members = User.objects.filter(group_memberships__group=group).distinct()
        member_dicts = [_member_dict(u, group, request) for u in members]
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
                "id": str(group.id),
                "name": group.name,
                "avatar_url": avatar_url_for(group, request),
                "member_count": len(member_dicts),
                "members": member_dicts,
                "points": {k: int(v or 0) for k, v in agg.items()},
            },
            status=status.HTTP_200_OK,
        )


class GroupAvatarView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle]
    parser_classes = (MultiPartParser, FormParser)

    def _owned(self, request, pk):
        group = Group.objects.filter(pk=pk).first()
        if group is None or group.owner_id != request.user.id:
            return None
        return group

    def post(self, request, pk):
        from donations.upload_limits import normalize_avatar_image, validate_avatar_upload

        group = self._owned(request, pk)
        if group is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        uploaded = request.FILES.get("avatar")
        validate_avatar_upload(uploaded)
        normalized = normalize_avatar_image(uploaded)
        if group.avatar:
            group.avatar.delete(save=False)
        group.avatar.save(f"{group.id}.jpg", ContentFile(normalized), save=True)
        audit.log("group.avatar_uploaded", actor=request.user, target=group, request=request)
        return Response({"avatar_url": avatar_url_for(group, request)}, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        group = self._owned(request, pk)
        if group is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if group.avatar:
            group.avatar.delete(save=False)
            group.avatar = None
            group.save(update_fields=["avatar", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- membership: invite / leave / kick --------------------------------------

class GroupInviteView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        group = Group.objects.filter(pk=pk).first()
        if group is None or group.owner_id != request.user.id:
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
            and not group.memberships.filter(user=target).exists()
            and not group.invitations.filter(
                invited_user=target, status=GroupInvitationStatus.PENDING
            ).exists()
        ):
            GroupInvitation.objects.create(
                group=group, invited_user=target, invited_by=request.user
            )
            audit.log(
                "group.invited",
                actor=request.user,
                target=group,
                request=request,
                metadata={"invited_user_id": str(target.id)},
            )

        return Response({"detail": INVITE_SENT}, status=status.HTTP_200_OK)


class GroupLeaveView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        group = Group.objects.filter(pk=pk).first()
        if group is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        membership = group.memberships.filter(user=request.user).first()
        if membership is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if group.owner_id == request.user.id:
            return Response(
                {
                    "detail": "Сопственикот не може да ја напушти групата. Избришете ја групата наместо тоа.",
                    "code": "owner_cannot_leave",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        membership.delete()
        audit.log("group.left", actor=request.user, target=group, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class GroupKickView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk, user_id):
        group = Group.objects.filter(pk=pk).first()
        if group is None or group.owner_id != request.user.id:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if str(user_id) == str(request.user.id):
            return Response(
                {"detail": "Не можете да се отстраните себеси.", "code": "cannot_kick_self"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        membership = group.memberships.filter(user_id=user_id).first()
        if membership is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        membership.delete()
        audit.log(
            "group.member_removed",
            actor=request.user,
            target=group,
            request=request,
            metadata={"removed_user_id": str(user_id)},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- open search + self-service join ----------------------------------------

class GroupSearchView(APIView):
    """``GET /api/groups/search/?q=<name>`` - open name search across ALL
    groups (not membership-scoped) so a user can discover and join one
    during onboarding. Case-insensitive substring; capped result set.
    """

    permission_classes = [IsAuthenticated]
    LIMIT = 10

    def get(self, request):
        q = str(request.query_params.get("q", "")).strip()
        if not q:
            return Response([], status=status.HTTP_200_OK)
        my_ids = set(_my_group_ids(request.user))
        groups = (
            Group.objects.filter(name__icontains=q)
            .annotate(member_count=Count("memberships", distinct=True))
            .order_by("-member_count", "name")[: self.LIMIT]
        )
        data = [
            {
                "id": str(g.id),
                "name": g.name,
                "avatar_url": avatar_url_for(g, request),
                "member_count": g.member_count,
                "is_member": g.id in my_ids,
            }
            for g in groups
        ]
        return Response(data, status=status.HTTP_200_OK)


class GroupJoinView(APIView):
    """``POST /api/groups/<uuid>/join/`` - open self-service join. Adds the
    current user as a member (idempotent). Distinct from the invite flow:
    anyone may join any group by id.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        group = Group.objects.filter(pk=pk).first()
        if group is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        _, created = GroupMembership.objects.get_or_create(
            group=group, user=request.user
        )
        if created:
            audit.log("group.joined", actor=request.user, target=group, request=request)
        member_count = group.memberships.count()
        return Response(
            {
                "id": str(group.id),
                "name": group.name,
                "role": _role(group, request.user.id),
                "member_count": member_count,
            },
            status=status.HTTP_200_OK,
        )


# --- group donations (all members' submissions, attributed) -----------------

class GroupDonationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        group = Group.objects.filter(pk=pk).first()
        if group is None or not group.memberships.filter(user=request.user).exists():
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

        member_ids = _member_ids(group)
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
                "group": {"id": str(group.id), "name": group.name},
                "donations": [data for _, data in items],
            },
            status=status.HTTP_200_OK,
        )


# --- invitations / notification bell ----------------------------------------

class MyInvitationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        invites = (
            GroupInvitation.objects.filter(
                invited_user=request.user, status=GroupInvitationStatus.PENDING
            )
            .select_related("group", "invited_by")
            .order_by("-created_at")
        )
        data = [
            {
                "id": str(inv.id),
                "group": {
                    "id": str(inv.group_id),
                    "name": inv.group.name,
                    "avatar_url": avatar_url_for(inv.group, request),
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
        return GroupInvitation.objects.filter(
            pk=pk, invited_user=request.user, status=GroupInvitationStatus.PENDING
        ).select_related("group").first()

    def accept(self, request, pk):
        inv = self._get(request, pk)
        if inv is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        GroupMembership.objects.get_or_create(group=inv.group, user=request.user)
        inv.status = GroupInvitationStatus.ACCEPTED
        inv.responded_at = timezone.now()
        inv.save(update_fields=["status", "responded_at"])
        audit.log("group.invite_accepted", actor=request.user, target=inv.group, request=request)
        return Response({"detail": "Се зачленивте во групата."}, status=status.HTTP_200_OK)

    def decline(self, request, pk):
        inv = self._get(request, pk)
        if inv is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        inv.status = GroupInvitationStatus.DECLINED
        inv.responded_at = timezone.now()
        inv.save(update_fields=["status", "responded_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvitationAcceptView(InvitationRespondView):
    def post(self, request, pk):
        return self.accept(request, pk)


class InvitationDeclineView(InvitationRespondView):
    def post(self, request, pk):
        return self.decline(request, pk)


# --- public group leaderboard -----------------------------------------------

class GroupLeaderboardView(APIView):
    permission_classes = [AllowAny]
    LIMIT = 20

    def get(self, request):
        metric = str(request.query_params.get("metric", "total")).strip().lower()
        period = str(request.query_params.get("period", "all")).strip().lower()
        if period in WINDOW_PERIODS:
            return self._windowed(request, metric, period)
        field = METRIC_TO_FIELD.get(metric, "total_points")

        qs = (
            Group.objects.annotate(
                member_count=Count("memberships", distinct=True),
                points=Coalesce(Sum(f"memberships__user__{field}"), Value(0)),
            )
            .order_by("-points", "name")
        )
        all_groups = list(qs)
        top_groups = all_groups[: self.LIMIT]
        top_ids = {g.id for g in top_groups}

        def row(g, rank):
            return {
                "id": str(g.id),
                "name": g.name,
                "avatar_url": avatar_url_for(g, request),
                "member_count": g.member_count,
                "points": int(g.points or 0),
                "rank": rank,
            }

        top = [row(g, idx + 1) for idx, g in enumerate(top_groups)]

        viewer = None
        if request.user.is_authenticated:
            my_ids = set(_my_group_ids(request.user))
            mine = [g for g in all_groups if g.id in my_ids and g.id not in top_ids]
            if mine:
                best = max(mine, key=lambda g: g.points or 0)
                rank = sum(1 for g in all_groups if (g.points or 0) > (best.points or 0)) + 1
                viewer = row(best, rank)

        return Response(
            {"top": top, "viewer": viewer, "metric": metric, "period": "all",
             "limit": self.LIMIT},
            status=status.HTTP_200_OK,
        )

    def _windowed(self, request, metric, period):
        """Rank groups by the sum of their members' points earned in the window
        (reuses the cached per-user windowed map)."""
        agg = points_by_user(metric, period)  # {user_id: points}
        group_pts = {}
        for gid, uid in GroupMembership.objects.values_list("group_id", "user_id"):
            p = agg.get(uid)
            if p:
                group_pts[gid] = group_pts.get(gid, 0) + p
        ranked = sorted(group_pts.items(), key=lambda x: (-x[1], str(x[0])))
        top_slice = ranked[: self.LIMIT]
        top_ids = {gid for gid, _ in top_slice}
        groups_by_id = {
            g.id: g
            for g in Group.objects.filter(id__in=list(top_ids)).annotate(
                member_count=Count("memberships", distinct=True)
            )
        }

        def row(g, pts, rank):
            return {
                "id": str(g.id),
                "name": g.name,
                "avatar_url": avatar_url_for(g, request),
                "member_count": g.member_count,
                "points": int(pts),
                "rank": rank,
            }

        top = []
        for idx, (gid, pts) in enumerate(top_slice):
            g = groups_by_id.get(gid)
            if g is not None:
                top.append(row(g, pts, idx + 1))

        viewer = None
        if request.user.is_authenticated:
            my_ids = [gid for gid in _my_group_ids(request.user) if gid not in top_ids]
            if my_ids:
                best_gid = max(my_ids, key=lambda gid: group_pts.get(gid, 0))
                best_pts = group_pts.get(best_gid, 0)
                rank = sum(1 for _, p in ranked if p > best_pts) + 1
                g = (
                    Group.objects.filter(id=best_gid)
                    .annotate(member_count=Count("memberships", distinct=True))
                    .first()
                )
                if g is not None:
                    viewer = row(g, best_pts, rank)

        return Response(
            {"top": top, "viewer": viewer, "metric": metric, "period": period,
             "limit": self.LIMIT},
            status=status.HTTP_200_OK,
        )
