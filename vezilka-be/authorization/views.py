from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import status
from rest_framework.permissions import (
    AllowAny,
    BasePermission,
    IsAdminUser,
    IsAuthenticated,
)
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

import audit

from .models import SocialAccount
from .utils import (
    BRANCH_AUTO_LINKED_BY_EMAIL,
    BRANCH_CREATED_NEW_USER,
    OAuthEmailUnverifiedError,
    resolve_or_create_user_from_oauth,
    verify_facebook_access_token,
    verify_google_id_token,
)
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.throttling import UserRateThrottle

from django.core.files.base import ContentFile

from .serializers import (
    ChangePasswordSerializer,
    EmailConfirmationResendSerializer,
    EmailConfirmSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    SetEmailSerializer,
    SetMunicipalitySerializer,
    SetPasswordSerializer,
    UserAdminSerializer,
    UserRegistrationSerializer,
    UserSerializer,
    avatar_url_for,
)
from .recaptcha import RecaptchaRequired
from .tasks import send_authorization_email_task, send_email_confirmation_task
from .throttles import (
    EmailConfirmThrottle,
    EmailConfirmationResendThrottle,
    LoginThrottle,
    LogoutThrottle,
    PasswordResetConfirmThrottle,
    PasswordResetRequestThrottle,
    RegistrationThrottle,
    TokenRefreshThrottle,
)

User = get_user_model()


PASSWORD_RESET_REQUEST_SUCCESS = (
    "Ако постои сметка со таа е-пошта, испративме линк за ресетирање на лозинката."
)
PASSWORD_RESET_CONFIRM_INVALID = "Линкот е невалиден или истечен."
EMAIL_CONFIRM_INVALID = "Линкот за потврда е невалиден или истечен."
EMAIL_CONFIRMATION_RESEND_SUCCESS = (
    "Ако постои сметка со таа е-пошта што чека потврда, "
    "повторно го испративме линкот за потврда."
)
LOGIN_EMAIL_NOT_CONFIRMED_DETAIL = (
    "Потврдете ја вашата е-пошта пред да се најавите."
)
LOGIN_ACCOUNT_DISABLED_DETAIL = (
    "Сметката е оневозможена. Контактирајте поддршка."
)


def _build_tokenized_url(base_url: str | None, uid: str, token: str) -> str | None:
    if not base_url:
        return None
    parsed = urlparse(base_url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.update({"uid": uid, "token": token})
    return urlunparse(parsed._replace(query=urlencode(query)))


def build_password_reset_url(uid: str, token: str) -> str | None:
    return _build_tokenized_url(settings.FRONTEND_PASSWORD_RESET_URL, uid, token)


def build_email_confirm_url(uid: str, token: str) -> str | None:
    return _build_tokenized_url(settings.FRONTEND_EMAIL_CONFIRM_URL, uid, token)


def set_refresh_token_cookie(response: Response, refresh_token) -> None:
    # #77 - cookie path is left at the browser default (`/`) on purpose.
    # Narrowing to `/api/` reduces refresh-token exfil surface (Cookie
    # header doesn't ride along on /admin/, /static/, /media/, /), but
    # also stops the browser from sending the cookie to the Next.js
    # middleware that runs on /profile, /complete-signup, /login,
    # /register (see vezilka-fe/proxy.js) - that gate is a presence-only
    # check used to keep unauthenticated visitors out of the protected
    # shell pre-AuthContext-refresh. Narrowing would force every page
    # load there to redirect to /login and back, breaking the UX.
    # Re-evaluate if/when proxy.js learns to read a companion presence
    # cookie or the route-gate moves entirely to the component layer.
    response.set_cookie(
        key=settings.REFRESH_TOKEN_COOKIE_NAME,
        value=str(refresh_token),
        httponly=settings.REFRESH_TOKEN_COOKIE_HTTPONLY,
        secure=settings.REFRESH_TOKEN_COOKIE_SECURE,
        samesite=settings.REFRESH_TOKEN_COOKIE_SAMESITE,
        max_age=settings.REFRESH_TOKEN_COOKIE_MAX_AGE,
    )


def delete_refresh_token_cookie(response: Response) -> None:
    response.delete_cookie(
        settings.REFRESH_TOKEN_COOKIE_NAME,
        samesite=settings.REFRESH_TOKEN_COOKIE_SAMESITE,
    )


def _blacklist_all_refresh_tokens_for_user(user) -> None:
    """Invalidate every outstanding refresh token issued for ``user``.

    Called when the user's password is reset so that any session an attacker
    may already hold is killed alongside the credential change.
    """
    for outstanding in OutstandingToken.objects.filter(user=user):
        try:
            RefreshToken(outstanding.token).blacklist()
        except TokenError:
            # Already blacklisted or otherwise invalid - fine to skip.
            continue


def _enqueue_confirmation_email(user) -> None:
    """Build the confirmation URL and enqueue the email after the request commits."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    confirm_url = build_email_confirm_url(uid, token)
    if not confirm_url:
        return

    def _enqueue():
        send_email_confirmation_task.delay(
            to_email=user.email,
            confirm_url=confirm_url,
            first_name=user.first_name or "",
        )

    transaction.on_commit(_enqueue)


def _issue_tokens_response(user, *, status_code: int = status.HTTP_200_OK) -> Response:
    refresh = RefreshToken.for_user(user)
    user_data = UserSerializer(user).data
    response = Response(
        {"user": user_data, "access": str(refresh.access_token)},
        status=status_code,
    )
    set_refresh_token_cookie(response, refresh)
    return response


class UserRegistrationListView(APIView):
    permission_classes = [AllowAny, RecaptchaRequired]
    throttle_classes = [RegistrationThrottle]

    def post(self, request):
        serializer = UserRegistrationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        email = serializer.validated_data["email"]
        normalized_email = User.objects.normalize_email(email)
        existing = User.objects.filter(email__iexact=normalized_email).first()

        if existing is None:
            # New email - usual flow: create the (inactive) user and send the
            # confirmation link.
            user = serializer.save()
            _enqueue_confirmation_email(user)
            audit.log(
                "auth.user.created",
                actor=user,
                target=user,
                request=request,
                metadata={"via": "password"},
            )
            # Append-only proof of acceptance: who, when (audit row), from which
            # IP (audit captures it), and which document versions they saw.
            audit.log(
                "auth.user.terms_accepted",
                actor=user,
                target=user,
                request=request,
                metadata={
                    "terms_version": user.terms_version,
                    "privacy_version": user.privacy_version,
                },
            )
        elif existing.is_active and existing.email_confirmed_at is not None:
            # Email is already registered and the account is active - dispatch
            # a password-reset link so a legitimate returning user gets a
            # recovery path. Response shape is identical to the new-email
            # case so the wire stays indistinguishable.
            uid = urlsafe_base64_encode(force_bytes(existing.pk))
            token = default_token_generator.make_token(existing)
            reset_url = build_password_reset_url(uid, token)
            if reset_url:
                # #81 - defer the dispatch + audit log to after the
                # request's implicit transaction commits, mirroring
                # `_enqueue_confirmation_email`. Pre-#81 this branch fired
                # `.delay()` and `audit.log()` inline; an exception later
                # in the view would still leave the email queued and an
                # audit row for a request that never returned 2xx.
                def _enqueue_reset_and_audit(
                    *,
                    email=existing.email,
                    first_name=existing.first_name,
                    reset_url=reset_url,
                    uid=uid,
                    token=token,
                    existing=existing,
                ):
                    send_authorization_email_task.delay(
                        to_email=email,
                        subject_template="authorization/emails/password_reset_subject.txt",
                        body_template="authorization/emails/password_reset_body.txt",
                        context={
                            "first_name": first_name,
                            "reset_url": reset_url,
                            "uid": uid,
                            "token": token,
                        },
                    )
                    audit.log(
                        "auth.user.registration.duplicate_email",
                        actor=existing,
                        target=existing,
                        request=request,
                        metadata={"action": "password_reset_dispatched"},
                    )

                transaction.on_commit(_enqueue_reset_and_audit)
            else:
                # No reset URL configured (FRONTEND_PASSWORD_RESET_URL
                # unset) - still record that the duplicate-email path was
                # taken so the audit log shows the registration attempt.
                audit.log(
                    "auth.user.registration.duplicate_email",
                    actor=existing,
                    target=existing,
                    request=request,
                    metadata={"action": "password_reset_dispatched"},
                )
        else:
            # Registered but unconfirmed (or deactivated) - resend the
            # confirmation link so the legitimate user can complete sign-up.
            _enqueue_confirmation_email(existing)
            audit.log(
                "auth.user.registration.duplicate_email",
                actor=existing,
                target=existing,
                request=request,
                metadata={"action": "confirmation_resent"},
            )

        return Response(
            {
                "status": "pending_confirmation",
                "email": email,
            },
            status=status.HTTP_201_CREATED,
        )


class GoogleAuthView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    def post(self, request):
        # Refuse if a session already exists. The anon endpoint is for users
        # signing in *fresh*; an authenticated client calling this with a
        # different Google account would otherwise be silently swapped onto
        # whatever user that Google account resolves to. The Connect-from-
        # /profile path is at /api/auth/social-accounts/google/ (PR3).
        if request.user.is_authenticated:
            return Response(
                {
                    "detail": "Already signed in. Connect Google from your profile.",
                    "code": "already_authenticated",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        id_token_raw = request.data.get("id_token") or request.data.get("credential")
        if not id_token_raw or not isinstance(id_token_raw, str):
            return Response(
                {"detail": "Missing or invalid id_token (or credential)."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        id_token_raw = id_token_raw.strip()
        if not id_token_raw:
            return Response(
                {"detail": "id_token (or credential) cannot be empty."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            id_info = verify_google_id_token(id_token_raw)
        except ValueError as e:
            return Response(
                {"detail": str(e) or "Invalid Google token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # #74 - anti-replay nonce check. The FE generates a fresh
        # `crypto.getRandomValues`-derived nonce per login attempt,
        # passes it to Google Identity Services at init (which embeds
        # it in the issued ID token), and re-sends it in the POST
        # body. We compare the value Google echoed back inside the
        # signed token (id_info["nonce"]) against the FE-supplied
        # body nonce. Mismatch → reject as a likely replay (an
        # attacker who captured the id_token from elsewhere - server
        # log, leaked telemetry, browser dev-tools snapshot -
        # wouldn't have the matching body nonce).
        #
        # Transitional: when BOTH are None we accept (old FE bundles
        # cached in browsers, plus the existing test surface that
        # doesn't mock a nonce claim). Once the new FE has rolled out
        # fully, every fresh token will carry a non-None nonce so
        # this branch becomes self-tightening - a no-body-nonce
        # replay of any post-#74 token will fail the equality check.
        token_nonce = id_info.get("nonce")
        body_nonce = request.data.get("nonce")
        if (token_nonce or "") != (body_nonce or ""):
            return Response(
                {
                    "detail": "Nonce mismatch - possible token replay.",
                    "code": "nonce_mismatch",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = id_info.get("email")
        if not email:
            # Google ID tokens always include an email when the openid+email
            # scopes are granted. If we somehow received one without, treat
            # it as a malformed token rather than silently creating a
            # zombie-email account.
            return Response(
                {"detail": "Google ID token has no email.", "code": "no_email_at_idp"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Prefer given_name/family_name; fall back to splitting display name.
        first_name = id_info.get("given_name") or ""
        last_name = id_info.get("family_name") or ""
        if not first_name and not last_name and id_info.get("name"):
            parts = id_info["name"].strip().split(None, 1)
            first_name = parts[0] if parts else ""
            last_name = parts[1] if len(parts) > 1 else ""

        try:
            user, _social, branch = resolve_or_create_user_from_oauth(
                provider=SocialAccount.Provider.GOOGLE,
                provider_uid=str(id_info["sub"]),
                email=email,
                email_verified=bool(id_info.get("email_verified", False)),
                first_name=first_name,
                last_name=last_name,
            )
        except OAuthEmailUnverifiedError:
            return Response(
                {
                    "detail": (
                        "Google has not verified this email. Please log in "
                        "with your password and link Google from your profile."
                    ),
                    "code": "email_not_verified_at_idp",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user_was_created = branch == BRANCH_CREATED_NEW_USER
        social_was_just_created = branch in (
            BRANCH_CREATED_NEW_USER,
            BRANCH_AUTO_LINKED_BY_EMAIL,
        )

        if user_was_created:
            audit.log(
                "auth.user.created",
                actor=user,
                target=user,
                request=request,
                metadata={"via": "google"},
            )
        elif social_was_just_created:
            # Auto-link branch: existing Vezilka user, new Google identity
            # linked to it. Distinct from `auth.social_account.linked`
            # events emitted by the user-initiated link endpoint (PR3) via
            # the metadata.via tag.
            audit.log(
                "auth.social_account.linked",
                actor=user,
                target=user,
                request=request,
                metadata={"provider": "google", "via": "signin_auto_link"},
            )

        audit.log(
            "auth.user.login.success",
            actor=user,
            request=request,
            metadata={"via": "google"},
        )
        return _issue_tokens_response(
            user,
            status_code=(
                status.HTTP_201_CREATED if user_was_created else status.HTTP_200_OK
            ),
        )


class EmailConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [EmailConfirmThrottle]

    def post(self, request):
        serializer = EmailConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        uid = serializer.validated_data["uid"]
        token = serializer.validated_data["token"]

        try:
            user_pk = force_str(urlsafe_base64_decode(uid))
            user = User.objects.get(pk=user_pk)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return Response(
                {"detail": EMAIL_CONFIRM_INVALID, "code": "invalid_or_expired_token"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # SECURITY (#68): token check MUST run before the idempotent branch.
        # `uid` is a base64-encoded UUID - public, leaks via leaderboard,
        # profile API, audit events, OCR endpoints. Without this guard, any
        # request carrying a known UUID + any token returns a fresh JWT pair
        # for already-confirmed users → single-request account takeover.
        # Real "already confirmed" re-clicks still arrive with the same
        # valid registration-time token, so the idempotent UX below is
        # preserved (until last_login rotates the hash, at which point the
        # user is logged in elsewhere anyway).
        if not default_token_generator.check_token(user, token):
            audit.log(
                "auth.user.activated",
                actor=user,
                target=user,
                request=request,
                success=False,
                error="invalid_or_expired_token",
            )
            return Response(
                {"detail": EMAIL_CONFIRM_INVALID, "code": "invalid_or_expired_token"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # SECURITY (#71): refuse to silently re-activate an admin-disabled
        # account. Django's default token generator hashes (pk, password,
        # last_login, timestamp, email) - is_active is NOT in there, so
        # an admin `is_active=False` action does not rotate outstanding
        # confirmation tokens. If the user was ever confirmed AND is
        # currently inactive, that flag was set by admin intervention
        # (the pre-confirmation natural state is email_confirmed_at=None);
        # surface "contact support" instead of resurrecting the account.
        if user.email_confirmed_at is not None and not user.is_active:
            audit.log(
                "auth.user.activated",
                actor=user,
                target=user,
                request=request,
                success=False,
                error="account_disabled",
            )
            return Response(
                {
                    "detail": LOGIN_ACCOUNT_DISABLED_DETAIL,
                    "code": "account_disabled",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # Idempotent: if already confirmed, just issue tokens and let them in.
        if user.email_confirmed_at is not None and user.is_active:
            audit.log(
                "auth.user.login.success",
                actor=user,
                request=request,
                metadata={"via": "email_confirm_link"},
            )
            return _issue_tokens_response(user)

        User.objects.filter(pk=user.pk).update(
            is_active=True, email_confirmed_at=timezone.now()
        )
        user.refresh_from_db()
        audit.log(
            "auth.user.activated",
            actor=user,
            target=user,
            request=request,
        )
        return _issue_tokens_response(user)


class ResendConfirmationView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [EmailConfirmationResendThrottle]

    def post(self, request):
        serializer = EmailConfirmationResendSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        email = serializer.validated_data["email"]
        normalized_email = User.objects.normalize_email(email)
        user = User.objects.filter(email__iexact=normalized_email).first()

        if user and user.email_confirmed_at is None:
            cache_key = f"resend-confirm:{normalized_email.lower()}"
            cooldown = settings.EMAIL_CONFIRMATION_RESEND_COOLDOWN_SECONDS
            if cache.add(cache_key, "1", timeout=cooldown):
                _enqueue_confirmation_email(user)

        # Always return the same response to avoid leaking which addresses
        # exist or are pending.
        return Response(
            {"detail": EMAIL_CONFIRMATION_RESEND_SUCCESS},
            status=status.HTTP_200_OK,
        )


class UserListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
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

        # Re-fetch with prefetch so the nested social_accounts field in
        # UserSerializer doesn't trigger a per-row query.
        user_with_socials = (
            User.objects.prefetch_related("social_accounts")
            .get(pk=request.user.pk)
        )
        user = UserSerializer(user_with_socials, context={"request": request})
        audio_submissions = AudioSubmission.objects.filter(owner=request.user)
        # #83 - partial= controls validation behaviour on deserialisation;
        # it's a no-op for many=True read-only serialisation. The
        # handwritten / OCR serializers below don't pass it either -
        # consistency.
        audio_serializer = AudioSubmissionSerializer(audio_submissions, many=True)
        # Prefetch related images - HandwrittenSubmissionSerializer's
        # to_representation does `instance.images.all()` per row, which
        # without this fires one extra query per submission in the list.
        handwritten_submissions = HandwrittenSubmission.objects.filter(
            owner=request.user
        ).prefetch_related("images")
        handwritten_serializer = HandwrittenSubmissionSerializer(
            handwritten_submissions, many=True
        )
        # Defer the multi-MB OCR JSON/image columns the profile serializer
        # never outputs - a naive SELECT * fetches + JSON-decodes them per row
        # (same fix as groups.GroupDonationsView).
        ocr_submissions = (
            OCRSubmission.objects.filter(owner=request.user)
            .defer("initial_ocr_json", "latest_ocr_json", "preprocessed_images")
            .order_by("-created_at")
        )
        ocr_serializer = OCRSubmissionProfileSerializer(ocr_submissions, many=True)
        raw_text_donations = (
            RawTextDonation.objects.filter(owner=request.user)
            .prefetch_related("files")
            .order_by("-created_at")
        )
        raw_text_serializer = RawTextDonationProfileSerializer(
            raw_text_donations, many=True
        )
        scanned_checks = (
            ScannedTextCheck.objects.filter(owner=request.user)
            .select_related("document")
            .defer(
                "latest_ocr_json",
                "document__initial_ocr_json",
                "document__preprocessed_images",
            )
            .order_by("-claimed_at")
        )
        scanned_checks_serializer = ScannedTextCheckProfileSerializer(
            scanned_checks, many=True
        )
        return Response(
            {
                "user": user.data,
                "audio": audio_serializer.data,
                "handwritten": handwritten_serializer.data,
                "ocr": ocr_serializer.data,
                "raw_text": raw_text_serializer.data,
                "scanned_checks": scanned_checks_serializer.data,
            },
            status=status.HTTP_200_OK,
        )


class UserDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, key):
        try:
            # Prefetch social_accounts so the nested serializer field doesn't
            # add a per-row query.
            return (
                User.objects.prefetch_related("social_accounts").get(pk=key)
            )
        except User.DoesNotExist:
            return None

    def get(self, request, key):
        # #79 - collapse "user does not exist" and "user exists but is not
        # yours" into a single 404. The previous 404/403 split let any
        # authenticated caller distinguish a real UUID from a fabricated
        # one by status code. UUIDs aren't practical to brute-force so
        # impact is low, but RFC 7231 explicitly blesses 404 for the
        # "hide existence of a forbidden resource" case. Admins use the
        # /admin/users/ surface (UserAdminDetailView) which intentionally
        # keeps the oracle since the caller is already privileged.
        user = self.get_object(key)
        if user is None or user != request.user:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = UserSerializer(user, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request, key):
        user = self.get_object(key)
        if user is None or user != request.user:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = UserSerializer(
            user, data=request.data, context={"request": request}
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UserPublicProfileView(APIView):
    """``GET /api/users/by-username/<username>/public/`` - public,
    logged-out-viewable projection of a donor: avatar, username,
    points-per-modality, and the groups + organizations they belong to. All of
    this is already public via the AllowAny leaderboard. Inactive users 404
    (mirrors the leaderboard's ``is_active=True`` filter). Lookup is exact-case
    (username uniqueness is case-sensitive in the DB, so an iexact match could
    be ambiguous)."""

    permission_classes = [AllowAny]

    def get(self, request, username):
        # Local imports: keep the cross-app `groups` / `organizations`
        # dependencies and the serializer helper off the module import path
        # (avoids any cycle).
        from django.db.models import Count

        from groups.models import Group, GroupMembership
        from organizations.models import Organization, OrganizationMembership

        from .serializers import avatar_url_for

        user = User.objects.filter(username=username, is_active=True).first()
        if user is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        group_ids = GroupMembership.objects.filter(user=user).values_list(
            "group_id", flat=True
        )
        groups = (
            Group.objects.filter(id__in=group_ids)
            .annotate(member_count=Count("memberships", distinct=True))
            .order_by("-created_at")
        )

        organization_ids = OrganizationMembership.objects.filter(
            user=user
        ).values_list("organization_id", flat=True)
        organizations = (
            Organization.objects.filter(id__in=organization_ids)
            .annotate(member_count=Count("memberships", distinct=True))
            .order_by("-created_at")
        )

        return Response(
            {
                "id": str(user.id),
                "username": user.username,
                "avatar_url": avatar_url_for(user, request),
                "points": {
                    "total": int(user.total_points or 0),
                    "audio": int(user.audio_points or 0),
                    "handwritten": int(user.handwritten_points or 0),
                    "ocr": int(user.ocr_points or 0),
                    "scanned_text": int(user.scanned_text_points or 0),
                    "raw_text": int(user.raw_text_points or 0),
                    "review": int(user.review_points or 0),
                },
                "groups": [
                    {
                        "id": str(g.id),
                        "name": g.name,
                        "avatar_url": avatar_url_for(g, request),
                        "member_count": g.member_count,
                    }
                    for g in groups
                ],
                "organizations": [
                    {
                        "id": str(o.id),
                        "name": o.name,
                        "avatar_url": avatar_url_for(o, request),
                        "member_count": o.member_count,
                    }
                    for o in organizations
                ],
            },
            status=status.HTTP_200_OK,
        )


class UserContributionsView(APIView):
    """``GET /api/users/me/contributions/`` - the caller's own GitHub-style
    contribution heatmap (per-day counts for ~53 weeks + streaks)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from donations.contributions import compute_contributions

        return Response(compute_contributions(request.user), status=status.HTTP_200_OK)


class UserPublicContributionsView(APIView):
    """``GET /api/users/by-username/<username>/contributions/`` - public
    contribution heatmap for any active user. Cached per user (the 6
    aggregations are mildly expensive and the data changes slowly)."""

    permission_classes = [AllowAny]

    def get(self, request, username):
        from donations.contributions import compute_contributions

        user = User.objects.filter(username=username, is_active=True).first()
        if user is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        cache_key = f"vezilka:contrib:v1:{user.id}"
        data = cache.get(cache_key)
        if data is None:
            data = compute_contributions(user)
            cache.set(cache_key, data, timeout=300)
        return Response(data, status=status.HTTP_200_OK)


class UserAvatarView(APIView):
    """``POST /api/users/me/avatar/`` sets the caller's profile avatar from a
    multipart ``avatar`` image (JPG/PNG, ≤ AVATAR_MAX_UPLOAD_SIZE_BYTES); the
    bytes are validated and re-encoded to a normalized square JPEG before
    storage. ``DELETE`` clears it (reverts to the default icon). Avatars are
    public (shown on the leaderboard), so they're stored under the public
    avatars/ prefix rather than the gated submission-media path.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle]
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request):
        # Local import: donations imports authorization, so keep this off the
        # module import path to avoid an import cycle at app load.
        from donations.upload_limits import (
            normalize_avatar_image,
            validate_avatar_upload,
        )

        uploaded = request.FILES.get("avatar")
        validate_avatar_upload(uploaded)  # raises ValidationError → 400
        normalized = normalize_avatar_image(uploaded)

        user = request.user
        # Stable per-user path; delete the prior file first so the storage
        # backend doesn't uniquify the name and leave an orphan behind.
        if user.avatar:
            user.avatar.delete(save=False)
        user.avatar.save(f"{user.id}.jpg", ContentFile(normalized), save=True)

        audit.log(
            "auth.user.avatar_uploaded",
            actor=user,
            target=user,
            request=request,
            metadata={"size_bytes": len(normalized)},
        )
        return Response(
            {"avatar_url": avatar_url_for(user, request)},
            status=status.HTTP_200_OK,
        )

    def delete(self, request):
        user = request.user
        if user.avatar:
            user.avatar.delete(save=False)
            user.avatar = None
            user.save(update_fields=["avatar", "updated_at"])
            audit.log(
                "auth.user.avatar_removed",
                actor=user,
                target=user,
                request=request,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class IsSuperUser(BasePermission):
    """Only Django superusers pass. Distinct from IsAdminUser, which is
    satisfied by is_staff=True. Used to gate state-changing admin endpoints
    that can elevate privilege (#69)."""

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_superuser)


class UserAdminListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        users = User.objects.all()
        serializer = UserAdminSerializer(users, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class UserAdminDetailView(APIView):
    def get_permissions(self):
        # Read is OK for any staff member (ops triage). Write / delete
        # require superuser - staff promoting themselves to superuser via
        # the writable serializer was the #69 escalation path.
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [IsSuperUser()]
        return [IsAdminUser()]

    def get_object(self, key):
        try:
            return User.objects.get(pk=key)
        except User.DoesNotExist:
            return None

    def get(self, request, key):
        user = self.get_object(key)
        if user is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = UserAdminSerializer(user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, key):
        user = self.get_object(key)
        if user is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        serializer = UserAdminSerializer(
            user, data=request.data, context={"request": request}
        )
        if serializer.is_valid():
            changed_fields = sorted(serializer.validated_data.keys())
            serializer.save()
            audit.log(
                "auth.user.admin_updated",
                actor=request.user,
                target=user,
                request=request,
                metadata={"changed_fields": changed_fields},
            )
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, key):
        user = self.get_object(key)
        if user is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        deleted_email = user.email
        deleted_pk = user.pk
        user.delete()
        audit.log(
            "auth.user.deleted",
            request=request,
            target={
                "type": "authorization.user",
                "id": str(deleted_pk),
                "repr": deleted_email,
            },
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class LogoutView(APIView):
    # The view's body uses the refresh-token cookie itself to identify the
    # session, so it must accept anonymous callers (the access token may
    # already be gone client-side by the time the user clicks log out).
    # #75 - added LogoutThrottle. AllowAny stays (refresh-cookie-only
    # callers are intentional), but the IP-keyed 30/min cap stops an
    # attacker from blind-probing random cookie values to blacklist real
    # refresh tokens.
    permission_classes = [AllowAny]
    throttle_classes = [LogoutThrottle]

    def post(self, request):
        refresh_token = request.COOKIES.get(settings.REFRESH_TOKEN_COOKIE_NAME)
        if not refresh_token:
            return Response(
                {"detail": "No refresh token found."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError:
            return Response(
                {"detail": "Token is invalid or expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        audit.log("auth.user.logout", request=request)
        response = Response(
            {"detail": "Одјавата е успешна."}, status=status.HTTP_205_RESET_CONTENT
        )
        delete_refresh_token_cookie(response)
        return response


class MacedonianTokenObtainPairSerializer(TokenObtainPairSerializer):
    # Localise SimpleJWT's English default ("No active account found with the
    # given credentials"), surfaced on a wrong email/password.
    default_error_messages = {
        "no_active_account": "Невалидни податоци за најава.",
    }


class CustomTokenObtainPairView(TokenObtainPairView):
    permission_classes = [AllowAny, RecaptchaRequired]
    serializer_class = MacedonianTokenObtainPairSerializer
    throttle_classes = [LoginThrottle]

    def post(self, request, *args, **kwargs):
        # Inspect the (possibly inactive) user before SimpleJWT rejects them with
        # a generic message. This lets the frontend distinguish "wrong password"
        # from "valid credentials but email not confirmed" so it can offer the
        # resend-confirmation CTA. We only surface the friendlier error if the
        # password actually matches; otherwise we fall through to the standard
        # invalid-credentials response (no enumeration).
        email = str(request.data.get("email", "")).strip()
        password = request.data.get("password")
        attempted_user = None
        if email and password:
            normalized = User.objects.normalize_email(email)
            attempted_user = User.objects.filter(email__iexact=normalized).first()
            if attempted_user is not None and attempted_user.check_password(password):
                if attempted_user.email_confirmed_at is None:
                    audit.log(
                        "auth.user.login.failed",
                        actor=attempted_user,
                        request=request,
                        success=False,
                        error="email_not_confirmed",
                        metadata={"email_attempted": email},
                    )
                    return Response(
                        {
                            "detail": LOGIN_EMAIL_NOT_CONFIRMED_DETAIL,
                            "code": "email_not_confirmed",
                            "email": attempted_user.email,
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )
                if not attempted_user.is_active:
                    audit.log(
                        "auth.user.login.failed",
                        actor=attempted_user,
                        request=request,
                        success=False,
                        error="account_disabled",
                        metadata={"email_attempted": email},
                    )
                    return Response(
                        {
                            "detail": LOGIN_ACCOUNT_DISABLED_DETAIL,
                            "code": "account_disabled",
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )

        try:
            response = super().post(request, *args, **kwargs)
        except Exception as exc:
            # simplejwt raises ValidationError on bad credentials before
            # ever returning a Response. Audit the failure and let the
            # exception keep propagating so DRF produces the normal 401.
            audit.log(
                "auth.user.login.failed",
                actor=attempted_user,
                request=request,
                success=False,
                error="invalid_credentials",
                metadata={
                    "email_attempted": email,
                    "exception": exc.__class__.__name__,
                },
            )
            raise

        if response.status_code == 200:
            refresh_token = response.data.get("refresh")
            set_refresh_token_cookie(response, refresh_token)
            del response.data["refresh"]
            audit.log(
                "auth.user.login.success",
                actor=attempted_user,
                request=request,
                metadata={"via": "password"},
            )
        else:
            audit.log(
                "auth.user.login.failed",
                actor=attempted_user,
                request=request,
                success=False,
                error="invalid_credentials",
                metadata={
                    "email_attempted": email,
                    "status_code": response.status_code,
                },
            )
        return response


class CustomTokenRefreshView(TokenRefreshView):
    permission_classes = [AllowAny]
    throttle_classes = [TokenRefreshThrottle]

    def post(self, request, *args, **kwargs):
        refresh_token = request.COOKIES.get(settings.REFRESH_TOKEN_COOKIE_NAME)
        if not refresh_token:
            return Response(
                {"detail": "No refresh token found."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            request.data["refresh"] = refresh_token
            response = super().post(request, *args, **kwargs)
        except (TokenError, InvalidToken):
            response = Response(
                {"detail": "Token is invalid or expired."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
            delete_refresh_token_cookie(response)
            return response

        # SIMPLE_JWT.ROTATE_REFRESH_TOKENS is True, so SimpleJWT's
        # TokenRefreshView returns the NEW refresh token in `response.data`
        # AND blacklists the previous one (BLACKLIST_AFTER_ROTATION). We
        # have to lift that new token into the HttpOnly cookie ourselves
        # - and strip it from the JSON body so it never reaches JS - or
        # the browser keeps sending the now-blacklisted previous value on
        # every subsequent refresh and the user gets logged out within a
        # couple of page reloads. Same pattern CustomTokenObtainPairView
        # uses on the initial login.
        if response.status_code == 200 and "refresh" in response.data:
            new_refresh = response.data.get("refresh")
            if new_refresh:
                set_refresh_token_cookie(response, new_refresh)
            del response.data["refresh"]
        return response


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save()
        # SECURITY (#70): the whole point of "change my password" is to kill
        # any session that isn't me. Mirror PasswordResetConfirmView's
        # pattern (line 870). Without this, an attacker who already minted
        # a refresh token off the old credentials keeps it valid until
        # natural expiry (REFRESH_TOKEN_LIFETIME = 2 days) and can keep
        # minting fresh access tokens from it.
        _blacklist_all_refresh_tokens_for_user(user)
        audit.log(
            "auth.user.password_changed",
            actor=user,
            target=user,
            request=request,
        )
        response = Response(
            {"detail": "Лозинката е успешно променета."},
            status=status.HTTP_200_OK,
        )
        # The current session's refresh cookie is now blacklisted; clear it
        # so the browser stops sending it and the FE drops to the login
        # screen on the next protected call instead of bouncing through a
        # doomed refresh attempt first.
        delete_refresh_token_cookie(response)
        return response


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny, RecaptchaRequired]
    throttle_classes = [PasswordResetRequestThrottle]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        email = serializer.validated_data["email"]
        normalized_email = User.objects.normalize_email(email)
        user = User.objects.filter(
            email__iexact=normalized_email, is_active=True
        ).first()

        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            reset_url = build_password_reset_url(uid, token)

            if reset_url:
                send_authorization_email_task.delay(
                    to_email=user.email,
                    subject_template="authorization/emails/password_reset_subject.txt",
                    body_template="authorization/emails/password_reset_body.txt",
                    context={
                        "first_name": user.first_name,
                        "reset_url": reset_url,
                        "uid": uid,
                        "token": token,
                    },
                )
                audit.log(
                    "auth.user.password_reset.requested",
                    actor=user,
                    target=user,
                    request=request,
                )

        return Response(
            {"detail": PASSWORD_RESET_REQUEST_SUCCESS},
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny, RecaptchaRequired]
    throttle_classes = [PasswordResetConfirmThrottle]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        uid = serializer.validated_data["uid"]
        token = serializer.validated_data["token"]
        new_password = serializer.validated_data["new_password"]

        try:
            user_pk = force_str(urlsafe_base64_decode(uid))
            user = User.objects.get(pk=user_pk, is_active=True)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return Response(
                {"detail": PASSWORD_RESET_CONFIRM_INVALID},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not default_token_generator.check_token(user, token):
            return Response(
                {"detail": PASSWORD_RESET_CONFIRM_INVALID},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(new_password)
        user.save()
        _blacklist_all_refresh_tokens_for_user(user)
        audit.log(
            "auth.user.password_reset.completed",
            actor=user,
            target=user,
            request=request,
        )
        return Response(
            {"detail": "Лозинката е успешно ресетирана."},
            status=status.HTTP_200_OK,
        )


# =============================================================================
# Account-linking endpoints (PR3): connect a new identity provider to the
# currently-authenticated user, or disconnect an existing one. Distinct from
# the anonymous endpoints (`/api/auth/google/`, `/api/auth/facebook/` in PR4)
# which create/match users from scratch.
# =============================================================================


def _resolve_provider_choice(provider: str) -> str | None:
    """Map a URL provider segment to the SocialAccount.Provider value or
    None if unknown. Keeps URL-input handling in one place."""
    provider = (provider or "").lower()
    valid = {choice.value for choice in SocialAccount.Provider}
    return provider if provider in valid else None


def _delete_social_account_for_user(
    *, user, provider: str, request
) -> Response:
    """Shared unlink path for both Google and Facebook DELETE endpoints.

    Refuses to remove the user's last login method (no usable password AND
    no other linked provider). On success, blacklists existing refresh
    tokens - defense-in-depth in case the user is unlinking because the
    third-party account itself was compromised.
    """
    with transaction.atomic():
        social = (
            SocialAccount.objects.select_for_update()
            .filter(user=user, provider=provider)
            .first()
        )
        if social is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        # Last-login-method check inside the transaction so concurrent
        # disconnects of two providers from a password-less user can't
        # both pass.
        has_other_social = (
            SocialAccount.objects.filter(user=user)
            .exclude(provider=provider)
            .exists()
        )
        if not user.has_usable_password() and not has_other_social:
            audit.log(
                "auth.social_account.link_failed",
                actor=user,
                target=user,
                request=request,
                success=False,
                error="last_login_method",
                metadata={"provider": provider, "action": "unlink"},
            )
            return Response(
                {
                    "detail": (
                        "Не можете да го отстраните вашиот последен начин на "
                        "најава. Поставете лозинка или поврзете друга сметка прво."
                    ),
                    "code": "last_login_method",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        social.delete()
        audit.log(
            "auth.social_account.unlinked",
            actor=user,
            target=user,
            request=request,
            metadata={"provider": provider},
        )

    # Outside the atomic block so the blacklist runs even if the surrounding
    # transaction got rolled back midway (it won't here, but the pattern is
    # safer for callers that may wrap us).
    _blacklist_all_refresh_tokens_for_user(user)
    return Response(status=status.HTTP_204_NO_CONTENT)


class SocialAccountGoogleView(APIView):
    """``POST`` links a Google identity to the current user; ``DELETE``
    disconnects it.

    POST takes ``{id_token}`` (same payload shape as the anon Google
    endpoint), verifies it against ``GOOGLE_CLIENT_ID``, and creates a
    SocialAccount row on the requester. The IdP-supplied email is stored
    as ``email_at_link`` for audit but NEVER propagated to ``User.email``
    - the user's existing Vezilka email stays canonical.

    Refuses (409) if the Google sub is already linked to a different user
    - cross-account merge is never automatic. Refuses (400) if already
    linked to self.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [LoginThrottle, UserRateThrottle]

    def post(self, request):
        id_token_raw = request.data.get("id_token") or request.data.get("credential")
        if not id_token_raw or not isinstance(id_token_raw, str):
            return Response(
                {"detail": "Missing or invalid id_token (or credential)."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        id_token_raw = id_token_raw.strip()
        if not id_token_raw:
            return Response(
                {"detail": "id_token (or credential) cannot be empty."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            id_info = verify_google_id_token(id_token_raw)
        except ValueError as e:
            return Response(
                {"detail": str(e) or "Invalid Google token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # #74 - anti-replay nonce check. Same shape as the anon
        # GoogleAuthView; see that comment for the rationale. The
        # link path is a higher-value target than fresh sign-in
        # because a successful replay grafts the attacker's Google
        # identity onto the victim's existing Vezilka account.
        token_nonce = id_info.get("nonce")
        body_nonce = request.data.get("nonce")
        if (token_nonce or "") != (body_nonce or ""):
            return Response(
                {
                    "detail": "Nonce mismatch - possible token replay.",
                    "code": "nonce_mismatch",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        provider_uid = str(id_info.get("sub", ""))
        if not provider_uid:
            return Response(
                {"detail": "Google ID token has no subject.", "code": "no_sub_at_idp"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        provider = SocialAccount.Provider.GOOGLE.value
        email = id_info.get("email") or None

        with transaction.atomic():
            existing = (
                SocialAccount.objects.select_for_update()
                .filter(provider=provider, provider_uid=provider_uid)
                .first()
            )
            if existing is not None:
                if existing.user_id == request.user.id:
                    audit.log(
                        "auth.social_account.link_failed",
                        actor=request.user,
                        target=request.user,
                        request=request,
                        success=False,
                        error="already_linked",
                        metadata={"provider": provider},
                    )
                    return Response(
                        {
                            "detail": (
                                "Оваа Google сметка веќе е поврзана со вашиот профил."
                            ),
                            "code": "already_linked",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                # Owned by another user. Don't auto-merge.
                audit.log(
                    "auth.social_account.link_failed",
                    actor=request.user,
                    target=request.user,
                    request=request,
                    success=False,
                    error="provider_account_already_linked",
                    metadata={"provider": provider},
                )
                return Response(
                    {
                        "detail": (
                            "Оваа Google сметка е поврзана со друг корисник."
                        ),
                        "code": "provider_account_already_linked",
                    },
                    status=status.HTTP_409_CONFLICT,
                )

            social = SocialAccount.objects.create(
                user=request.user,
                provider=provider,
                provider_uid=provider_uid,
                email_at_link=email,
                last_login_at=timezone.now(),
            )

        audit.log(
            "auth.social_account.linked",
            actor=request.user,
            target=request.user,
            request=request,
            metadata={"provider": provider, "via": "profile_settings"},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    def delete(self, request):
        return _delete_social_account_for_user(
            user=request.user,
            provider=SocialAccount.Provider.GOOGLE.value,
            request=request,
        )


class SetPasswordView(APIView):
    """Lets an OAuth-only user add a password to their account for the
    first time. Distinct from change-password (which requires the old one).

    Gated on:
      * ``request.user.email`` not null - without an email we can't ever
        send a password-reset link, so we don't let the user lock
        themselves out by setting a password they might forget.
      * ``not user.has_usable_password()`` - already-password users must
        use the change-password flow which requires the old password.

    Does NOT blacklist existing refresh tokens. This is credential
    *addition* (adding a method to a legitimate session), not rotation -
    forcing the user to re-login would be obnoxious. The audit log
    records the event for visibility.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [LoginThrottle, UserRateThrottle]

    def post(self, request):
        if not request.user.email:
            return Response(
                {
                    "detail": "Додадете е-пошта пред да поставите лозинка.",
                    "code": "email_required_for_password",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if request.user.has_usable_password():
            return Response(
                {
                    "detail": "Веќе имате поставено лозинка.",
                    "code": "password_already_set",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = SetPasswordSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save()
        audit.log(
            "auth.user.password_set",
            actor=user,
            target=user,
            request=request,
        )
        return Response(
            {"detail": "Лозинката е успешно поставена."},
            status=status.HTTP_200_OK,
        )


# =============================================================================
# Meta / Facebook anon endpoint + linking (PR4). Mirrors the Google shape:
# the anon `/api/auth/facebook/` resolves-or-creates a user from a Graph API
# access token; the link endpoint `/api/auth/social-accounts/facebook/`
# attaches a Facebook identity to the already-authenticated requester.
# =============================================================================


def _enqueue_welcome_with_cancel_email(user, email_at_send: str) -> None:
    """Dispatch the welcome+cancel email after the request commits.

    Called when a NEW Meta user is created (either via the anon endpoint
    with an FB-supplied email, or after the /complete-signup form submit).
    Not called for Google signups - Google's `email_verified=true` is a
    stronger signal that doesn't warrant the recourse path.
    """
    from .tasks import send_welcome_with_cancel_email_task

    def _enqueue():
        send_welcome_with_cancel_email_task.delay(
            to_email=email_at_send,
            user_id=str(user.pk),
            email_at_send=email_at_send,
            first_name=user.first_name or "",
        )

    transaction.on_commit(_enqueue)


class FacebookAuthView(APIView):
    """Anonymous endpoint: ``POST /api/auth/facebook/`` with body
    ``{access_token}``. Mirrors :class:`GoogleAuthView` but uses
    ``verify_facebook_access_token`` (Graph API debug_token + /me).

    Handles both the 95% case (FB supplies a verified email; treated like
    a Google signup) and the 5% case (no email; we still sign them in,
    and the FE auto-routes to /complete-signup based on ``has_email=false``
    in the user payload).

    When a NEW user is created with an FB-supplied email, dispatches the
    welcome+cancel email so the real email owner (in the rare
    verification-bypassed case) has a self-serve recourse path.
    """

    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    def post(self, request):
        # Same refuse-when-authed guard as GoogleAuthView.
        if request.user.is_authenticated:
            return Response(
                {
                    "detail": "Already signed in. Connect Facebook from your profile.",
                    "code": "already_authenticated",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        access_token = request.data.get("access_token") or request.data.get("token")
        if not access_token or not isinstance(access_token, str):
            return Response(
                {"detail": "Missing or invalid access_token."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        access_token = access_token.strip()
        if not access_token:
            return Response(
                {"detail": "access_token cannot be empty."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            profile = verify_facebook_access_token(access_token)
        except ValueError as e:
            return Response(
                {"detail": str(e) or "Invalid Facebook token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = profile.get("email")  # may be None for the 5% case
        try:
            user, _social, branch = resolve_or_create_user_from_oauth(
                provider=SocialAccount.Provider.FACEBOOK,
                provider_uid=profile["id"],
                email=email,
                # FB returns the email field only for verified addresses;
                # presence-of-email serves as the verification proxy.
                # Absence routes to the create-new branch (no auto-link).
                email_verified=bool(email),
                first_name=profile.get("first_name", ""),
                last_name=profile.get("last_name", ""),
            )
        except OAuthEmailUnverifiedError:
            # Unreachable for FB (we never pass email_verified=False with
            # an email) but kept for symmetry with Google.
            return Response(
                {
                    "detail": (
                        "Facebook has not verified this email. Please log in "
                        "with your password and link Facebook from your profile."
                    ),
                    "code": "email_not_verified_at_idp",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user_was_created = branch == BRANCH_CREATED_NEW_USER
        social_was_just_created = branch in (
            BRANCH_CREATED_NEW_USER,
            BRANCH_AUTO_LINKED_BY_EMAIL,
        )

        if user_was_created:
            audit.log(
                "auth.user.created",
                actor=user,
                target=user,
                request=request,
                metadata={"via": "facebook"},
            )
            # Dispatch the welcome+cancel email ONLY when we have an email
            # to send to. The no-email 5% case sends it later, after the
            # /complete-signup form submit.
            if email:
                _enqueue_welcome_with_cancel_email(user, email)
        elif social_was_just_created:
            audit.log(
                "auth.social_account.linked",
                actor=user,
                target=user,
                request=request,
                metadata={"provider": "facebook", "via": "signin_auto_link"},
            )

        audit.log(
            "auth.user.login.success",
            actor=user,
            request=request,
            metadata={"via": "facebook"},
        )
        return _issue_tokens_response(
            user,
            status_code=(
                status.HTTP_201_CREATED if user_was_created else status.HTTP_200_OK
            ),
        )


class SocialAccountFacebookView(APIView):
    """Link / unlink a Facebook identity from the already-authenticated
    user. Mirror of :class:`SocialAccountGoogleView`."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [LoginThrottle, UserRateThrottle]

    def post(self, request):
        access_token = request.data.get("access_token") or request.data.get("token")
        if not access_token or not isinstance(access_token, str):
            return Response(
                {"detail": "Missing or invalid access_token."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        access_token = access_token.strip()
        if not access_token:
            return Response(
                {"detail": "access_token cannot be empty."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            profile = verify_facebook_access_token(access_token)
        except ValueError as e:
            return Response(
                {"detail": str(e) or "Invalid Facebook token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        provider_uid = profile["id"]
        provider = SocialAccount.Provider.FACEBOOK.value
        # Note: linking ignores the IdP-supplied email - User.email is the
        # canonical truth. We do snapshot it on the SocialAccount row for
        # audit, including the no-email case (None).
        email = profile.get("email")

        with transaction.atomic():
            existing = (
                SocialAccount.objects.select_for_update()
                .filter(provider=provider, provider_uid=provider_uid)
                .first()
            )
            if existing is not None:
                if existing.user_id == request.user.id:
                    audit.log(
                        "auth.social_account.link_failed",
                        actor=request.user,
                        target=request.user,
                        request=request,
                        success=False,
                        error="already_linked",
                        metadata={"provider": provider},
                    )
                    return Response(
                        {
                            "detail": "Оваа Facebook сметка веќе е поврзана со вашиот профил.",
                            "code": "already_linked",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                audit.log(
                    "auth.social_account.link_failed",
                    actor=request.user,
                    target=request.user,
                    request=request,
                    success=False,
                    error="provider_account_already_linked",
                    metadata={"provider": provider},
                )
                return Response(
                    {
                        "detail": "Оваа Facebook сметка е поврзана со друг корисник.",
                        "code": "provider_account_already_linked",
                    },
                    status=status.HTTP_409_CONFLICT,
                )

            SocialAccount.objects.create(
                user=request.user,
                provider=provider,
                provider_uid=provider_uid,
                email_at_link=email,
                last_login_at=timezone.now(),
            )

        audit.log(
            "auth.social_account.linked",
            actor=request.user,
            target=request.user,
            request=request,
            metadata={"provider": provider, "via": "profile_settings"},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    def delete(self, request):
        return _delete_social_account_for_user(
            user=request.user,
            provider=SocialAccount.Provider.FACEBOOK.value,
            request=request,
        )


# =============================================================================
# /complete-signup flow: set-email, skip, and the welcome-email's cancel
# link. All three live on /api/users/me/ or /api/auth/email/ paths.
# =============================================================================


class SetEmailView(APIView):
    """``POST /api/users/me/set-email/`` - used both by the auto-routed
    /complete-signup page (first-time Meta-no-email user) AND the
    voluntary /profile/add-email entry (returning user wanting to add
    one). Refuses if another user has the same email.

    On success, stamps ``email_setup_completed_at`` (so the user never
    auto-routes to /complete-signup again) and dispatches the
    welcome+cancel email to the typed address.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [LoginThrottle, UserRateThrottle]

    def post(self, request):
        serializer = SetEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_email = User.objects.normalize_email(
            serializer.validated_data["email"]
        )

        # Collision check - Postgres UNIQUE on email would 500 us otherwise.
        if (
            User.objects.filter(email__iexact=new_email)
            .exclude(pk=request.user.pk)
            .exists()
        ):
            return Response(
                {
                    "detail": "Оваа е-пошта веќе се користи од друг корисник.",
                    "code": "email_already_registered",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = request.user
        user.email = new_email
        user.email_setup_completed_at = timezone.now()
        user.save(update_fields=["email", "email_setup_completed_at"])

        _enqueue_welcome_with_cancel_email(user, new_email)
        audit.log(
            "auth.user.email_set",
            actor=user,
            target=user,
            request=request,
            metadata={"via": "set_email_endpoint"},
        )
        return Response(
            {"detail": "Е-поштата е поставена."},
            status=status.HTTP_200_OK,
        )


class SetMunicipalityView(APIView):
    """``POST /api/users/me/set-municipality/`` - set or change the user's
    residence municipality (Општина). Used from the /profile personal-data
    view; the value is validated against the canonical list (or the
    outside-Macedonia sentinel) in the serializer.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [LoginThrottle, UserRateThrottle]

    def post(self, request):
        serializer = SetMunicipalitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.municipality = serializer.validated_data["municipality"]
        user.save(update_fields=["municipality"])
        audit.log(
            "auth.user.municipality_set",
            actor=user,
            target=user,
            request=request,
        )
        return Response(
            {"detail": "Општината е зачувана.", "municipality": user.municipality},
            status=status.HTTP_200_OK,
        )


class SkipSignupCompletionView(APIView):
    """``POST /api/users/me/skip-signup-completion/`` - the Skip button on
    /complete-signup. Stamps ``email_setup_completed_at`` so the auto-
    route never fires again. Idempotent; safe to call repeatedly.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle]

    def post(self, request):
        if request.user.email_setup_completed_at is None:
            request.user.email_setup_completed_at = timezone.now()
            request.user.save(update_fields=["email_setup_completed_at"])
            audit.log(
                "auth.user.signup_completion_skipped",
                actor=request.user,
                target=request.user,
                request=request,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class FinishOnboardingView(APIView):
    """``POST /api/users/me/finish-onboarding/`` - the Finish and Skip
    buttons on the /complete-signup onboarding step. Stamps
    ``onboarding_completed_at`` so the one-shot onboarding auto-route never
    fires again. The actual data (municipality, email, group/org joins) is
    persisted by its own endpoints as the user fills the form; this just
    marks the step resolved. Idempotent; safe to call repeatedly.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle]

    def post(self, request):
        if request.user.onboarding_completed_at is None:
            request.user.onboarding_completed_at = timezone.now()
            request.user.save(update_fields=["onboarding_completed_at"])
            audit.log(
                "auth.user.onboarding_completed",
                actor=request.user,
                target=request.user,
                request=request,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class CancelClaimView(APIView):
    """``/api/auth/email/cancel-claim/`` - the link embedded in the
    welcome+cancel email.

    Two-step flow (#72) - GET renders a confirmation page with a
    "Confirm cancellation" form that POSTs the same signed token. The
    POST does the mutation. Why split it:

    GET is supposed to be a safe method (RFC 9110 §9.2.1). Pre-#72,
    email scanners (Microsoft Defender Safe Links, Mimecast,
    Proofpoint URL Defense), antivirus URL scanners, Gmail's image
    proxy, and prefetch-aggressive clients (Chrome, mobile mail apps)
    would auto-follow the link before the user ever saw the email,
    and the cancel had already fired by the time it landed in the
    inbox. Office 365 Safe Links default-on tenants would pre-cancel
    every welcome email for every recipient - UX disaster.

    The signed token (django.core.signing) is the auth on the POST;
    no CSRF cookie needed.

    The stale-link guard runs on BOTH GET (so the user sees the
    "already cancelled / email since changed" message instead of a
    confirm button for a no-op action) and POST (defence-in-depth in
    case state changed between the GET render and the POST submit).
    """

    permission_classes = [AllowAny]
    throttle_classes = []

    @staticmethod
    def _decode_token(token):
        """Returns (payload | None, error_status | None). Error statuses
        map directly to template branches: "expired" / "invalid"."""
        from .tasks import (
            CANCEL_CLAIM_SIGNING_SALT,
            CANCEL_CLAIM_TTL_SECONDS,
        )
        from django.core import signing

        if not token:
            return None, "invalid"
        try:
            payload = signing.loads(
                token,
                salt=CANCEL_CLAIM_SIGNING_SALT,
                max_age=CANCEL_CLAIM_TTL_SECONDS,
            )
        except signing.SignatureExpired:
            return None, "expired"
        except signing.BadSignature:
            return None, "invalid"
        if not payload.get("user_id") or not payload.get("email_at_send"):
            return None, "invalid"
        return payload, None

    def get(self, request):
        from django.shortcuts import render

        token = request.GET.get("token", "")
        payload, error_status = self._decode_token(token)
        if error_status:
            http_status = 400 if error_status != "stale" else 200
            return render(
                request,
                "authorization/email_cancel_claim_result.html",
                {"status": error_status},
                status=http_status,
            )

        # Stale-link check on GET: if the user's email has changed (or the
        # account was deleted) we show the stale message instead of a
        # confirm button for a no-op. This is safe - purely a read.
        user = User.objects.filter(pk=payload["user_id"]).first()
        if user is None or (user.email or "").lower() != (
            payload["email_at_send"] or ""
        ).lower():
            return render(
                request,
                "authorization/email_cancel_claim_result.html",
                {"status": "stale"},
                status=200,
            )

        # Render the confirm page. The form POSTs the same token back to
        # this URL; status="confirm" tells the template to show the
        # button rather than a terminal message.
        return render(
            request,
            "authorization/email_cancel_claim_result.html",
            {"status": "confirm", "token": token, "email": payload["email_at_send"]},
            status=200,
        )

    def post(self, request):
        from django.shortcuts import render

        # Form-encoded body (default for an HTML <form>).
        token = (request.data.get("token") or request.POST.get("token") or "").strip()
        payload, error_status = self._decode_token(token)
        if error_status:
            http_status = 400 if error_status != "stale" else 200
            return render(
                request,
                "authorization/email_cancel_claim_result.html",
                {"status": error_status},
                status=http_status,
            )

        user_id = payload["user_id"]
        email_at_send = payload["email_at_send"]
        with transaction.atomic():
            user = (
                User.objects.select_for_update()
                .filter(pk=user_id)
                .first()
            )
            if user is None:
                return render(
                    request,
                    "authorization/email_cancel_claim_result.html",
                    {"status": "stale"},
                    status=200,
                )
            # Stale-link guard (defence-in-depth - also checked on GET).
            if (user.email or "").lower() != (email_at_send or "").lower():
                return render(
                    request,
                    "authorization/email_cancel_claim_result.html",
                    {"status": "stale"},
                    status=200,
                )

            user.email = None
            if user.email_setup_completed_at is None:
                user.email_setup_completed_at = timezone.now()
                user.save(update_fields=["email", "email_setup_completed_at"])
            else:
                user.save(update_fields=["email"])

            audit.log(
                "auth.user.email_unlinked_by_recipient",
                actor=user,
                target=user,
                request=request,
                metadata={"email_at_send": email_at_send},
            )

        # Blacklist any active sessions tied to the now-removed email -
        # mirrors the unlink path's defense-in-depth.
        _blacklist_all_refresh_tokens_for_user(user)
        return render(
            request,
            "authorization/email_cancel_claim_result.html",
            {"status": "success"},
            status=200,
        )
