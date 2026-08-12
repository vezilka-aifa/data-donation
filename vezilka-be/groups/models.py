import uuid

from django.conf import settings
from django.db import models


class Group(models.Model):
    """A user-created group whose members compete on the leaderboard by
    aggregating their points. The creator is the owner; ownership is the single
    source of truth for the owner/member role (no separate role column)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=128, unique=True)
    avatar = models.ImageField(
        upload_to="group_avatars/",
        null=True,
        blank=True,
        db_comment="Group avatar (normalized 256x256 JPEG); public.",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="owned_groups",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class GroupMembership(models.Model):
    """One row per member (including the owner). Role is derived from
    Group.owner, not stored here."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="group_memberships",
    )
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "user"], name="uniq_group_member"),
        ]


class GroupInvitationStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    ACCEPTED = "accepted", "Accepted"
    DECLINED = "declined", "Declined"


class GroupInvitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="invitations")
    invited_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="group_invitations",
    )
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="sent_group_invitations",
    )
    status = models.CharField(
        max_length=10,
        choices=GroupInvitationStatus.choices,
        default=GroupInvitationStatus.PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            # At most one *pending* invite per (group, user); accepted/declined
            # rows can accumulate as history without blocking re-invites.
            models.UniqueConstraint(
                fields=["group", "invited_user"],
                condition=models.Q(status="pending"),
                name="uniq_pending_invite_per_user",
            ),
        ]
