from django.urls import path

from . import views

urlpatterns = [
    # Invitations / notification bell (declared before <uuid:pk> for clarity).
    path("groups/invitations/", views.MyInvitationsView.as_view(), name="group-invitations"),
    path(
        "groups/invitations/<uuid:pk>/accept/",
        views.InvitationAcceptView.as_view(),
        name="group-invitation-accept",
    ),
    path(
        "groups/invitations/<uuid:pk>/decline/",
        views.InvitationDeclineView.as_view(),
        name="group-invitation-decline",
    ),
    # Open search + self-service join (declared before <uuid:pk>).
    path("groups/search/", views.GroupSearchView.as_view(), name="group-search"),
    # Group CRUD + membership.
    path("groups/", views.GroupListCreateView.as_view(), name="group-list-create"),
    path("groups/<uuid:pk>/", views.GroupDetailView.as_view(), name="group-detail"),
    path(
        "groups/<uuid:pk>/public/",
        views.GroupPublicProfileView.as_view(),
        name="group-public-profile",
    ),
    path("groups/<uuid:pk>/avatar/", views.GroupAvatarView.as_view(), name="group-avatar"),
    path("groups/<uuid:pk>/invite/", views.GroupInviteView.as_view(), name="group-invite"),
    path("groups/<uuid:pk>/join/", views.GroupJoinView.as_view(), name="group-join"),
    path("groups/<uuid:pk>/leave/", views.GroupLeaveView.as_view(), name="group-leave"),
    path(
        "groups/<uuid:pk>/members/<uuid:user_id>/",
        views.GroupKickView.as_view(),
        name="group-kick",
    ),
    path(
        "groups/<uuid:pk>/donations/",
        views.GroupDonationsView.as_view(),
        name="group-donations",
    ),
    # Public group leaderboard.
    path("leaderboard/groups/", views.GroupLeaderboardView.as_view(), name="group-leaderboard"),
]
