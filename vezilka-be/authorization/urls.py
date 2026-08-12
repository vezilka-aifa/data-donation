from django.urls import path

from . import views
from . import views_extension

urlpatterns = [
    path("register/", views.UserRegistrationListView.as_view(), name="user-register"),
    # Browser-extension sign-in: mint (Bearer) / body-based refresh / revoke.
    path(
        "extension/token/",
        views_extension.ExtensionTokenMintView.as_view(),
        name="extension-token-mint",
    ),
    path(
        "extension/token/refresh/",
        views_extension.ExtensionTokenRefreshView.as_view(),
        name="extension-token-refresh",
    ),
    path(
        "extension/token/revoke/",
        views_extension.ExtensionTokenRevokeView.as_view(),
        name="extension-token-revoke",
    ),
    path("auth/google/", views.GoogleAuthView.as_view(), name="auth-google"),
    path("auth/facebook/", views.FacebookAuthView.as_view(), name="auth-facebook"),
    path(
        "auth/email/cancel-claim/",
        views.CancelClaimView.as_view(),
        name="email-cancel-claim",
    ),
    path(
        "auth/password-reset/request/",
        views.PasswordResetRequestView.as_view(),
        name="password-reset-request",
    ),
    path(
        "auth/password-reset/confirm/",
        views.PasswordResetConfirmView.as_view(),
        name="password-reset-confirm",
    ),
    path(
        "auth/email/confirm/",
        views.EmailConfirmView.as_view(),
        name="email-confirm",
    ),
    path(
        "auth/email/resend-confirmation/",
        views.ResendConfirmationView.as_view(),
        name="email-confirmation-resend",
    ),
    path("token/", views.CustomTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path(
        "token/refresh/",
        views.CustomTokenRefreshView.as_view(),
        name="token_refresh",
    ),
    path("token/blacklist/", views.LogoutView.as_view(), name="token_blacklist"),
    path("users/me/", views.UserListView.as_view(), name="user-submissions"),
    path(
        "users/me/contributions/",
        views.UserContributionsView.as_view(),
        name="user-contributions",
    ),
    path(
        "users/me/change-password/",
        views.ChangePasswordView.as_view(),
        name="password-change",
    ),
    path(
        "users/me/set-password/",
        views.SetPasswordView.as_view(),
        name="password-set",
    ),
    path(
        "users/me/set-email/",
        views.SetEmailView.as_view(),
        name="email-set",
    ),
    path(
        "users/me/set-municipality/",
        views.SetMunicipalityView.as_view(),
        name="municipality-set",
    ),
    path(
        "users/me/avatar/",
        views.UserAvatarView.as_view(),
        name="user-avatar",
    ),
    path(
        "users/me/skip-signup-completion/",
        views.SkipSignupCompletionView.as_view(),
        name="signup-completion-skip",
    ),
    path(
        "users/me/finish-onboarding/",
        views.FinishOnboardingView.as_view(),
        name="onboarding-finish",
    ),
    path(
        "auth/social-accounts/google/",
        views.SocialAccountGoogleView.as_view(),
        name="social-account-google",
    ),
    path(
        "auth/social-accounts/facebook/",
        views.SocialAccountFacebookView.as_view(),
        name="social-account-facebook",
    ),
    path(
        "users/by-username/<str:username>/contributions/",
        views.UserPublicContributionsView.as_view(),
        name="user-public-contributions",
    ),
    path(
        "users/by-username/<str:username>/public/",
        views.UserPublicProfileView.as_view(),
        name="user-public-profile",
    ),
    path("users/<uuid:key>/", views.UserDetailView.as_view(), name="user-detail"),
    path("admin/users/", views.UserAdminListView.as_view(), name="admin-user-list"),
    path(
        "admin/users/<uuid:key>/",
        views.UserAdminDetailView.as_view(),
        name="admin-user-detail",
    ),
]
