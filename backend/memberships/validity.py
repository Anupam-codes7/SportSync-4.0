import calendar
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from .models import MembershipPrice, Subscription


def resolve_anchor_zone(venue=None):
    tz_name = venue.time_zone if venue is not None else settings.TIME_ZONE
    try:
        return ZoneInfo(tz_name)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise ValidationError({"venue": "Invalid anchor time zone for subscription validity."}) from error


def ensure_aware_utc(moment):
    if moment is None:
        return timezone.now().astimezone(UTC)
    if timezone.is_naive(moment):
        raise ValidationError("Subscription timestamps must be timezone-aware.")
    return moment.astimezone(UTC)


def add_calendar_months(local_dt, months):
    total_months = (local_dt.year * 12 + (local_dt.month - 1)) + months
    year, zero_based_month = divmod(total_months, 12)
    month = zero_based_month + 1
    max_day = calendar.monthrange(year, month)[1]
    day = min(local_dt.day, max_day)
    return local_dt.replace(year=year, month=month, day=day)


def compute_validity_window(starts_at, interval, venue=None):
    start_utc = ensure_aware_utc(starts_at)
    zone = resolve_anchor_zone(venue)
    local_start = start_utc.astimezone(zone)

    if interval == MembershipPrice.Interval.MONTHLY:
        local_end = add_calendar_months(local_start, 1)
    elif interval == MembershipPrice.Interval.ANNUAL:
        local_end = add_calendar_months(local_start, 12)
    else:
        raise ValidationError({"interval": "Unsupported billing interval."})

    end_utc = local_end.astimezone(UTC)
    if end_utc <= start_utc:
        raise ValidationError({"ends_at": "Computed validity end must be strictly after start."})
    return start_utc, end_utc, zone.key


def resolve_subscription_status(subscription, at=None):
    moment = ensure_aware_utc(at)
    status = subscription.status
    if status in (Subscription.Status.SCHEDULED, Subscription.Status.ACTIVE) and moment >= subscription.ends_at:
        return Subscription.Status.EXPIRED
    if status == Subscription.Status.SCHEDULED and moment >= subscription.starts_at:
        return Subscription.Status.ACTIVE
    return status


def is_subscription_active(subscription, at=None):
    moment = ensure_aware_utc(at)
    return (
        resolve_subscription_status(subscription, at=moment) == Subscription.Status.ACTIVE
        and subscription.starts_at <= moment < subscription.ends_at
    )


def active_subscriptions_filter(at=None):
    moment = ensure_aware_utc(at)
    return Q(
        status__in=[Subscription.Status.ACTIVE, Subscription.Status.SCHEDULED],
        starts_at__lte=moment,
        ends_at__gt=moment,
    )


def current_or_scheduled_filter(at=None):
    moment = ensure_aware_utc(at)
    return Q(
        status__in=[Subscription.Status.ACTIVE, Subscription.Status.SCHEDULED],
        ends_at__gt=moment,
    )
