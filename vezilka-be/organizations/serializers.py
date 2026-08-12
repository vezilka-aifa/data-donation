from rest_framework import serializers


class OrganizationNameSerializer(serializers.Serializer):
    """Create/rename input. Case-insensitive uniqueness is enforced in the view
    (it needs to exclude the current organization on rename)."""

    name = serializers.CharField(max_length=128, allow_blank=False, trim_whitespace=True)


class InviteSerializer(serializers.Serializer):
    """Invite by a single identifier - either a username or an email."""

    identifier = serializers.CharField(max_length=254, allow_blank=False, trim_whitespace=True)
