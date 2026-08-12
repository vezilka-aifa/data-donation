from django.urls import path

from . import views
from . import views_check_scanned
from . import views_delete
from . import views_ocr
from . import views_ocr_service
from . import views_public
from . import views_raw_text
from . import views_review

urlpatterns = [
    # authorization.urls now mounted at the project-level urls.py - same
    # /api/<route> paths as before, but no longer transitively included
    # from this file.
    path("leaderboard/", views.LeaderboardView.as_view(), name="leaderboard"),
    path(
        "users/me/submissions/<str:kind>/<uuid:pk>/",
        views_delete.MySubmissionDeleteView.as_view(),
        name="my-submission-delete",
    ),
    path("stats/home/", views.HomeStatsView.as_view(), name="home-stats"),
    path("texts/random/", views.AvailableTextDetailView.as_view(), name="text-random"),
    path(
        "submissions/audio/",
        views.AudioSubmissionListView.as_view(),
        name="audio-submit",
    ),
    path(
        "submissions/handwritten/",
        views.HandWrittenSubmissionListView.as_view(),
        name="handwritten-submit",
    ),
    path(
        "admin/texts/",
        views.AvailableTextAdminListView.as_view(),
        name="admin-text-list",
    ),
    path(
        "admin/texts/<uuid:key>/",
        views.AvailableTextAdminDetailView.as_view(),
        name="admin-text-detail",
    ),
    path(
        "admin/submissions/audio/",
        views.AudioSubmissionAdminListView.as_view(),
        name="admin-audio-list",
    ),
    path(
        "admin/submissions/audio/<uuid:key>/",
        views.AudioSubmissionAdminDetailView.as_view(),
        name="admin-audio-detail",
    ),
    path(
        "admin/submissions/handwritten/",
        views.HandwrittenSubmissionAdminListView.as_view(),
        name="admin-handwritten-list",
    ),
    path(
        "admin/submissions/handwritten/<uuid:key>/",
        views.HandwrittenSubmissionAdminDetailView.as_view(),
        name="admin-handwritten-detail",
    ),
    path("ocr/upload/", views_ocr.OCRUploadView.as_view(), name="ocr-upload"),
    path(
        "ocr/preview/<uuid:job_id>/",
        views_ocr.OCRPreviewView.as_view(),
        name="ocr-preview",
    ),
    path(
        "ocr/status/<uuid:job_id>/",
        views_ocr.OCRStatusView.as_view(),
        name="ocr-status",
    ),
    path(
        "ocr/cancel/<uuid:job_id>/",
        views_ocr.OCRCancelView.as_view(),
        name="ocr-cancel",
    ),
    path(
        "ocr/update/<uuid:job_id>/",
        views_ocr.OCRUpdateView.as_view(),
        name="ocr-update",
    ),
    path(
        "ocr/submit/<uuid:job_id>/",
        views_ocr.OCRSubmitView.as_view(),
        name="ocr-submit",
    ),
    path(
        "ocr/download/<uuid:job_id>/",
        views_ocr.OCRDownloadView.as_view(),
        name="ocr-download",
    ),
    # Public OCR-service API (shared-key auth; proxied to the private GPU engine).
    path(
        "ocr-service/jobs/",
        views_ocr_service.OcrServiceCreateView.as_view(),
        name="ocr-service-create",
    ),
    path(
        "ocr-service/jobs/<uuid:job_id>/",
        views_ocr_service.OcrServiceStatusView.as_view(),
        name="ocr-service-status",
    ),
    path(
        "ocr-service/jobs/<uuid:job_id>/pdf/",
        views_ocr_service.OcrServicePdfView.as_view(),
        name="ocr-service-pdf",
    ),
    path(
        "ocr-service/jobs/<uuid:job_id>/json/",
        views_ocr_service.OcrServiceJsonView.as_view(),
        name="ocr-service-json",
    ),
    path(
        "donations/raw-text/",
        views_raw_text.RawTextDonationCreateView.as_view(),
        name="raw-text-create",
    ),
    path(
        "donations/raw-text/<uuid:donation_id>/files/<int:file_id>/",
        views_raw_text.RawTextDonationFileView.as_view(),
        name="raw-text-file",
    ),
    path(
        "check-scanned/claim/",
        views_check_scanned.ScannedTextClaimView.as_view(),
        name="scanned-text-claim",
    ),
    path(
        "check-scanned/<uuid:claim_id>/status/",
        views_check_scanned.ScannedTextCheckStatusView.as_view(),
        name="scanned-text-status",
    ),
    path(
        "check-scanned/<uuid:claim_id>/",
        views_check_scanned.ScannedTextCheckUpdateView.as_view(),
        name="scanned-text-update",
    ),
    path(
        "check-scanned/<uuid:claim_id>/submit/",
        views_check_scanned.ScannedTextCheckSubmitView.as_view(),
        name="scanned-text-submit",
    ),
    path(
        "check-scanned/<uuid:claim_id>/cancel/",
        views_check_scanned.ScannedTextCheckCancelView.as_view(),
        name="scanned-text-cancel",
    ),
    path(
        "check-scanned/<uuid:claim_id>/pages/<int:page_index>/image/",
        views_check_scanned.ScannedTextPageImageView.as_view(),
        name="scanned-text-page-image",
    ),
    path(
        "submissions/audio/<uuid:key>/file/",
        views.OwnerAudioSubmissionFileView.as_view(),
        name="owner-audio-file",
    ),
    path(
        "submissions/handwritten/<uuid:key>/images/<int:image_id>/",
        views.OwnerHandwrittenSubmissionImageView.as_view(),
        name="owner-handwritten-image",
    ),
    # Community donation review.
    path("review/next/", views_review.ReviewNextView.as_view(), name="review-next"),
    path("review/", views_review.ReviewSubmitView.as_view(), name="review-submit"),
    path(
        "review/audio/<uuid:key>/file/",
        views_review.ReviewAudioFileView.as_view(),
        name="review-audio-file",
    ),
    path(
        "review/handwritten/<uuid:key>/images/<int:image_id>/",
        views_review.ReviewHandwrittenImageView.as_view(),
        name="review-handwritten-image",
    ),
    path(
        "review/audio/<uuid:key>/source-file/",
        views_review.ReviewAudioSourceFileView.as_view(),
        name="review-audio-source-file",
    ),
    path(
        "review/handwritten/<uuid:key>/source-file/",
        views_review.ReviewHandwrittenSourceFileView.as_view(),
        name="review-handwritten-source-file",
    ),
    path(
        "review/raw-text/<uuid:donation_id>/files/<int:file_id>/",
        views_review.ReviewRawTextFileView.as_view(),
        name="review-raw-text-file",
    ),
    # Public donation API (AI crawlers + browser extension). Versioned; literal
    # content-type paths declared before the <uuid> read-back so they don't clash.
    path(
        "public/v1/donations/text/",
        views_public.PublicTextDonationView.as_view(),
        name="public-donation-text",
    ),
    path(
        "public/v1/donations/image/",
        views_public.PublicImageDonationView.as_view(),
        name="public-donation-image",
    ),
    path(
        "public/v1/donations/video/",
        views_public.PublicVideoDonationView.as_view(),
        name="public-donation-video",
    ),
    path(
        "public/v1/donations/audio/",
        views_public.PublicAudioDonationView.as_view(),
        name="public-donation-audio",
    ),
    path(
        "public/v1/donations/<uuid:donation_id>/",
        views_public.PublicDonationDetailView.as_view(),
        name="public-donation-detail",
    ),
]
