from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import serializers

from .models import SocialAccount
from .municipalities import validate_municipality as _validate_municipality
from .validators import validate_username_value

User = get_user_model()


def avatar_url_for(user, request=None):
    """Resolve a user's public avatar URL, or ``None`` when unset.

    Appends a ``?v=<updated_at>`` cache-buster so the 30-day nginx cache on
    /media/avatars/ is invalidated whenever the avatar is replaced. Absolute
    when a request is available, relative (same-origin) otherwise. Shared by
    UserSerializer, UserLeaderboardSerializer, and UserAvatarView.
    """
    avatar = getattr(user, "avatar", None)
    if not avatar:
        return None
    url = avatar.url
    if request is not None:
        url = request.build_absolute_uri(url)
    updated = getattr(user, "updated_at", None)
    if updated is not None:
        url = f"{url}?v={int(updated.timestamp())}"
    return url


class SocialAccountReadSerializer(serializers.ModelSerializer):
    """Read-only projection of SocialAccount for /api/users/me/.

    ``provider_uid`` is intentionally never exposed.
    """

    class Meta:
        model = SocialAccount
        fields = ["provider", "email_at_link", "created_at"]
        read_only_fields = fields


class UserSerializer(serializers.ModelSerializer):
    has_usable_password = serializers.SerializerMethodField()
    has_email = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()
    pending_points = serializers.SerializerMethodField()
    social_accounts = SocialAccountReadSerializer(many=True, read_only=True)

    def get_has_usable_password(self, obj):
        return obj.has_usable_password()

    def get_has_email(self, obj):
        return bool(obj.email)

    def get_avatar_url(self, obj):
        return avatar_url_for(obj, self.context.get("request"))

    def get_pending_points(self, obj):
        # Points already credited but still awaiting admin review (revocable
        # on reject) - the at-risk subset of total_points. Only the reviewable
        # modalities can be PENDING; OCR/scanned are final on the user's own
        # submit. Function-level import dodges a circular import (donations
        # references the User model).
        from django.db.models import Sum

        from donations.choices import SubmissionStatus
        from donations.models import (
            AudioSubmission,
            HandwrittenSubmission,
            RawTextDonation,
        )

        total = 0
        for model in (AudioSubmission, HandwrittenSubmission, RawTextDonation):
            total += (
                model.objects.filter(
                    owner_id=obj.id, status=SubmissionStatus.PENDING
                ).aggregate(t=Sum("awarded_points"))["t"]
                or 0
            )
        return total

    def validate_username(self, value):
        validate_username_value(value)
        return value

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "username",
            "first_name",
            "last_name",
            "audio_points",
            "handwritten_points",
            "ocr_points",
            "scanned_text_points",
            "raw_text_points",
            "review_points",
            "total_points",
            "pending_points",
            "leaderboard_points",
            "has_usable_password",
            "has_email",
            "avatar_url",
            "social_accounts",
            "email_setup_completed_at",
            "onboarding_completed_at",
            "municipality",
        ]
        read_only_fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "audio_points",
            "handwritten_points",
            "ocr_points",
            "scanned_text_points",
            "raw_text_points",
            "review_points",
            "total_points",
            "pending_points",
            "leaderboard_points",
            "has_usable_password",
            "has_email",
            "avatar_url",
            "social_accounts",
            "email_setup_completed_at",
            "onboarding_completed_at",
            "municipality",
        ]


class UserRegistrationSerializer(serializers.ModelSerializer):
    # Declared explicitly so ModelSerializer doesn't attach UniqueValidator:
    # duplicate-email detection happens in the view, which returns the same
    # generic response regardless of whether the email is new. Keeping the
    # auto-validator would let an attacker enumerate registered emails from
    # the 400 response. See #32.
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True)
    password_confirm = serializers.CharField(write_only=True)
    # Server-side mirror of the FE Terms + Privacy accept modals. Write-only,
    # not model fields - we validate each is True, then stamp the matching
    # *_accepted_at + *_version in create(). Required, so a client that omits
    # either (bypassing the FE) is rejected with 400.
    terms_accepted = serializers.BooleanField(write_only=True, required=True)
    privacy_accepted = serializers.BooleanField(write_only=True, required=True)

    def validate_username(self, value):
        validate_username_value(value)
        return value

    def validate_municipality(self, value):
        return _validate_municipality(value)

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value

    def validate(self, data):
        if data["password"] != data["password_confirm"]:
            raise serializers.ValidationError("Лозинките не се совпаѓаат.")
        data.pop("password_confirm")
        # Both are BooleanField(required=True), so a missing value already 400s
        # upstream. An explicit `false` reaches here - reject with field-scoped
        # errors the FE can surface on the matching accept gate.
        if not data.pop("terms_accepted", False):
            raise serializers.ValidationError(
                {"terms_accepted": "Мора да ги прифатите условите за користење."}
            )
        if not data.pop("privacy_accepted", False):
            raise serializers.ValidationError(
                {"privacy_accepted": "Мора да ја прифатите политиката за приватност."}
            )
        return data

    def create(self, validated_data):
        from .legal import PRIVACY_VERSION, TERMS_VERSION

        password = validated_data.pop("password")
        # Accounts start inactive; activation happens when the user clicks the
        # confirmation link in the email we send right after this returns.
        validated_data.setdefault("is_active", False)
        # We only reach create() once validate() confirmed both acceptances, so
        # stamping the timestamps + accepted versions here is unconditional.
        now = timezone.now()
        validated_data["terms_accepted_at"] = now
        validated_data["terms_version"] = TERMS_VERSION
        validated_data["privacy_accepted_at"] = now
        validated_data["privacy_version"] = PRIVACY_VERSION
        return User.objects.create_user(password=password, **validated_data)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "username",
            "password",
            "password_confirm",
            "first_name",
            "last_name",
            "municipality",
            "terms_accepted",
            "privacy_accepted",
        ]
        read_only_fields = ["id"]


class UserAdminSerializer(serializers.ModelSerializer):
    # Fields that change permission scope or identity. Any caller that is not
    # is_superuser=True gets these stripped from validated_data in update()
    # below, even if the view permission accidentally regresses. Defense in
    # depth against #69 (any staff user could PUT {is_superuser: true} on
    # their own row and escalate to full admin).
    PRIVILEGED_FIELDS = frozenset({
        "is_superuser",
        "is_staff",
        "is_active",
        "groups",
        "user_permissions",
        "email",
        "username",
        "email_confirmed_at",
        "email_setup_completed_at",
        "last_login",
    })

    class Meta:
        model = User
        exclude = ["password"]

    def update(self, instance, validated_data):
        request = self.context.get("request")
        caller = getattr(request, "user", None) if request else None
        if not (caller and caller.is_authenticated and caller.is_superuser):
            for field in self.PRIVILEGED_FIELDS:
                validated_data.pop(field, None)
        return super().update(instance, validated_data)


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True)
    confirm_password = serializers.CharField(required=True)

    def validate_old_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Погрешна лозинка.")
        return value

    def validate_new_password(self, value):
        try:
            validate_password(value, self.context["request"].user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        return value

    def validate(self, data):
        if data["new_password"] != data["confirm_password"]:
            raise serializers.ValidationError("Лозинките не се совпаѓаат.")
        return data


class SetPasswordSerializer(serializers.Serializer):
    """Used by the set-password endpoint for OAuth-only users adding a
    password to their account for the first time. No ``old_password`` -
    they don't have one yet. The view gates eligibility (must have an
    email, must not already have a usable password); this serializer only
    validates the new password's strength and match.
    """

    new_password = serializers.CharField(required=True)
    confirm_password = serializers.CharField(required=True)

    def validate_new_password(self, value):
        try:
            validate_password(value, self.context["request"].user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        return value

    def validate(self, data):
        if data["new_password"] != data["confirm_password"]:
            raise serializers.ValidationError("Лозинките не се совпаѓаат.")
        return data


class SetEmailSerializer(serializers.Serializer):
    """Used by ``POST /api/users/me/set-email/`` (the /complete-signup form
    submit and the /profile/add-email entry). Just validates the format -
    collision detection lives in the view since the response shape
    differs.
    """

    email = serializers.EmailField(required=True)


class SetMunicipalitySerializer(serializers.Serializer):
    """Used by ``POST /api/users/me/set-municipality/``. Validates the value
    is a known municipality or the OUTSIDE sentinel (mirrored on the FE)."""

    municipality = serializers.CharField(max_length=128)

    def validate_municipality(self, value):
        return _validate_municipality(value)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)


class EmailConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(required=True)
    token = serializers.CharField(required=True)


class EmailConfirmationResendSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(required=True)
    token = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True)
    confirm_password = serializers.CharField(required=True)

    def validate_new_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value

    def validate(self, data):
        if data["new_password"] != data["confirm_password"]:
            raise serializers.ValidationError("Лозинките не се совпаѓаат.")
        return data
