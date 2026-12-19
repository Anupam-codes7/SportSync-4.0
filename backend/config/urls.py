from django.contrib import admin
from django.urls import include, path
from accounts import google_views, token_views, views as identity_views
from .health import liveness, readiness

admin.site.site_header = "SportSync administration"
admin.site.site_title = "SportSync admin"
admin.site.index_title = "Platform records"

urlpatterns = [
    path("healthz/", readiness),
    path("api/health/", liveness),
    path("api/health/database/", readiness),
    path("api/auth/google/", token_views.google_sign_in),
    path("api/auth/google/challenge/", google_views.challenge),
    path("api/auth/logout/", identity_views.sign_out),
    path("api/auth/me/", token_views.me),
    path("api/auth/token/refresh/", token_views.refresh),
    path("api/auth/token/verify/", token_views.verify),
    path("admin/", admin.site.urls),
    path("api/v1/auth/", include("accounts.urls")),
    path("api/v1/reservations/", include("reservations.urls")),
    path("api/v1/subscriptions/", include("memberships.subscription_urls")),
    path("api/v1/passes/", include("memberships.pass_urls")),
    path("api/v1/orders/", include("commerce.urls")),
    path("api/v1/sales/", include("commerce.sales_urls")),
    path("api/v1/coaching/", include("coaching.urls")),
    path("api/v1/equipment/", include("equipment.urls")),
    path("api/v1/progress/me/", include("athlete_progress.urls")),
    path("api/v1/events/", include("sports_events.urls")),
    path("api/v1/dashboard/", include("accounts.dashboard")),
    path("api/v1/analytics/", include("reporting.urls")),
    path("api/v1/", include("catalogue.club_views")),
    path("api/v1/", include("memberships.urls")),
    path("api/v1/", include("catalogue.urls")),
]
