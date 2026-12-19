from django.urls import path

from . import google_views, mfa, token_views, views


urlpatterns = [
    path("mfa/", mfa.challenge, name="identity-mfa"),
    path("session/", views.session, name="identity-session"),
    path("register/", views.register, name="identity-register"),
    path("email/resend/", views.register, name="identity-resend"),
    path("email/verify/", views.verify_email, name="identity-verify"),
    path("login/", views.sign_in, name="identity-login"),
    path("logout/", views.sign_out, name="identity-logout"),
    path("profile/", views.profile, name="identity-profile"),
    path("password/forgot/", views.forgot_password, name="identity-forgot"),
    path("password/reset/", views.reset_password, name="identity-reset"),
    path("reauthenticate/", views.reauthenticate, name="identity-reauthenticate"),
    path("venues/<slug:slug>/access/", views.venue_access, name="identity-venue-access"),
    path("google/challenge/", google_views.challenge, name="identity-google-challenge"),
    path("google/sign-in/", token_views.google_sign_in, name="identity-google-sign-in"),
    path("google/verify-email/", google_views.verify_email, name="identity-google-verify-email"),
    path("google/link/", google_views.link, name="identity-google-link"),
    path("google/unlink/", google_views.unlink, name="identity-google-unlink"),
    path("password/add/start/", google_views.start_password, name="identity-add-password-start"),
    path("password/add/complete/", google_views.complete_password, name="identity-add-password-complete"),
]
