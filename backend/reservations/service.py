import hashlib
import json
import time
from collections import defaultdict
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import wraps
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from config.workflow_policy import synthetic_data_visible
from django.contrib.auth import get_user_model
from django.db import OperationalError, connection, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from accounts.security import can_act_as_athlete
from catalogue.availability import interval_schedule_issue, operating_periods, schedule_slots
from catalogue.models import Facility
from coaching.models import TrainingEnrolment, TrainingSession

from .models import Reservation, ReservationRequest


class ReservationError(Exception):
    def __init__(self, code, message, status):
        super().__init__(message)
        self.code = code
        self.status = status


class InventoryConflict(Exception):
    pass


TRANSIENT_LOCK_ERRORS = {1205, 1213}


@contextmanager
def inventory_lock_budget():
    # Scope the InnoDB row-lock timeout to this operation and restore it for pooled connections.
    with connection.cursor() as cursor:
        cursor.execute("SELECT @@SESSION.innodb_lock_wait_timeout")
        previous = cursor.fetchone()[0]
        cursor.execute("SET SESSION innodb_lock_wait_timeout = 1")
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SET SESSION innodb_lock_wait_timeout = %s", [previous])


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def customer_eligible(user):
    return can_act_as_athlete(user)


def public_facility(facility):
    return (
        facility.is_published and facility.is_active and facility.venue.is_published
        and (not facility.venue.is_synthetic or synthetic_data_visible())
    )


def within_booking_window(start, zone, now):
    last_day = now.astimezone(zone).date() + timedelta(days=settings.RESERVATION_ADVANCE_DAYS)
    # Reject extreme input before conversion near datetime's representable limits.
    return (
        now + timedelta(minutes=settings.RESERVATION_NOTICE_MINUTES) <= start
        <= now + timedelta(days=settings.RESERVATION_ADVANCE_DAYS + 2)
        and start.astimezone(zone).date() <= last_day
    )


def confirmed_intervals(facility, start, end):
    return Reservation.objects.filter(
        facility=facility, status=Reservation.Status.CONFIRMED, starts_at__lt=end, ends_at__gt=start,
    )


def training_intervals(facility, start, end):
    return TrainingSession.objects.filter(
        facility=facility, status=TrainingSession.Status.SCHEDULED, starts_at__lt=end, ends_at__gt=start,
    )


def confirmed_training_commitments(customer, start, end):
    return TrainingEnrolment.objects.filter(
        customer=customer, status=TrainingEnrolment.Status.CONFIRMED, session__status=TrainingSession.Status.SCHEDULED,
        session__starts_at__lt=end, session__ends_at__gt=start,
    )


def committed_operation(operation):
    @wraps(operation)
    def run(*args, **kwargs):
        with inventory_lock_budget():
            for delay in (.05, .15, None):
                try:
                    with transaction.atomic(durable=True):
                        result = operation(*args, **kwargs)
                    return result
                except OperationalError as error:
                    if not error.args or error.args[0] not in TRANSIENT_LOCK_ERRORS:
                        raise
                    if delay is None:
                        raise ReservationError("reservation_busy", "The reservation service is busy. Try again.", 503) from None
                    time.sleep(delay)
    return run


def lock_customer(user):
    current = get_user_model().objects.select_for_update().filter(pk=user.pk).first()
    if current is None or not constant_time_compare(current.get_session_auth_hash(), user.get_session_auth_hash()):
        raise ReservationError("authentication_required", "Sign in to continue.", 401)
    if not customer_eligible(current):
        raise ReservationError("customer_required", "A verified customer account is required.", 403)
    return current


def reservation_payload(reservation, *, original_confirmation=False):
    cancelled = not original_confirmation and reservation.status == Reservation.Status.CANCELLED
    return {
        **reservation.confirmation,
        "reference": reservation.reference,
        "status": Reservation.Status.CANCELLED if cancelled else Reservation.Status.CONFIRMED,
        "startsAt": reservation.starts_at.isoformat(),
        "endsAt": reservation.ends_at.isoformat(),
        "createdAt": reservation.created_at.isoformat(),
        "cancelUntil": reservation.cancel_until.isoformat(),
        "cancelledAt": reservation.cancelled_at.isoformat() if cancelled else None,
        "cancellationReason": reservation.cancellation_reason if cancelled else "",
    }


def request_record(customer, operation, key, payload):
    identity = {"customer": customer, "operation": operation, "key_digest": digest(key or "")}
    payload_digest = digest(json.dumps(payload, sort_keys=True))
    existing = ReservationRequest.objects.select_related("reservation").filter(**identity).first() if key else None
    if existing:
        if existing.reservation.customer_id != customer.pk:
            raise ReservationError("reservation_not_found", "Reservation unavailable.", 404)
        if existing.payload_digest != payload_digest:
            raise ReservationError("idempotency_conflict", "This key was already used with different input.", 409)
    return identity | {"payload_digest": payload_digest}, existing


@committed_operation
def create_reservation(user, venue_slug, facility_slug, start, key):
    from sports_events.availability import customer_events, facility_events
    customer = lock_customer(user)
    record, existing = request_record(customer, ReservationRequest.Operation.CREATE, key, {
        "venueSlug": venue_slug, "facilitySlug": facility_slug, "startsAt": start.isoformat(),
    })
    if existing:
        return reservation_payload(existing.reservation, original_confirmation=True), True

    # Lock only the facility row. The venue is read after locking inventory.
    resource_id = Facility.objects.filter(venue__slug=venue_slug, slug=facility_slug).values_list("pk", flat=True).first()
    facility = Facility.objects.select_for_update().filter(pk=resource_id).first() if resource_id else None
    if not facility or facility.slug.lower() != facility_slug or facility.venue.slug.lower() != venue_slug or not public_facility(facility):
        raise ReservationError("facility_not_found", "Facility unavailable.", 404)
    try:
        zone = ZoneInfo(facility.venue.time_zone)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise ReservationError("schedule_unavailable", "The facility schedule is unavailable.", 503) from error
    now = timezone.now()
    if not within_booking_window(start, zone, now):
        raise ReservationError("booking_window", "The start is outside the booking window or minimum notice.", 400)
    day = start.astimezone(zone).date()
    periods = operating_periods(facility, day)
    end = dict(schedule_slots(facility, day, zone, periods, now)).get(start)
    if end is None:
        raise ReservationError("slot_ineligible", "Choose a current schedule-eligible slot.", 409)
    if confirmed_intervals(facility, start, end).exists():
        raise ReservationError("slot_occupied", "Another reservation occupies this time.", 409)
    if training_intervals(facility, start, end).exists() or facility_events(facility, start, end).exists():
        raise ReservationError("slot_occupied", "This time is occupied.", 409)
    # The account row is locked before inventory, including across different facilities.
    if Reservation.objects.filter(customer=customer, status=Reservation.Status.CONFIRMED,
                                  starts_at__lt=end, ends_at__gt=start).exists():
        raise ReservationError("reservation_conflict", "You already have a reservation that overlaps this time.", 409)
    if confirmed_training_commitments(customer, start, end).exists():
        raise ReservationError("training_conflict", "A confirmed training session overlaps this time.", 409)
    if customer_events(customer, start, end).exists():
        raise ReservationError("event_conflict", "A confirmed event overlaps this time.", 409)
    result = Reservation.objects.create(
        reference="SS-" + uuid4().hex.upper(), customer=customer, facility=facility, starts_at=start, ends_at=end,
        cancel_until=start - timedelta(minutes=settings.RESERVATION_CANCELLATION_MINUTES),
        confirmation={
            "venue": {"slug": facility.venue.slug, "name": facility.venue.name},
            "facility": {"slug": facility.slug, "name": facility.name},
            "timeZone": zone.key, "date": day.isoformat(),
            "localStartsAt": start.astimezone(zone).isoformat(), "localEndsAt": end.astimezone(zone).isoformat(),
        },
    )
    ReservationRequest.objects.create(**record, reservation=result)
    return reservation_payload(result), False


@committed_operation
def cancel_reservation(user, reference, reason, key):
    customer = lock_customer(user)
    record, existing = request_record(customer, ReservationRequest.Operation.CANCEL, key, {
        "reference": reference, "reason": reason,
    })
    if existing:
        return reservation_payload(existing.reservation), True
    owned = Reservation.objects.filter(customer=customer, reference=reference)
    resource_id = owned.values_list("facility_id", flat=True).first()
    if resource_id is None:
        raise ReservationError("reservation_not_found", "Reservation unavailable.", 404)
    Facility.objects.select_for_update().get(pk=resource_id)
    reservation = owned.get()
    if reservation.status == Reservation.Status.CONFIRMED:
        now = timezone.now()
        if now >= reservation.starts_at or now > reservation.cancel_until:
            raise ReservationError("cancellation_cutoff", "The customer cancellation cutoff has passed.", 409)
        record_cancellation(reservation, customer, reason, now)
    if key:
        ReservationRequest.objects.create(**record, reservation=reservation)
    return reservation_payload(reservation), False


def record_cancellation(reservation, actor, reason, now):
    """Caller holds the facility lock and has validated eligibility."""
    from equipment.service import cancel_linked_rentals

    reservation.status = Reservation.Status.CANCELLED
    reservation.cancelled_at = now
    reservation.cancellation_reason = reason
    reservation.save(update_fields=["status", "cancelled_at", "cancellation_reason"])
    cancel_linked_rentals(actor, reservation=reservation)


def ensure_inventory_preserves_reservations(facility):
    from sports_events.availability import facility_events

    now = timezone.now()
    events = facility_events(facility, now, datetime.max.replace(tzinfo=UTC)).select_related("sport")
    if events:
        if not public_facility(facility):
            raise InventoryConflict("This change would hide a facility with scheduled events.")
        zone = ZoneInfo(facility.venue.time_zone)
        sports = set(facility.sports.values_list("pk", flat=True)) & set(facility.venue.sports.values_list("pk", flat=True))
        for event in events:
            if (event.capacity > facility.participant_capacity or event.time_zone != zone.key
                    or event.sport_id not in sports or interval_schedule_issue(facility, event.starts_at, event.ends_at, zone)):
                raise InventoryConflict("This change would invalidate a scheduled event.")
    confirmed = Reservation.objects.filter(
        facility=facility, status=Reservation.Status.CONFIRMED, ends_at__gt=now,
    ).values_list("starts_at", "ends_at", "confirmation")
    by_day = defaultdict(set)
    ensure_inventory_preserves_training(facility, now)
    if not confirmed:
        return
    if not public_facility(facility):
        raise InventoryConflict("This change would hide a facility with confirmed reservations.")
    zone = ZoneInfo(facility.venue.time_zone)
    for start, end, confirmation in confirmed:
        if confirmation.get("timeZone") != zone.key:
            raise InventoryConflict("This change would alter the time zone of a confirmed reservation.")
        by_day[start.astimezone(zone).date()].add((start, end))
    for day, intervals in by_day.items():
        periods = operating_periods(facility, day)
        valid = set(schedule_slots(facility, day, zone, periods, datetime.min.replace(tzinfo=UTC)))
        if not intervals <= valid:
            raise InventoryConflict("This change would invalidate a confirmed reservation.")


def ensure_inventory_preserves_training(facility, now):
    if TrainingSession.objects.filter(
        facility=facility, status__in=[TrainingSession.Status.DRAFT, TrainingSession.Status.SCHEDULED], starts_at__gt=now,
        enrolment_capacity__gt=facility.participant_capacity,
    ).exists():
        raise InventoryConflict("Lower the configured training enrolment capacity before reducing this facility’s capacity.")
    scheduled = TrainingSession.objects.filter(facility=facility, status=TrainingSession.Status.SCHEDULED,
                                              ends_at__gt=now).select_related("batch__programme")
    if not scheduled:
        return
    if not public_facility(facility):
        raise InventoryConflict("This change would hide a facility with scheduled training.")
    zone = ZoneInfo(facility.venue.time_zone)
    supported = set(facility.sports.values_list("pk", flat=True)) & set(facility.venue.sports.values_list("pk", flat=True))
    for session in scheduled:
        if session.time_zone != zone.key or session.batch.programme.sport_id not in supported:
            raise InventoryConflict("This change would alter a scheduled training session’s venue time zone or sport.")
        if interval_schedule_issue(facility, session.starts_at, session.ends_at, zone):
            raise InventoryConflict("This change would invalidate a scheduled training session.")
