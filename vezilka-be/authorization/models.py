import uuid

from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.db import models


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        # Email is now optional at the model layer (nullable column), since
        # Meta-no-email users and users whose email got cancelled by a
        # welcome-link recipient can legitimately have ``email=None``.
        # An empty string is treated as "no email" - normalised to None so
        # the unique constraint sees NULL (which Postgres allows multiple of)
        # rather than the empty-string collision.
        if email:
            email = self.normalize_email(email)
        else:
            email = None
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not email:
            # Superusers need an email - they log in to /admin/ with one and
            # need password-reset capability. Block the create_superuser path
            # from inheriting the nullable-email allowance.
            raise ValueError("Superusers must have an email address.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Nullable so Meta-no-email users (and users whose email was cancelled by
    # the recipient of a welcome-email-link) can still exist as accounts.
    # Identity is the SocialAccount row; email is a removable contact channel.
    email = models.EmailField(unique=True, null=True, blank=True)
    username = models.CharField(max_length=48, unique=True)
    first_name = models.CharField(max_length=30)
    last_name = models.CharField(max_length=48)
    # Residence municipality (Општина). Stores the Cyrillic municipality name,
    # the "outside_mk" sentinel for users abroad, or "" when unset. Validated
    # against authorization/municipalities.py (mirrored on the FE).
    municipality = models.CharField(max_length=128, blank=True, default="")
    # Public profile avatar. Rendered on the user's profile AND on the
    # public leaderboard (visible to logged-out visitors), so - unlike
    # submission media - it is served from a public nginx location, not
    # the X-Accel-gated /protected-media/ path. Always stored re-encoded
    # to a normalized 256x256 JPEG under avatars/<user_id>.jpg; the upload
    # view deletes the prior file before saving so the path is stable and
    # storage doesn't accumulate orphans. Null = no avatar (default icon).
    avatar = models.ImageField(
        upload_to="avatars/",
        null=True,
        blank=True,
        db_comment="Public profile avatar (normalized 256x256 JPEG).",
    )
    leaderboard_points = models.FloatField(default=0, db_index=True)
    audio_points = models.PositiveIntegerField(default=0, db_index=True)
    handwritten_points = models.PositiveIntegerField(default=0, db_index=True)
    ocr_points = models.PositiveIntegerField(default=0, db_index=True)
    scanned_text_points = models.PositiveIntegerField(default=0, db_index=True)
    raw_text_points = models.PositiveIntegerField(default=0, db_index=True)
    # Points earned by reviewing OTHER users' donations (community review):
    # 35% of each reviewed donation's intrinsic value. Counts toward
    # total_points like any other modality bucket.
    review_points = models.PositiveIntegerField(default=0, db_index=True)
    # Points from donations made through the public donation API while signed in
    # (browser extension). Crawler (API-key) and anonymous public donations earn
    # nothing. Capped per day (settings.PUBLIC_DONATION_DAILY_POINT_CAP) to keep
    # an auto-donating extension from dominating the leaderboard.
    public_donation_points = models.PositiveIntegerField(default=0, db_index=True)
    total_points = models.PositiveIntegerField(default=0, db_index=True)
    is_staff = models.BooleanField(default=False, db_index=True)
    is_superuser = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True)
    email_confirmed_at = models.DateTimeField(null=True, blank=True, db_index=True)
    # Stamped when the user has explicitly resolved their email setup: by
    # adding one, by clicking Skip on /complete-signup, or when a recipient
    # of their welcome-email cancels the address. Used to suppress the
    # one-shot /complete-signup auto-route on subsequent logins.
    email_setup_completed_at = models.DateTimeField(
        null=True, blank=True, db_index=True
    )
    # Stamped when the user has finished (or skipped) the post-signup
    # onboarding step (/complete-signup): municipality + group/org join.
    # NULL = never onboarded → the one-shot onboarding auto-route fires on
    # the next authenticated load. Existing rows are backfilled to now() by
    # the field's data migration so they are not retro-prompted.
    onboarding_completed_at = models.DateTimeField(
        null=True, blank=True, db_index=True
    )
    # Stamped when an email/password registrant explicitly accepts the Terms of
    # Use (and, separately, the Privacy Policy) at signup via the registration
    # modals. Social signups (Google/Facebook) don't pass through the
    # registration serializer, so these stay NULL for them; also NULL on legacy
    # rows. The *_version columns record which document text the user agreed to
    # (mirrors authorization.legal.{TERMS,PRIVACY}_VERSION), so we can prove the
    # exact text seen even after it changes; the acceptance is also written to
    # the append-only audit log.
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    terms_version = models.CharField(max_length=32, blank=True, default="")
    privacy_accepted_at = models.DateTimeField(null=True, blank=True)
    privacy_version = models.CharField(max_length=32, blank=True, default="")
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_comment="Time of creation of User account",
        db_index=True,
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        db_comment="Last change of User Account",
        db_index=True,
    )

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username", "first_name", "last_name"]

    def __str__(self):
        return self.username


class SocialAccount(models.Model):
    """A third-party identity (Google/Meta/…) linked to a Vezilka user.

    Identity is the pair ``(provider, provider_uid)`` - globally unique across
    all users. ``email_at_link`` is a snapshot of the IdP's email at link
    time; it is NOT used for authentication (that's ``provider_uid``) and is
    NOT propagated to ``User.email``. Stale snapshots are fine.
    """

    class Provider(models.TextChoices):
        GOOGLE = "google", "Google"
        FACEBOOK = "facebook", "Facebook"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        "authorization.User",
        on_delete=models.CASCADE,
        related_name="social_accounts",
    )
    provider = models.CharField(max_length=32, choices=Provider.choices)
    provider_uid = models.CharField(max_length=255)
    email_at_link = models.EmailField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    last_login_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "provider_uid"],
                name="socialaccount_provider_uid_unique",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "provider"]),
        ]

    def __str__(self):
        return f"{self.provider}:{self.provider_uid} → {self.user_id}"
