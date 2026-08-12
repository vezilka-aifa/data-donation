"""
URL configuration for vezilka_data_donations project.

The dashboard now lives at `/admin/` directly via Unfold's
DASHBOARD_CALLBACK (see `donations.admin_dashboard.callback`); the old
side-path `/admin/vezilka-dashboard/` is gone. The one remaining custom
admin URL is the POST endpoint behind the "Release stale reservations"
button on the dashboard.
"""

from django.contrib import admin
from django.urls import path, include

from donations.admin_dashboard import release_stale_reservations_view
from donations.protected_media import admin_media
from .views import health_check

urlpatterns = [
    path("health/", health_check, name="health"),
    path("api/health/", health_check, name="api-health"),
    path(
        "admin/release-stale-reservations/",
        release_stale_reservations_view,
        name="vezilka-release-stale-reservations",
    ),
    # Staff-gated serve for admin inline media previews (#101). Raw /media/
    # is no longer public; the admin's image/audio/pdf previews route here.
    path("admin-media/<path:path>", admin_media, name="admin-media"),
    path("admin/", admin.site.urls),
    # Both auth + donations live under /api/. authorization.urls was
    # previously transitively included from donations.urls - make the
    # routing explicit at the top level so every URL app the project
    # reaches is visible here.
    path("api/", include("authorization.urls")),
    path("api/", include("donations.urls")),
    path("api/", include("groups.urls")),
    path("api/", include("organizations.urls")),
    path("api/contact/", include("contact.urls")),
]
