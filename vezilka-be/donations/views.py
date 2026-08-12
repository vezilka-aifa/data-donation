from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Sum
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

import audit

from .choices import DonationModality, SubmissionStatus
from .models import (
    AvailableText,
    HandwrittenSubmission,
    HandwrittenSubmissionImage,
    AudioSubmission,
    OCRSubmission,
    RawTextDonation,
    RawTextDonationFile,
)
from .anon_donation_gate import anon_donation_block, set_anon_donation_cookie
from .leaderboard_points import (
    count_words_from_text,
    sync_audio_submission_points,
    sync_handwritten_submission_points,
)
from .protected_media import serve_protected_media
from .reviews import get_client_ip
from .leaderboard_windows import WINDOW_PERIODS, points_by_user
from .text_lifecycle import NoAvailableTextError
from .throttles import (
    AudioUploadAnonymousThrottle,
    AudioUploadAuthenticatedThrottle,
    HandwritingUploadAnonymousThrottle,
    HandwritingUploadAuthenticatedThrottle,
    TextReservationAnonymousThrottle,
    TextReservationAuthenticatedThrottle,
    hash_client_ip,
)
from .serializers import (
    AvailableTextAdminSerializer,
    AvailableTextSerializer,
    HandwrittenSubmissionAdminSerializer,
    HandwrittenSubmissionSerializer,
    AudioSubmissionAdminSerializer,
    AudioSubmissionSerializer,
    UserLeaderboardSerializer,
)

User = get_user_model()


def _audit_submission_created(*, request, submission, modality, serializer=None):
    """Emit `donation.uploaded` + `donation.created` for a freshly-saved row.

    Captures size + mime for the uploaded artefact.

    #89 - `mime` and `size_bytes` are read off the *serializer* (which
    stashed them during validate() from the in-flight UploadedFile)
    rather than off the post-save FieldFile descriptor. FieldFile has
    no `content_type` attribute, so the pre-#89 read returned None for
    every submission and `donation.uploaded.metadata.mime` was
    permanently null in the audit log. Size still falls back to the
    FieldFile if the serializer didn't capture it (e.g. legacy callers).
    """
    size_bytes = getattr(serializer, "_audit_size_bytes", None)
    mime = getattr(serializer, "_audit_mime", None)
    if size_bytes is None:
        file_field = getattr(submission, "audio_file", None) or getattr(
            submission, "image_file", None
        )
        if file_field:
            try:
                size_bytes = getattr(file_field, "size", None)
            except (OSError, ValueError):
                size_bytes = None
    source_id = getattr(submission, "source_digital_text_id", None)
    base_metadata = {
        "modality": str(modality),
        "submission_id": str(submission.pk),
        "size_bytes": size_bytes,
        "mime": mime,
        "character_length": submission.character_length,
        "source_text_id": str(source_id) if source_id else None,
    }
    audit.log(
        "donation.uploaded",
        request=request,
        target=submission,
        metadata=base_metadata,
    )
    audit.log(
        "donation.created",
        request=request,
        target=submission,
        metadata={
            "modality": str(modality),
            "submission_id": str(submission.pk),
            "source_text_id": str(source_id) if source_id else None,
        },
    )


def _audit_is_digital_override(*, request, submission, modality, serializer):
    """If the server probe overrode the donor's is_digital assertion,
    record a `donation.is_digital_corrected` audit event so we have a
    feedback signal on donor accuracy and a queryable record per row."""
    override_info = getattr(serializer, "_is_digital_override_info", None)
    if not override_info:
        return
    audit.log(
        "donation.is_digital_corrected",
        request=request,
        target=submission,
        metadata={
            "modality": str(modality),
            "submission_id": str(submission.pk),
            "donor_value": override_info["donor"],
            "server_value": override_info["server"],
        },
    )


class HandWrittenSubmissionListView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [
        HandwritingUploadAnonymousThrottle,
        HandwritingUploadAuthenticatedThrottle,
    ]

    def post(self, request):
        # Anonymous daily cap (audio+handwriting+raw-text shared). No-op for
        # authenticated donors.
        blocked = anon_donation_block(request)
        if blocked is not None:
            return blocked
        # context={"request": request} is required for the per-donor / per-text
        # duplicate-submission guard inside the serializer (#85).
        serializer = HandwrittenSubmissionSerializer(
            data=request.data, context={"request": request}
        )
        if serializer.is_valid():
            owner = request.user if request.user.is_authenticated else None
            client_ip = get_client_ip(request)
            owner_ip_hash = hash_client_ip(client_ip) if client_ip else None
            with transaction.atomic():
                submission = serializer.save(
                    owner=owner,
                    owner_ip_hash=owner_ip_hash,
                    source_text_file_page_count=getattr(
                        serializer, "_source_text_file_page_count", None
                    ),
                )
                # Credit points immediately on submit (PENDING); an admin
                # reject later revokes them. No-op for anonymous donors.
                sync_handwritten_submission_points(submission)
            _audit_submission_created(
                request=request,
                submission=submission,
                modality=DonationModality.HANDWRITTEN,
                serializer=serializer,
            )
            _audit_is_digital_override(
                request=request,
                submission=submission,
                modality=DonationModality.HANDWRITTEN,
                serializer=serializer,
            )
            response = Response(serializer.data, status=status.HTTP_201_CREATED)
            if owner is None:
                set_anon_donation_cookie(request, response)
            return response
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class AudioSubmissionListView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [
        AudioUploadAnonymousThrottle,
        AudioUploadAuthenticatedThrottle,
    ]

    def post(self, request):
        # Anonymous daily cap (audio+handwriting+raw-text shared). No-op for
        # authenticated donors.
        blocked = anon_donation_block(request)
        if blocked is not None:
            return blocked
        # context={"request": request} is required for the per-donor / per-text
        # duplicate-submission guard inside the serializer (#85).
        serializer = AudioSubmissionSerializer(
            data=request.data, context={"request": request}
        )
        if serializer.is_valid():
            owner = request.user if request.user.is_authenticated else None
            client_ip = get_client_ip(request)
            owner_ip_hash = hash_client_ip(client_ip) if client_ip else None
            with transaction.atomic():
                submission = serializer.save(
                    owner=owner,
                    owner_ip_hash=owner_ip_hash,
                    source_text_file_page_count=getattr(
                        serializer, "_source_text_file_page_count", None
                    ),
                )
                # Credit points immediately on submit (PENDING); an admin
                # reject later revokes them. No-op for anonymous donors.
                sync_audio_submission_points(submission)
            _audit_submission_created(
                request=request,
                submission=submission,
                modality=DonationModality.AUDIO,
                serializer=serializer,
            )
            _audit_is_digital_override(
                request=request,
                submission=submission,
                modality=DonationModality.AUDIO,
                serializer=serializer,
            )
            response = Response(serializer.data, status=status.HTTP_201_CREATED)
            if owner is None:
                set_anon_donation_cookie(request, response)
            return response
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class AvailableTextAdminListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        available_texts = AvailableText.objects.all()
        serializer = AvailableTextAdminSerializer(available_texts, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = AvailableTextAdminSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class HandwrittenSubmissionAdminListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        handwritten_submissions = HandwrittenSubmission.objects.all()
        serializer = HandwrittenSubmissionAdminSerializer(
            handwritten_submissions, many=True
        )
        return Response(serializer.data, status=status.HTTP_200_OK)


class AudioSubmissionAdminListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        audio_submissions = AudioSubmission.objects.all()
        serializer = AudioSubmissionAdminSerializer(audio_submissions, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class AvailableTextDetailView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [
        TextReservationAnonymousThrottle,
        TextReservationAuthenticatedThrottle,
    ]

    def get(self, request):
        # Reservations are unplugged - texts are no longer locked or retired
        # so the endpoint is a cheap "give me a random source text" read.
        # `modality` query-param is accepted (FE still sends it) but ignored
        # by the picker; reserved for future load-balancing.
        modality = request.query_params.get("modality")
        try:
            available_text = AvailableText.objects.pick_random(modality=modality)
        except NoAvailableTextError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        serializer = AvailableTextSerializer(available_text)
        return Response(serializer.data, status=status.HTTP_200_OK)


class AvailableTextAdminDetailView(APIView):
    permission_classes = [IsAdminUser]

    def get_object(self, key):
        try:
            return AvailableText.objects.get(pk=key)
        except AvailableText.DoesNotExist:
            return None

    def get(self, request, key):
        available_text = self.get_object(key)
        if available_text is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = AvailableTextAdminSerializer(available_text)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, key):
        available_text = self.get_object(key)
        if available_text is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = AvailableTextAdminSerializer(available_text, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, key):
        available_text = self.get_object(key)
        if available_text is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        available_text.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class HandwrittenSubmissionAdminDetailView(APIView):
    permission_classes = [IsAdminUser]

    def get_object(self, key):
        try:
            return HandwrittenSubmission.objects.get(pk=key)
        except HandwrittenSubmission.DoesNotExist:
            return None

    def get(self, request, key):
        handwritten_submission = self.get_object(key)
        if handwritten_submission is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = HandwrittenSubmissionAdminSerializer(handwritten_submission)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, key):
        handwritten_submission = self.get_object(key)
        if handwritten_submission is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        previous_status = handwritten_submission.status
        serializer = HandwrittenSubmissionAdminSerializer(
            handwritten_submission, data=request.data
        )
        if serializer.is_valid():
            with transaction.atomic():
                previous_owner_id = handwritten_submission.owner_id
                serializer.save()
                sync_handwritten_submission_points(
                    handwritten_submission,
                    previous_owner_id=previous_owner_id,
                )
            if handwritten_submission.status != previous_status:
                audit.log(
                    "donation.status_changed",
                    request=request,
                    target=handwritten_submission,
                    metadata={
                        "modality": str(DonationModality.HANDWRITTEN),
                        "from": previous_status,
                        "to": handwritten_submission.status,
                        "submission_id": str(handwritten_submission.pk),
                    },
                )
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, key):
        handwritten_submission = self.get_object(key)
        if handwritten_submission is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        deleted_pk = str(handwritten_submission.pk)
        handwritten_submission.delete()
        audit.log(
            "donation.deleted",
            request=request,
            target={
                "type": "donations.handwrittensubmission",
                "id": deleted_pk,
                "repr": f"HandwrittenSubmission({deleted_pk})",
            },
            metadata={"modality": str(DonationModality.HANDWRITTEN)},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AudioSubmissionAdminDetailView(APIView):
    permission_classes = [IsAdminUser]

    def get_object(self, key):
        try:
            return AudioSubmission.objects.get(pk=key)
        except AudioSubmission.DoesNotExist:
            return None

    def get(self, request, key):
        audio_submission = self.get_object(key)
        if audio_submission is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = AudioSubmissionAdminSerializer(audio_submission)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, key):
        audio_submission = self.get_object(key)
        if audio_submission is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        previous_status = audio_submission.status
        serializer = AudioSubmissionAdminSerializer(audio_submission, data=request.data)
        if serializer.is_valid():
            with transaction.atomic():
                previous_owner_id = audio_submission.owner_id
                serializer.save()
                sync_audio_submission_points(
                    audio_submission,
                    previous_owner_id=previous_owner_id,
                )
            if audio_submission.status != previous_status:
                audit.log(
                    "donation.status_changed",
                    request=request,
                    target=audio_submission,
                    metadata={
                        "modality": str(DonationModality.AUDIO),
                        "from": previous_status,
                        "to": audio_submission.status,
                        "submission_id": str(audio_submission.pk),
                    },
                )
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, key):
        audio_submission = self.get_object(key)
        if audio_submission is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        deleted_pk = str(audio_submission.pk)
        audio_submission.delete()
        audit.log(
            "donation.deleted",
            request=request,
            target={
                "type": "donations.audiosubmission",
                "id": deleted_pk,
                "repr": f"AudioSubmission({deleted_pk})",
            },
            metadata={"modality": str(DonationModality.AUDIO)},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class LeaderboardView(APIView):
    permission_classes = [AllowAny]

    # #86: hard cap on rows returned. The previous shape (all users in
    # one shot) was an unbounded bandwidth amplifier - a single cheap
    # request returned the entire User table, growing linearly with
    # signups. Top 20 is enough for the rankings UI; the authenticated
    # viewer's own row is appended separately (see below) so a user
    # outside the top 20 still sees their position.
    LIMIT = 20

    # Keep the public set of metrics in one place so the order_field
    # lookup and the "metric field on user" mapping can't drift.
    _METRIC_TO_FIELD = {
        "total": "total_points",
        "audio": "audio_points",
        "handwritten": "handwritten_points",
        "ocr": "ocr_points",
        "scanned_text": "scanned_text_points",
        "raw_text": "raw_text_points",
    }

    def get(self, request):
        metric = str(request.query_params.get("metric", "total")).strip().lower()
        if metric not in self._METRIC_TO_FIELD:
            metric = "total"
        period = str(request.query_params.get("period", "all")).strip().lower()
        if period in WINDOW_PERIODS:
            return self._windowed(request, metric, period)

        metric_field = self._METRIC_TO_FIELD[metric]
        order_field = f"-{metric_field}"

        # is_active=True so disabled / suspended accounts don't appear
        # in the public ranking (audit recommendation; matches the spirit
        # of #17 keeping disabled users out of every other surface).
        base_qs = User.objects.filter(is_active=True).order_by(
            order_field, "-total_points", "username"
        )
        top_users = list(base_qs[: self.LIMIT])
        top_ids = {u.id for u in top_users}
        top = [
            {
                **UserLeaderboardSerializer(u, context={"request": request}).data,
                # Explicit per-(metric, period) value so the FE reads one field
                # for every period (windowed rows carry the windowed sum here).
                "points": int(getattr(u, metric_field, 0) or 0),
                "rank": idx + 1,
            }
            for idx, u in enumerate(top_users)
        ]

        # Append the viewer's own row IF they're authenticated, active,
        # and not already in the top slice. Rank is "count of users with
        # strictly more points on this metric, +1" - accurate up to ties
        # on the metric field (we don't apply the full tie-breaker chain
        # the ranking sort uses; close enough for "your position" UX).
        viewer = None
        viewer_user = request.user
        if (
            viewer_user.is_authenticated
            and viewer_user.is_active
            and viewer_user.id not in top_ids
        ):
            viewer_metric_value = getattr(viewer_user, metric_field, 0) or 0
            higher_count = (
                User.objects.filter(is_active=True)
                .filter(**{f"{metric_field}__gt": viewer_metric_value})
                .count()
            )
            viewer = {
                **UserLeaderboardSerializer(viewer_user, context={"request": request}).data,
                "points": int(viewer_metric_value),
                "rank": higher_count + 1,
            }

        return Response(
            {
                "top": top,
                "viewer": viewer,
                "metric": metric,
                "period": "all",
                "limit": self.LIMIT,
            },
            status=status.HTTP_200_OK,
        )

    def _windowed(self, request, metric, period):
        """Rank donors by points earned in a rolling window (today/week/month),
        summed live from submission rows (see leaderboard_windows)."""
        agg = points_by_user(metric, period)  # {user_id: points}
        active_ids = set(
            User.objects.filter(is_active=True, id__in=list(agg.keys())).values_list(
                "id", flat=True
            )
        )
        ranked = sorted(
            ((uid, pts) for uid, pts in agg.items() if uid in active_ids),
            key=lambda x: (-x[1], str(x[0])),
        )
        top_slice = ranked[: self.LIMIT]
        users_by_id = {
            u.id: u
            for u in User.objects.filter(id__in=[uid for uid, _ in top_slice])
        }
        top = []
        for idx, (uid, pts) in enumerate(top_slice):
            u = users_by_id.get(uid)
            if u is None:
                continue
            top.append(
                {
                    **UserLeaderboardSerializer(u, context={"request": request}).data,
                    "points": int(pts),
                    "rank": idx + 1,
                }
            )

        viewer = None
        vu = request.user
        if vu.is_authenticated and vu.is_active and not any(
            uid == vu.id for uid, _ in top_slice
        ):
            vpts = int(agg.get(vu.id, 0) or 0)
            rank = sum(1 for _, p in ranked if p > vpts) + 1
            viewer = {
                **UserLeaderboardSerializer(vu, context={"request": request}).data,
                "points": vpts,
                "rank": rank,
            }

        return Response(
            {"top": top, "viewer": viewer, "metric": metric, "period": period,
             "limit": self.LIMIT},
            status=status.HTTP_200_OK,
        )


class HomeStatsView(APIView):
    """Public counters shown on the landing-page stats grid.

    Each tier is `settings.HOME_STATS_*_BASELINE + live count`. Counters reflect
    ALL donations the moment they're made - they do NOT wait on admin/community
    acceptance - so a fresh donation moves the numbers immediately. Rejected
    submissions are the only thing excluded (they're not real contributions and
    would let spam inflate a public figure):
    - contributors          - every registered User (no email-confirmed
                              filter - registration is the bar).
    - digitized_pages       - sum of OCR page_count (any status) PLUS the
                              page_count of non-rejected raw-text donation
                              files (PDFs exact, .docx estimated, images = 1).
                              Both are real donated pages of text.
    - documents             - count of donated documents: OCR jobs +
                              raw-text donations.
    - audio_recordings      - audio submissions that aren't rejected
                              (pending + accepted both count).
    - words_read            - words read aloud across those same
                              non-rejected audio submissions, via the
                              word counter behind audio points
                              (count_words_from_text).
    """

    permission_classes = [AllowAny]

    def get(self, request):
        # Everything except rejected: a donation counts the moment it lands,
        # without waiting on review (rejected content is the only exclusion).
        audio_qs = AudioSubmission.objects.exclude(status=SubmissionStatus.REJECTED)
        audio_recordings = audio_qs.count()
        ocr_pages = OCRSubmission.objects.aggregate(t=Sum("page_count"))["t"] or 0
        # Raw-text donations carry a per-file page_count too - count those pages
        # the same way (non-rejected only, mirroring the audio rule above).
        raw_text_pages = (
            RawTextDonationFile.objects.exclude(status=SubmissionStatus.REJECTED)
            .aggregate(t=Sum("page_count"))["t"]
            or 0
        )
        ocr_documents = OCRSubmission.objects.count()
        raw_text_documents = RawTextDonation.objects.count()
        user_count = User.objects.count()
        # Sum words over those audio donations' read text. Small N today; if this
        # surface gets hot, cache the response (counts move slowly).
        words_read = sum(
            count_words_from_text(text)
            for text in audio_qs.values_list("digital_text", flat=True)
        )

        return Response(
            {
                "contributors": (
                    settings.HOME_STATS_CONTRIBUTORS_BASELINE + user_count
                ),
                "digitized_pages": (
                    settings.HOME_STATS_DIGITIZED_PAGES_BASELINE
                    + ocr_pages
                    + raw_text_pages
                ),
                "documents": (
                    settings.HOME_STATS_DOCUMENTS_BASELINE
                    + ocr_documents
                    + raw_text_documents
                ),
                "audio_recordings": (
                    settings.HOME_STATS_AUDIO_BASELINE + audio_recordings
                ),
                "words_read": (
                    settings.HOME_STATS_WORDS_BASELINE + words_read
                ),
            },
            status=status.HTTP_200_OK,
        )


# Owner-gated media streamers - used by the /profile details overlay.
# Audio + handwriting were the two modalities still without a gated
# download path; OCR + raw-text already had theirs. /media/ is 404'd
# publicly so the FE can't `<audio src=...>` or `<img src=...>` the
# stored files directly.


class OwnerAudioSubmissionFileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, key):
        try:
            submission = AudioSubmission.objects.get(pk=key)
        except AudioSubmission.DoesNotExist:
            return Response(
                {"error": "Not found."}, status=status.HTTP_404_NOT_FOUND
            )
        if not (
            request.user.is_staff
            or submission.owner_id == request.user.id
        ):
            return Response(
                {"error": "Forbidden."}, status=status.HTTP_403_FORBIDDEN
            )
        if not submission.audio_file:
            return Response(
                {"error": "Audio file missing."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return serve_protected_media(submission.audio_file.path)


class OwnerHandwrittenSubmissionImageView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, key, image_id):
        try:
            submission = HandwrittenSubmission.objects.get(pk=key)
        except HandwrittenSubmission.DoesNotExist:
            return Response(
                {"error": "Not found."}, status=status.HTTP_404_NOT_FOUND
            )
        if not (
            request.user.is_staff
            or submission.owner_id == request.user.id
        ):
            return Response(
                {"error": "Forbidden."}, status=status.HTTP_403_FORBIDDEN
            )
        try:
            image = submission.images.get(pk=image_id)
        except HandwrittenSubmissionImage.DoesNotExist:
            return Response(
                {"error": "Not found."}, status=status.HTTP_404_NOT_FOUND
            )
        if not image.image_file:
            return Response(
                {"error": "Image file missing."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return serve_protected_media(image.image_file.path)
