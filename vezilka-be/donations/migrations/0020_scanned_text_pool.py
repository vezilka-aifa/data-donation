import uuid

import django.contrib.postgres.fields
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("donations", "0019_rawtextdonation"),
    ]

    operations = [
        migrations.CreateModel(
            name="ScannedTextDocument",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "title",
                    models.CharField(
                        db_comment=(
                            "Admin-facing label shown in the queue and audit log."
                        ),
                        max_length=255,
                    ),
                ),
                (
                    "source_file",
                    models.FileField(
                        db_comment="The original admin-uploaded PDF.",
                        upload_to="scanned_text_pool/source/%Y/%m/%d/",
                    ),
                ),
                (
                    "preprocessed_images",
                    models.JSONField(
                        db_comment=(
                            "List of paths to letterboxed 2480x3508 PNG "
                            "images, one per page. Populated by "
                            "prepare_scanned_text_document."
                        ),
                        default=list,
                    ),
                ),
                (
                    "initial_ocr_json",
                    models.JSONField(
                        blank=True,
                        db_comment=(
                            "Pre-computed Tesseract output for the full "
                            "document, set once by "
                            "prepare_scanned_text_document. User claims "
                            "reserve a slice of pages and edit copies of "
                            "these entries."
                        ),
                        null=True,
                    ),
                ),
                (
                    "page_count",
                    models.PositiveIntegerField(db_index=True, default=0),
                ),
                (
                    "claimed_page_indices",
                    django.contrib.postgres.fields.ArrayField(
                        base_field=models.PositiveIntegerField(),
                        db_comment=(
                            "0-indexed pages currently leased to in-flight "
                            "claims. Append on claim, remove on "
                            "submit/cancel/expire."
                        ),
                        default=list,
                        size=None,
                    ),
                ),
                (
                    "verified_page_indices",
                    django.contrib.postgres.fields.ArrayField(
                        base_field=models.PositiveIntegerField(),
                        db_comment=(
                            "0-indexed pages that have been checked + "
                            "submitted at least once. Documents are "
                            "exhausted when this list covers every page "
                            "index."
                        ),
                        default=list,
                        size=None,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("processing", "Processing"),
                            ("ready", "Ready"),
                            ("archived", "Archived"),
                            ("failed", "Failed"),
                        ],
                        db_index=True,
                        default="processing",
                        max_length=16,
                    ),
                ),
                (
                    "error_message",
                    models.TextField(
                        blank=True,
                        db_comment=(
                            "Set when prepare_scanned_text_document fails "
                            "terminally."
                        ),
                        null=True,
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, db_index=True),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, db_index=True),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_comment="The staff member who uploaded the document.",
                        db_index=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="scanned_text_documents_created",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="ScannedTextCheck",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "owner_token",
                    models.CharField(
                        blank=True,
                        db_comment=(
                            "Anonymous claim token (secrets.token_hex(32)). "
                            "Presented via X-Scanned-Text-Claim-Token on "
                            "subsequent calls."
                        ),
                        max_length=64,
                        null=True,
                    ),
                ),
                (
                    "owner_ip_hash",
                    models.CharField(
                        blank=True,
                        db_index=True,
                        max_length=64,
                        null=True,
                    ),
                ),
                (
                    "claimed_page_indices",
                    django.contrib.postgres.fields.ArrayField(
                        base_field=models.PositiveIntegerField(),
                        db_comment=(
                            "0-indexed pages this claim leased from the "
                            "document. Order preserved so the FE displays "
                            "them sequentially."
                        ),
                        default=list,
                        size=None,
                    ),
                ),
                (
                    "latest_ocr_json",
                    models.JSONField(
                        blank=True,
                        db_comment=(
                            "User-edited copies of the document's per-page "
                            "JSON, scoped to claimed_page_indices. Updated "
                            "on PATCH /update/, frozen on submit."
                        ),
                        null=True,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("active", "Active"),
                            ("submitted", "Submitted"),
                            ("expired", "Expired"),
                            ("cancelled", "Cancelled"),
                        ],
                        db_index=True,
                        default="active",
                        max_length=16,
                    ),
                ),
                (
                    "awarded_points",
                    models.PositiveIntegerField(db_index=True, default=0),
                ),
                (
                    "claimed_at",
                    models.DateTimeField(auto_now_add=True, db_index=True),
                ),
                (
                    "expires_at",
                    models.DateTimeField(
                        db_comment=(
                            "claimed_at + settings."
                            "SCANNED_TEXT_CLAIM_TTL_HOURS. After this "
                            "point the beat-scheduled janitor releases "
                            "the pages."
                        ),
                        db_index=True,
                    ),
                ),
                (
                    "submitted_at",
                    models.DateTimeField(
                        blank=True, db_index=True, null=True
                    ),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, db_index=True),
                ),
                (
                    "document",
                    models.ForeignKey(
                        db_index=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="checks",
                        to="donations.scannedtextdocument",
                    ),
                ),
                (
                    "owner",
                    models.ForeignKey(
                        blank=True,
                        db_index=True,
                        editable=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="scanned_text_checks",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
    ]
