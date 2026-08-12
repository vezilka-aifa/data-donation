from django.urls import path

from . import views

urlpatterns = [
    # Invitations / notification bell (declared before <uuid:pk> for clarity).
    path(
        "organizations/invitations/",
        views.MyInvitationsView.as_view(),
        name="organization-invitations",
    ),
    path(
        "organizations/invitations/<uuid:pk>/accept/",
        views.InvitationAcceptView.as_view(),
        name="organization-invitation-accept",
    ),
    path(
        "organizations/invitations/<uuid:pk>/decline/",
        views.InvitationDeclineView.as_view(),
        name="organization-invitation-decline",
    ),
    # Open search + self-service join (declared before <uuid:pk>).
    path(
        "organizations/search/",
        views.OrganizationSearchView.as_view(),
        name="organization-search",
    ),
    # Organization CRUD + membership.
    path(
        "organizations/",
        views.OrganizationListCreateView.as_view(),
        name="organization-list-create",
    ),
    path(
        "organizations/<uuid:pk>/",
        views.OrganizationDetailView.as_view(),
        name="organization-detail",
    ),
    path(
        "organizations/<uuid:pk>/public/",
        views.OrganizationPublicProfileView.as_view(),
        name="organization-public-profile",
    ),
    path(
        "organizations/<uuid:pk>/avatar/",
        views.OrganizationAvatarView.as_view(),
        name="organization-avatar",
    ),
    path(
        "organizations/<uuid:pk>/invite/",
        views.OrganizationInviteView.as_view(),
        name="organization-invite",
    ),
    path(
        "organizations/<uuid:pk>/join/",
        views.OrganizationJoinView.as_view(),
        name="organization-join",
    ),
    path(
        "organizations/<uuid:pk>/leave/",
        views.OrganizationLeaveView.as_view(),
        name="organization-leave",
    ),
    path(
        "organizations/<uuid:pk>/members/<uuid:user_id>/",
        views.OrganizationKickView.as_view(),
        name="organization-kick",
    ),
    path(
        "organizations/<uuid:pk>/donations/",
        views.OrganizationDonationsView.as_view(),
        name="organization-donations",
    ),
    # Public organization leaderboard.
    path(
        "leaderboard/organizations/",
        views.OrganizationLeaderboardView.as_view(),
        name="organization-leaderboard",
    ),
]
