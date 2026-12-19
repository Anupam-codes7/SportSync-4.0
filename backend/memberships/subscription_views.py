import re

from django.conf import settings
from config.workflow_policy import synthetic_data_visible
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone

from accounts.security import api_error
from accounts.views import InvalidInput, endpoint
from catalogue.models import Venue

from .models import Subscription
from .subscription_service import customer_eligible
from .validity import (
    active_subscriptions_filter,
    is_subscription_active,
    resolve_subscription_status,
)


def customer_error(request):
    if not customer_eligible(request.user):
        return api_error("customer_required", "A verified customer account is required.", 403)
    return None


def subscription_not_found():
    return api_error("subscription_not_found", "Subscription unavailable.", 404)


def subscription_payload(subscription, *, at=None):
    moment = at or timezone.now()
    snapshot = subscription.terms_snapshot or {}
    venue = subscription.venue
    scope = snapshot.get("scope") or (
        {"type": "venue", "venue": {"slug": venue.slug, "name": venue.name}}
        if venue is not None
        else {"type": "global", "venue": None}
    )
    renewed_from = getattr(subscription, "renewed_from", None)
    renewed_to = getattr(subscription, "renewed_to", None)
    effective = resolve_subscription_status(subscription, at=moment)
    active_now = is_subscription_active(subscription, at=moment)
    cancelled = effective == Subscription.Status.CANCELLED
    suspended = effective == Subscription.Status.SUSPENDED

    return {
        "reference": subscription.reference,
        "status": effective,
        "isActive": active_now,
        "plan": {
            "slug": snapshot.get("planSlug", subscription.plan.slug),
            "version": snapshot.get("versionNumber", subscription.plan_version.number),
            "name": snapshot.get("name", subscription.plan_version.name),
            "tier": snapshot.get("tier", subscription.plan_version.tier),
            "appearance": snapshot.get("appearance", subscription.plan_version.appearance),
        },
        "scope": scope,
        "interval": subscription.interval,
        "currency": subscription.currency,
        "agreedAmountMinor": subscription.agreed_amount_minor,
        "startsAt": subscription.starts_at.isoformat(),
        "endsAt": subscription.ends_at.isoformat(),
        "timeZone": snapshot.get(
            "timeZone",
            venue.time_zone if venue is not None else settings.TIME_ZONE,
        ),
        "provenance": subscription.provenance,
        "orderReference": subscription.order_reference or None,
        "renewedFromReference": renewed_from.reference if renewed_from is not None else None,
        "renewedToReference": renewed_to.reference if renewed_to is not None else None,
        "suspendedAt": subscription.suspended_at.isoformat() if suspended and subscription.suspended_at else None,
        "suspensionReason": subscription.suspension_reason if suspended else "",
        "cancelledAt": subscription.cancelled_at.isoformat() if cancelled and subscription.cancelled_at else None,
        "cancellationReason": subscription.cancellation_reason if cancelled else "",
        "benefits": snapshot.get("benefits", []),
        "createdAt": subscription.created_at.isoformat(),
    }


def owner_queryset(user):
    return (
        Subscription.objects.filter(customer=user)
        .select_related("plan", "plan_version", "venue", "renewed_from", "renewed_to")
        .order_by("-starts_at", "-pk")
    )


def filter_by_effective_status(qs, status_filter, now):
    if status_filter == Subscription.Status.ACTIVE:
        return qs.filter(active_subscriptions_filter(now))
    if status_filter == Subscription.Status.SCHEDULED:
        return qs.filter(status=Subscription.Status.SCHEDULED, starts_at__gt=now, ends_at__gt=now)
    if status_filter == Subscription.Status.EXPIRED:
        return qs.filter(
            Q(status=Subscription.Status.EXPIRED)
            | Q(status__in=[Subscription.Status.ACTIVE, Subscription.Status.SCHEDULED], ends_at__lte=now)
        )
    if status_filter in (Subscription.Status.SUSPENDED, Subscription.Status.CANCELLED):
        return qs.filter(status=status_filter)
    return qs


@endpoint("GET", verified=True)
def subscriptions(request, payload):
    denied = customer_error(request)
    if denied:
        return denied

    status_filter = request.GET.get("status", "")
    if status_filter and status_filter not in Subscription.Status.values:
        raise InvalidInput({"status": ["Use scheduled, active, expired, suspended, or cancelled."]})

    try:
        limit = int(request.GET.get("limit", 24))
        offset = int(request.GET.get("offset", 0))
        if not 1 <= limit <= 50 or not 0 <= offset <= 100_000:
            raise ValueError
    except ValueError:
        raise InvalidInput({"pagination": ["Use limit 1–50 and offset 0–100000."]}) from None

    now = timezone.now()
    items = filter_by_effective_status(owner_queryset(request.user), status_filter, now)
    total = items.count()
    return JsonResponse(
        {
            "subscriptions": [subscription_payload(item, at=now) for item in items[offset : offset + limit]],
            "count": total,
            "nextOffset": offset + limit if offset + limit < total and offset + limit <= 100_000 else None,
            "previousOffset": max(0, offset - limit) if offset else None,
        }
    )


@endpoint("GET", verified=True)
def current_subscription(request, payload):
    denied = customer_error(request)
    if denied:
        return denied

    venue_slug = request.GET.get("venue", "").strip()
    qs = owner_queryset(request.user)
    if venue_slug:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", venue_slug) or len(venue_slug) > 50:
            raise InvalidInput({"venue": ["Enter a valid venue slug."]})
        visible_venues = Venue.objects.filter(is_published=True)
        if not synthetic_data_visible():
            visible_venues = visible_venues.filter(is_synthetic=False)
        venue = visible_venues.filter(slug=venue_slug).first()
        if venue is None:
            return api_error("venue_not_found", "Venue unavailable.", 404)
        qs = qs.filter(Q(venue__isnull=True) | Q(venue=venue))

    now = timezone.now()
    active_item = qs.filter(active_subscriptions_filter(now)).order_by("-ends_at", "-pk").first()
    scheduled_item = (
        qs.filter(status=Subscription.Status.SCHEDULED, starts_at__gt=now, ends_at__gt=now)
        .order_by("starts_at", "pk")
        .first()
    )

    return JsonResponse(
        {
            "subscription": subscription_payload(active_item, at=now) if active_item is not None else None,
            "scheduledRenewal": (
                subscription_payload(scheduled_item, at=now) if scheduled_item is not None else None
            ),
            "hasActiveMembership": active_item is not None,
        }
    )


@endpoint("GET", verified=True)
def detail(request, payload, reference):
    denied = customer_error(request)
    if denied:
        return denied
    if not re.fullmatch(r"SUB-[0-9A-F]{31}", reference):
        return subscription_not_found()
    item = owner_queryset(request.user).filter(reference=reference).first()
    return JsonResponse(subscription_payload(item)) if item is not None else subscription_not_found()
