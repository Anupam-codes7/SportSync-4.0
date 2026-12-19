import logging
import time
from datetime import datetime, timedelta, timezone

import jwt
from django.conf import settings
from django.contrib.auth import SESSION_KEY, logout
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db import DatabaseError, transaction
from django.db.models import F, Q
from django.dispatch import receiver
from django.http import HttpResponse, JsonResponse
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import salted_hmac
from config.workflow_policy import production_workflows_enabled, synthetic_data_visible, workflows_enabled

from . import api_tokens
from .models import AuthRateBucket, User, VenueRoleAssignment


CUSTOMER_AGE = 7 * 24 * 60 * 60
PRIVILEGED_AGE = 8 * 60 * 60
PRIVILEGED_IDLE = 15 * 60
FRESH_PROOF_AGE = 5 * 60
logger = logging.getLogger(__name__)
WORKFLOW_API_PREFIXES = ("/api/v1/club-owner/", "/api/v1/club-review/", "/api/v1/reservations/", "/api/v1/subscriptions/", "/api/v1/passes/", "/api/v1/orders/", "/api/v1/sales/", "/api/v1/coaching/staff/", "/api/v1/coaching/me/", "/api/v1/coaching/training/", "/api/v1/equipment/staff/", "/api/v1/equipment/me/", "/api/v1/progress/me/", "/api/v1/events/staff/", "/api/v1/events/me/", "/api/v1/dashboard/", "/api/v1/analytics/")
PRIVATE_API_PREFIXES = ("/api/auth/", "/api/v1/auth/", *WORKFLOW_API_PREFIXES)
EMAIL_PROOF_VIEWS = {
    "identity-register", "identity-resend", "identity-verify", "identity-forgot",
    "identity-reset", "identity-google-verify-email", "identity-add-password-start",
    "identity-add-password-complete",
}


def active_roles(user):
    roles = user.venue_roles.filter(revoked_at__isnull=True).filter(
        Q(venue__marketplace_owner__isnull=True) | Q(venue__is_published=True),
    )
    return roles if synthetic_data_visible() else roles.filter(venue__is_synthetic=False)


def club_admin_roles(user):
    return active_roles(user).filter(venue__marketplace_owner_id=user.pk, role=VenueRoleAssignment.Role.ADMIN)


def lock_accounts(*ids):
    accounts = User.objects.select_for_update().filter(pk__in=ids).order_by("pk")
    return {account.pk: account for account in accounts}


def is_privileged(user):
    return user.is_staff or user.is_superuser or user.venue_roles.filter(revoked_at__isnull=True).exists()


def can_act_as_athlete(user):
    return (user.is_authenticated and user.is_active and user.email_verified_at is not None
            and not (user.is_staff or user.is_superuser)
            and not user.venue_roles.filter(revoked_at__isnull=True).exclude(
                venue__marketplace_owner_id=user.pk, role=VenueRoleAssignment.Role.ADMIN,
            ).exists())


def venue_is_allowed(user, venue, allowed_roles):
    if not (user.is_authenticated and user.is_active and user.email_verified_at):
        return False
    return user.is_superuser or active_roles(user).filter(venue=venue, role__in=allowed_roles).exists()


def api_error(code, message, status, *, fields=None, retry_after=None):
    payload = {"code": code, "message": message}
    if fields:
        payload["fields"] = fields
    response = JsonResponse(payload, status=status)
    if retry_after is not None:
        response["Retry-After"] = str(retry_after)
    add_never_cache_headers(response)
    return response


def rate_limit(request, action, identifier="", *, account_limit=8, ip_limit=60, window=900):
    now = int(time.time())
    end = (now // window + 1) * window
    scopes = [("ip", request.META.get("REMOTE_ADDR", "unknown"), ip_limit)]
    if identifier:
        scopes.append(("account", identifier, account_limit))
    for kind, value, maximum in scopes:
        key = salted_hmac(
            "sportsync.accounts.rate", f"{action}:{kind}:{end}:{value}", algorithm="sha256"
        ).hexdigest()
        with transaction.atomic():
            bucket, _ = AuthRateBucket.objects.get_or_create(
                key=key, defaults={"expires_at": datetime.fromtimestamp(end, tz=timezone.utc)}
            )
            allowed = AuthRateBucket.objects.filter(pk=bucket.pk, count__lt=maximum).update(
                count=F("count") + 1
            )
        if not allowed:
            return end - now
    return None


@receiver(user_logged_in)
def set_session_policy(sender, request, user, **kwargs):
    now = int(time.time())
    privileged = is_privileged(user)
    request.session["identity_started_at"] = now
    request.session["identity_privileged"] = privileged
    request.session.pop("identity_fresh_until", None)
    request.session.pop("privileged_mfa_user", None)
    request.session.pop("mfa_pending", None)
    request.session.pop("mfa_admin_return", None)
    if privileged:
        request.session["identity_last_seen"] = now
    request.session.set_expiry(
        datetime.fromtimestamp(now, tz=timezone.utc)
        + timedelta(seconds=PRIVILEGED_AGE if privileged else CUSTOMER_AGE)
    )


@receiver(user_logged_out)
def revoke_api_access(sender, request, **kwargs):
    if request is not None:
        api_tokens.revoke_session(request)


class IdentitySessionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if path in {"/healthz/", "/api/health/", "/api/health/database/"}:
            return self.get_response(request)
        if path.startswith(WORKFLOW_API_PREFIXES) and not workflows_enabled():
            return api_error("identity_unavailable", "Account services are unavailable.", 503)
        if not settings.IDENTITY_LOCAL_ENABLED:
            if path.startswith(PRIVATE_API_PREFIXES) and not settings.IDENTITY_PRODUCTION_ENABLED:
                return api_error("identity_unavailable", "Account services are unavailable.", 503)
            if not settings.IDENTITY_PRODUCTION_ENABLED and (path == "/admin" or path.startswith("/admin/")):
                return HttpResponse("Administration is unavailable.", status=503)
        if SESSION_KEY in request.session:
            self.enforce_session(request)
        if (settings.PRIVILEGED_MFA_REQUIRED and request.user.is_authenticated and is_privileged(request.user)
                and request.session.get("privileged_mfa_user") != request.user.pk):
            from .mfa import MFA_PATH
            if path not in {MFA_PATH, "/api/v1/auth/logout/", "/api/auth/logout/", "/admin/logout/"}:
                if path.startswith("/api/"):
                    return api_error("mfa_required", "Complete verification to continue.", 403)
                from django.shortcuts import redirect
                if path == "/admin" or path.startswith("/admin/"):
                    request.session["mfa_admin_return"] = True
                return redirect(MFA_PATH)
        if (path == "/admin" or path.startswith("/admin/")) and request.user.is_staff:
            if not (request.user.is_superuser and request.user.email_verified_at):
                return HttpResponse("Administration requires a verified platform administrator.", status=403)
        if path.startswith(WORKFLOW_API_PREFIXES):
            token = api_tokens.bearer_value(request)
            if token is not None:
                try:
                    request.user = api_tokens.authenticate_access(request, token)
                except jwt.InvalidTokenError:
                    response = api_error("invalid_access", "The access token is invalid or expired.", 401)
                    response["WWW-Authenticate"] = "Bearer"
                    return response
                except DatabaseError:
                    return api_error("identity_unavailable", "Account services are temporarily unavailable.", 503)
        response = self.get_response(request)
        if path.startswith(PRIVATE_API_PREFIXES):
            add_never_cache_headers(response)
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        path = request.path_info
        if (production_workflows_enabled() and request.method not in {"GET", "HEAD", "OPTIONS"}
                and path.startswith(("/api/v1/orders/", "/api/v1/sales/orders/", "/api/v1/sales/payments/",
                                     "/api/v1/sales/refunds/", "/api/v1/sales/reconciliations/"))):
            return api_error("financial_writes_unavailable", "Financial changes are unavailable.", 503)
        if settings.IDENTITY_PRODUCTION_ENABLED and request.resolver_match.url_name in EMAIL_PROOF_VIEWS:
            return api_error("email_unavailable", "Email account services are unavailable.", 503)
        if request.path_info == "/admin/login/" and request.method == "POST":
            email = User.objects.normalize_email(request.POST.get("username", ""))
            retry = rate_limit(request, "login", email)
            if retry:
                return HttpResponse("Try again later.", status=429, headers={"Retry-After": retry})
        return None

    def process_exception(self, request, exception):
        path = request.path_info
        if not path.startswith(PRIVATE_API_PREFIXES) and path != "/admin/login/":
            return None
        # Local debug pages can expose request and stack data from failed auth requests.
        logger.error("Identity request failed (%s).", type(exception).__name__)
        if path.startswith(("/api/auth/google/", "/api/v1/auth/google/", "/api/v1/auth/password/add/")):
            return api_error("google_unavailable", "Google account services are temporarily unavailable.", 503)
        if path == "/admin/login/":
            response = HttpResponse("Administration is temporarily unavailable.", status=503)
            add_never_cache_headers(response)
            return response
        return api_error("identity_unavailable", "Account services are temporarily unavailable.", 503)

    @staticmethod
    def enforce_session(request):
        user = request.user
        if not user.is_authenticated:
            logout(request)
            return
        session = request.session
        now = int(time.time())
        privileged = is_privileged(user)
        maximum = PRIVILEGED_AGE if privileged else CUSTOMER_AGE
        started = session.get("identity_started_at", 0)
        if (
            now >= started + maximum
            or privileged != session.get("identity_privileged")
            or privileged and now >= session.get("identity_last_seen", 0) + PRIVILEGED_IDLE
        ):
            logout(request)
        elif privileged:
            session["identity_last_seen"] = now
