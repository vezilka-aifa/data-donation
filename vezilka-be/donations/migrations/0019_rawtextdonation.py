import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("donations", "0018_ocrsubmission_error_and_ip"),
    ]

    operations = [
        migrations.CreateModel(
            name="RawTextDonation",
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
                    "status",
                    models.CharField(
                        choices=[
                            ("accepted", "Accepted"),
                            ("rejected", "Rejected"),
                            ("pending", "Pending"),
                        ],
                        db_index=True,
                        default="pending",
                        max_length=16,
                    ),
                ),
                ("rejection_reason", models.TextField(blank=True, null=True)),
                (
                    "awarded_points",
                    models.PositiveIntegerField(db_index=True, default=0),
                ),
                (
                    "owner_token",
                    models.CharField(
                        blank=True,
                        db_comment=(
                            "Anonymous ownership token (secrets.token_hex(32)). "
                            "Minted at create-time when owner is null; the "
                            "donor presents it via the X-Raw-Text-Donation-"
                            "Token header on any subsequent file fetch."
                        ),
                        max_length=64,
                        null=True,
                    ),
                ),
                (
                    "owner_ip_hash",
                    models.CharField(
                        blank=True,
                        db_comment=(
                            "SHA-256 hex of the submitter's client IP at "
                            "upload time. Raw IP never persisted (GDPR). "
                            "Used by the per-IP rate throttle to identify "
                            "anonymous repeat abusers."
                        ),
                        db_index=True,
                        max_length=64,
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
                    "owner",
                    models.ForeignKey(
                        blank=True,
                        db_index=True,
                        editable=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="raw_text_donations",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="raw_text_donations_reviewer",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="RawTextDonationFile",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "file",
                    models.FileField(upload_to="raw_text_donations/%Y/%m/%d/"),
                ),
                ("original_filename", models.CharField(max_length=255)),
                ("mime_type", models.CharField(max_length=128)),
                ("size_bytes", models.PositiveBigIntegerField()),
                (
                    "position",
                    models.PositiveIntegerField(db_index=True, default=0),
                ),
                (
                    "donation",
                    models.ForeignKey(
                        db_index=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="files",
                        to="donations.rawtextdonation",
                    ),
                ),
            ],
            options={
                "ordering": ("position", "id"),
            },
        ),
        migrations.AddConstraint(
            model_name="rawtextdonationfile",
            constraint=models.UniqueConstraint(
                fields=("donation", "position"),
                name="unique_raw_text_donation_file_position",
            ),
        ),
    ]
