"""Light validation rules for user-typed usernames.

Applied at the serializer layer (registration + profile change-username), NOT
at the model layer. The auto-generation path for OAuth signups builds
synthetic usernames via direct model creation and bypasses this on purpose -
those are sanitized at generation time in ``utils.generate_username_from_name``.

Legacy usernames violating these rules are grandfathered: validation only
fires on user-driven create/update, so existing rows stay valid until they're
touched.
"""

import re

from django.contrib.auth import password_validation as dpv
from django.core.exceptions import ValidationError
from rest_framework import serializers


# [\w] in re.UNICODE mode (default in Python 3) covers Latin, Cyrillic,
# digits, and underscore. We add explicit `.` and `-` for variety.
_USERNAME_CHAR_RE = re.compile(r"^[\w.\-]+$", re.UNICODE)

_LEADING_TRAILING_PUNCT = (".", "_", "-")

# Case-insensitive, no leading/trailing whitespace.
_RESERVED_USERNAMES = frozenset(
    {
        "admin",
        "administrator",
        "root",
        "api",
        "system",
        "staff",
        "support",
        "vezilka",
        "donate",
        "donor",
        "doniraj",
        "team",
        "help",
        "null",
        "undefined",
        "me",
    }
)


def validate_username_value(value: str) -> None:
    """Raise ``serializers.ValidationError`` if ``value`` fails the rules.

    Returns ``None`` on success so the caller can use it as a DRF field-level
    validator (``def validate_username(self, value): validate_username_value(value); return value``).
    """
    if not isinstance(value, str):
        raise serializers.ValidationError("Корисничкото име мора да биде текст.")

    if len(value) < 3:
        raise serializers.ValidationError(
            "Корисничкото име мора да има најмалку 3 знаци."
        )
    if len(value) > 48:
        raise serializers.ValidationError(
            "Корисничкото име не смее да биде подолго од 48 знаци."
        )

    if not _USERNAME_CHAR_RE.fullmatch(value):
        raise serializers.ValidationError(
            "Корисничкото име може да содржи само букви, бројки, точка, "
            "долна црта и црта."
        )

    if value.startswith(_LEADING_TRAILING_PUNCT) or value.endswith(
        _LEADING_TRAILING_PUNCT
    ):
        raise serializers.ValidationError(
            "Корисничкото име не смее да започнува или завршува со точка, "
            "долна црта или црта."
        )

    if value.casefold() in _RESERVED_USERNAMES:
        raise serializers.ValidationError(
            "Ова корисничко име е резервирано."
        )


# --- Password validators (Macedonian) --------------------------------------
# Django's built-in AUTH_PASSWORD_VALIDATORS raise English messages and ship
# no Macedonian translation catalog, so a weak password on register / change /
# reset / set-password surfaced English text. These thin subclasses keep the
# original validation logic and only replace the user-facing message +
# help-text with Macedonian. Wired up via AUTH_PASSWORD_VALIDATORS in settings.


class MinimumLengthValidator(dpv.MinimumLengthValidator):
    def validate(self, password, user=None):
        if len(password) < self.min_length:
            raise ValidationError(
                f"Лозинката е прекратка. Мора да содржи најмалку {self.min_length} знаци.",
                code="password_too_short",
                params={"min_length": self.min_length},
            )

    def get_help_text(self):
        return f"Лозинката мора да содржи најмалку {self.min_length} знаци."


class CommonPasswordValidator(dpv.CommonPasswordValidator):
    def validate(self, password, user=None):
        try:
            super().validate(password, user)
        except ValidationError as exc:
            raise ValidationError(
                "Лозинката е премногу честа.",
                code="password_too_common",
            ) from exc

    def get_help_text(self):
        return "Лозинката не смее да биде премногу честа."


class NumericPasswordValidator(dpv.NumericPasswordValidator):
    def validate(self, password, user=None):
        if password.isdigit():
            raise ValidationError(
                "Лозинката не смее да биде составена само од бројки.",
                code="password_entirely_numeric",
            )

    def get_help_text(self):
        return "Лозинката не смее да биде составена само од бројки."


class UserAttributeSimilarityValidator(dpv.UserAttributeSimilarityValidator):
    def validate(self, password, user=None):
        try:
            super().validate(password, user)
        except ValidationError as exc:
            raise ValidationError(
                "Лозинката е премногу слична на вашите лични податоци.",
                code="password_too_similar",
            ) from exc

    def get_help_text(self):
        return "Лозинката не смее да биде премногу слична на вашите лични податоци."
