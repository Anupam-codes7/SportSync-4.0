import re

from django.http import JsonResponse
from django.utils import timezone

from accounts.security import api_error
from accounts.views import InvalidInput, endpoint, text_field, throttled

from .pass_service import (
    AthletePassError,
    athlete_display_name,
    issue_athlete_pass,
    rotate_athlete_pass,
    verify_athlete_pass,
)
from .subscription_service import customer_eligible


def customer_error(request):
    if not customer_eligible(request.user):
        return api_error("customer_required", "A verified customer account is required.", 403)
    return None


def pass_payload(athlete_pass, raw_token, *, at=None):
    moment = at or timezone.now()
    subscription = athlete_pass.subscription
    snapshot = subscription.terms_snapshot or {}
    venue = athlete_pass.venue

    return {
        "reference": athlete_pass.reference,
        "status": athlete_pass.effective_status(at=moment),
        "isValid": athlete_pass.is_valid_now(at=moment),
        "token": raw_token,
        "tokenPreview": athlete_pass.token_preview,
        "subscriptionReference": subscription.reference,
        "athlete": {
            "name": athlete_display_name(athlete_pass.customer),
        },
        "plan": {
            "slug": snapshot.get("planSlug", subscription.plan.slug),
            "version": snapshot.get("versionNumber", subscription.plan_version.number),
            "name": snapshot.get("name", subscription.plan_version.name),
            "tier": snapshot.get("tier", subscription.plan_version.tier),
            "appearance": snapshot.get("appearance", subscription.plan_version.appearance),
        },
        "scope": (
            {"type": "venue", "venue": {"slug": venue.slug, "name": venue.name}}
            if venue is not None
            else {"type": "global", "venue": None}
        ),
        "validFrom": subscription.starts_at.isoformat(),
        "validUntil": subscription.ends_at.isoformat(),
        "issuedAt": athlete_pass.issued_at.isoformat(),
        "verificationCount": athlete_pass.verification_count,
        "lastVerifiedAt": athlete_pass.last_verified_at.isoformat() if athlete_pass.last_verified_at else None,
        "benefits": snapshot.get("benefits", []),
    }


@endpoint("GET", verified=True)
def current_pass(request, payload):
    denied = customer_error(request)
    if denied:
        return denied

    venue_slug = request.GET.get("venue", "").strip()
    if venue_slug:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", venue_slug) or len(venue_slug) > 50:
            raise InvalidInput({"venue": ["Enter a valid venue slug."]})

    try:
        athlete_pass, raw_token, _ = issue_athlete_pass(
            customer_id=request.user.pk,
            venue_slug=venue_slug or None,
        )
    except AthletePassError as error:
        if error.code == "active_membership_required":
            return JsonResponse({"pass": None, "hasActivePass": False}, status=200)
        return api_error(
            error.code,
            str(error),
            error.status,
            retry_after=1 if error.code == "subscription_busy" else None,
        )

    return JsonResponse(
        {
            "pass": pass_payload(athlete_pass, raw_token),
            "hasActivePass": True,
        },
        status=200,
    )


@endpoint("POST", verified=True)
def rotate_pass(request, payload, reference):
    denied = customer_error(request)
    if denied:
        return denied

    if not re.fullmatch(r"PASS-[0-9A-F]{30}", reference):
        return api_error("pass_not_found", "Athlete pass unavailable.", 404)

    limited = throttled(request, "pass_rotate", str(request.user.pk), account_limit=12)
    if limited:
        return limited

    try:
        replacement, raw_token = rotate_athlete_pass(
            customer_id=request.user.pk,
            pass_reference=reference,
        )
    except AthletePassError as error:
        return api_error(
            error.code,
            str(error),
            error.status,
            retry_after=1 if error.code == "subscription_busy" else None,
        )

    return JsonResponse({"pass": pass_payload(replacement, raw_token)}, status=200)


@endpoint("POST", verified=True, fields=("token", "venueSlug"))
def verify_pass(request, payload):
    token = text_field(payload, "token", maximum=128)
    venue_slug = text_field(payload, "venueSlug", maximum=50).lower()
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", venue_slug):
        raise InvalidInput({"venueSlug": ["Enter a valid venue slug."]})

    limited = throttled(request, "pass_verify", str(request.user.pk), account_limit=120, ip_limit=240)
    if limited:
        return limited

    try:
        result = verify_athlete_pass(
            token=token,
            venue_slug=venue_slug,
            verifier=request.user,
        )
    except AthletePassError as error:
        return api_error(
            error.code,
            str(error),
            error.status,
            retry_after=1 if error.code == "subscription_busy" else None,
        )

    return JsonResponse(result, status=200)
