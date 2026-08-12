from rest_framework import serializers

from .choices import ContactSource
from .models import ContactMessage


class ContactMessageSerializer(serializers.ModelSerializer):
    """Validates inbound contact messages.

    The `website` field is a honeypot - bots fill it eagerly, humans never
    see it. We do NOT raise validation on a tripped honeypot (a 400 would
    signal "detection" to the bot); instead we stash the flag on the
    serializer context and let the view return a synthetic 201 with no
    DB write and no email dispatch.
    """

    website = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
        default="",
        help_text="Honeypot field. Leave empty.",
    )
    name = serializers.CharField(
        min_length=2, max_length=120, trim_whitespace=True
    )
    message = serializers.CharField(
        min_length=5, max_length=5000, trim_whitespace=True
    )
    source = serializers.ChoiceField(
        choices=ContactSource.choices,
        default=ContactSource.CONTACT_FORM,
    )

    class Meta:
        model = ContactMessage
        fields = [
            "id",
            "name",
            "email",
            "message",
            "source",
            "page_url",
            "website",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate_website(self, value):
        self.context["honeypot_tripped"] = bool(value and value.strip())
        return value

    def create(self, validated_data):
        # `website` is a write-only honeypot - strip it before the model
        # is instantiated, since ContactMessage has no such field.
        validated_data.pop("website", None)
        return super().create(validated_data)
