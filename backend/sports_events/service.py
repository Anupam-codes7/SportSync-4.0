from datetime import timedelta
from functools import wraps
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from config.workflow_policy import synthetic_data_visible
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from accounts.models import VenueRoleAssignment
from accounts.security import lock_accounts, venue_is_allowed
from catalogue.availability import interval_schedule_issue
from catalogue.models import Facility
from config.mysql_transactions import mysql_transaction
from reservations.models import Reservation
from reservations.service import confirmed_intervals, confirmed_training_commitments, customer_eligible, digest, training_intervals

from .availability import customer_events, facility_events
from .models import Event, EventAudit, Registration, RegistrationRequest

Role = VenueRoleAssignment.Role
E = Event.Status
R = Registration.Status


class EventError(Exception):
    def __init__(self, code, message, status=409):
        self.code = code
        self.status = status
        super().__init__(message)


class QueueChanged(Exception):
    pass


def busy():
    return EventError("event_busy", "The event is busy. Try again.", 503)


def event_write(operation):
    atomic = mysql_transaction(busy, durable=False)(operation)

    @wraps(operation)
    def run(*args, **kwargs):
        for _ in range(3):
            try:
                return atomic(*args, **kwargs)
            except QueueChanged:
                continue
        raise busy()
    return run


def require_permission(actor, venue, *, desk=False):
    roles = [Role.ADMIN, Role.RECEPTION] if desk else [Role.ADMIN]
    if not venue_is_allowed(actor, venue, roles):
        raise EventError("event_forbidden", "You do not have access to this venue event action.", 403)


def current_actor(actor, accounts):
    current = accounts.get(actor.pk)
    if not current or not current.is_active or not current.email_verified_at or not constant_time_compare(
        actor.get_session_auth_hash(), current.get_session_auth_hash(),
    ):
        raise EventError("authentication_required", "Sign in again to continue.", 401)
    return current


def queued(event_id):
    return Registration.objects.filter(event_id=event_id, status=R.WAITLISTED).order_by("queued_at", "pk")


def lock_event(actor, event_id, *, customer_id=None, promote=False):
    ids = set(queued(event_id).values_list("customer_id", flat=True)) if promote else set()
    if customer_id is not None:
        ids.add(customer_id)
    accounts = lock_accounts(actor.pk, *ids)
    current = current_actor(actor, accounts)
    event = Event.objects.select_for_update().get(pk=event_id)
    queue = list(queued(event_id)) if promote else []
    if any(row.customer_id not in accounts for row in queue):
        raise QueueChanged()
    return current, event, accounts, queue


def public_event(event):
    facility, sport = event.facility, event.sport
    return (event.published_at is not None and facility.venue.is_published and facility.is_published and facility.is_active
            and sport.is_published and (synthetic_data_visible() or not (event.is_synthetic or facility.venue.is_synthetic)))


def registration_open(event, now):
    return event.status == E.SCHEDULED and event.opens_at <= now < event.closes_at and now < event.starts_at


def customer_conflict(customer, event):
    start, end = event.starts_at, event.ends_at
    return (Reservation.objects.filter(customer=customer, status=Reservation.Status.CONFIRMED,
                                       starts_at__lt=end, ends_at__gt=start).exists()
            or confirmed_training_commitments(customer, start, end).exists()
            or customer_events(customer, start, end).exclude(event_id=event.pk).exists())


def facility_issue(event, *, now=None, historical=False):
    now = now or timezone.now()
    facility = event.facility
    if not (facility.is_active and facility.is_published and facility.venue.is_published and event.sport.is_published
            and facility.sports.filter(pk=event.sport_id).exists() and facility.venue.sports.filter(pk=event.sport_id).exists()):
        return "Choose an active published facility and supported sport."
    if not 1 <= event.capacity <= facility.participant_capacity:
        return "Capacity must be within the selected facility limit."
    if not event.opens_at < event.closes_at <= event.starts_at < event.ends_at:
        return "Registration must open before closing and close by the event start."
    if event.ends_at - event.starts_at > timedelta(days=7):
        return "An event may occupy a facility for up to seven days."
    if not historical and event.starts_at <= now:
        return "Choose an event start in the future."
    try:
        zone = ZoneInfo(facility.venue.time_zone)
    except (ValueError, ZoneInfoNotFoundError):
        return "The venue schedule time zone is unavailable."
    issue = interval_schedule_issue(facility, event.starts_at, event.ends_at, zone)
    if issue:
        return issue
    if confirmed_intervals(facility, event.starts_at, event.ends_at).exists():
        return "A confirmed facility reservation overlaps this event."
    if training_intervals(facility, event.starts_at, event.ends_at).exists():
        return "A scheduled training session overlaps this event."
    if facility_events(facility, event.starts_at, event.ends_at).exclude(pk=event.pk).exists():
        return "Another scheduled event overlaps this event."
    return ""


def audit(event, actor, kind, *, row=None, previous="", current="", reason="", snapshot=None):
    EventAudit.objects.create(event=event, registration=row, actor=actor, kind=kind, previous=previous,
                              current=current, reason=reason, revision=event.revision, snapshot=snapshot or {})


def event_snapshot(event):
    return {name: str(getattr(event, name)) for name in ("title", "category", "description", "organizer", "eligibility",
            "facility_id", "sport_id", "starts_at", "ends_at", "opens_at", "closes_at", "capacity", "featured", "time_zone")}


def registration_transition(row, status, actor, reason="", *, now=None, promoted=False):
    now = now or timezone.now()
    previous = row.status if row.pk else ""
    row.status = status
    if status == R.WAITLISTED:
        row.queued_at = now
        row.promoted_at = None
    if status == R.CONFIRMED:
        row.promoted_at = now if promoted else None
    row.save()
    audit(row.event, actor, "registration", row=row, previous=previous, current=status, reason=reason)


def fill_places(event, actor, accounts, queue):
    count = event.registrations.filter(status=R.CONFIRMED).count()
    for row in queue:
        now = timezone.now()
        if count >= event.capacity or not registration_open(event, now) or not public_event(event):
            break
        customer = accounts[row.customer_id]
        if not customer_eligible(customer) or customer_conflict(customer, event):
            registration_transition(row, R.INELIGIBLE, actor, "Eligibility or scheduling changed before promotion.")
        else:
            registration_transition(row, R.CONFIRMED, actor, "Promoted in FIFO order.", now=now, promoted=True)
            count += 1
    return count


@event_write
def register(actor, event_id, waitlist, key):
    actor, event, accounts, queue = lock_event(actor, event_id, promote=True)
    if not customer_eligible(actor):
        raise EventError("customer_required", "A verified customer account is required.", 403)
    key_hash, signature = digest(key), digest(f"{event.reference}:{waitlist}")
    previous = RegistrationRequest.objects.filter(customer=actor, key=key_hash).select_related("registration").first()
    if previous:
        if previous.signature != signature:
            raise EventError("idempotency_conflict", "Use a fresh request key for different input.")
        return previous.registration, False
    if not public_event(event) or not registration_open(event, timezone.now()):
        raise EventError("registration_closed", "Event registration is closed.")
    row = Registration.objects.filter(event=event, customer=actor).first()
    count = fill_places(event, actor, accounts, queue)
    if row:
        row.refresh_from_db()
    if row and row.status in (R.CONFIRMED, R.WAITLISTED):
        raise EventError("already_registered", "You already have an active registration.")
    now = timezone.now()
    if not registration_open(event, now):
        raise EventError("registration_closed", "Event registration is closed.")
    if customer_conflict(actor, event):
        raise EventError("schedule_conflict", "A confirmed booking, training session or event overlaps.")
    if count >= event.capacity and not waitlist:
        raise EventError("event_full", "All places are allocated. You can opt into the waitlist.")
    row = row or Registration(customer=actor, event=event)
    registration_transition(row, R.WAITLISTED if count >= event.capacity else R.CONFIRMED, actor, now=now)
    RegistrationRequest.objects.create(customer=actor, key=key_hash, signature=signature, registration=row)
    return row, True


@event_write
def cancel_registration(actor, probe, reason="", *, staff=False):
    actor, event, accounts, queue = lock_event(actor, probe.event_id, customer_id=probe.customer_id, promote=True)
    if staff:
        require_permission(actor, event.facility.venue)
    elif probe.customer_id != actor.pk or not customer_eligible(actor):
        raise EventError("registration_missing", "Registration unavailable.", 404)
    row = event.registrations.get(pk=probe.pk)
    if row.status == R.CANCELLED:
        return row
    if row.status not in (R.CONFIRMED, R.WAITLISTED) or event.status != E.SCHEDULED or row.checked_in_at:
        raise EventError("cancellation_unavailable", "This registration can no longer be cancelled.")
    if not staff and row.status == R.CONFIRMED and timezone.now() >= event.starts_at:
        raise EventError("cancellation_closed", "Cancel before the event starts.")
    registration_transition(row, R.CANCELLED, actor, reason or "Cancelled by customer.")
    fill_places(event, actor, accounts, [item for item in queue if item.pk != row.pk])
    return row


@event_write
def save_draft(actor, values, *, event_id=None, revision=None, preview=False):
    if event_id:
        actor, event, _, _ = lock_event(actor, event_id)
        require_permission(actor, event.facility.venue)
        if event.status != E.DRAFT or event.revision != revision:
            raise EventError("stale_or_published_event", "Only the current draft can be edited.")
        previous = event.status
    else:
        actor = current_actor(actor, lock_accounts(actor.pk))
        event = Event()
        previous = ""
    facility = Facility.objects.select_for_update().get(pk=values["facility_id"])
    require_permission(actor, facility.venue)
    for field, value in values.items():
        setattr(event, field, value)
    event.facility = facility
    event.time_zone = facility.venue.time_zone
    issue = facility_issue(event)
    if preview:
        return issue
    if issue and not (event.opens_at < event.closes_at <= event.starts_at < event.ends_at
                      and 1 <= event.capacity <= facility.participant_capacity):
        raise EventError("invalid_event", issue, 400)
    if event_id:
        event.revision += 1
    event.save()
    audit(event, actor, "draft", previous=previous, current=event.status, snapshot=event_snapshot(event))
    return event


@event_write
def manage_event(actor, event_id, action, revision, *, capacity=None, reason=""):
    actor, event, accounts, queue = lock_event(actor, event_id, promote=action in ("capacity", "promote"))
    require_permission(actor, event.facility.venue)
    if event.revision != revision:
        raise EventError("stale_event", "Reload the event before making another change.")
    facility = Facility.objects.select_for_update().get(pk=event.facility_id)
    event.facility = facility
    previous, now = event.status, timezone.now()
    if action == "publish" and previous == E.DRAFT:
        issue = facility_issue(event, now=now)
        if issue:
            raise EventError("facility_unavailable", issue)
        event.status, event.published_at, event.time_zone = E.SCHEDULED, now, facility.venue.time_zone
    elif action == "capacity" and previous == E.SCHEDULED and now < event.starts_at:
        if not max(1, event.registrations.filter(status=R.CONFIRMED).count()) <= capacity <= facility.participant_capacity:
            raise EventError("invalid_capacity", "Capacity must cover confirmed places and respect the facility limit.")
        event.capacity = capacity
        fill_places(event, actor, accounts, queue)
    elif action == "promote" and registration_open(event, now):
        fill_places(event, actor, accounts, queue)
    elif action == "cancel" and previous == E.SCHEDULED:
        if not reason:
            raise EventError("cancellation_reason", "Provide a cancellation reason.", 400)
        for row in event.registrations.filter(status__in=[R.CONFIRMED, R.WAITLISTED], checked_in_at__isnull=True):
            registration_transition(row, R.CANCELLED, actor, reason)
        event.status = E.CANCELLED
    elif action == "complete" and previous == E.SCHEDULED and now >= event.ends_at:
        for row in queued(event.pk):
            registration_transition(row, R.EXPIRED, actor, "Event completed.")
        event.status = E.COMPLETED
    elif action == "archive" and previous in (E.COMPLETED, E.CANCELLED):
        event.status = E.ARCHIVED
    else:
        raise EventError("invalid_event_transition", "This operation is unavailable for the current event state or time.")
    event.revision += 1
    event.save()
    audit(event, actor, action, previous=previous, current=event.status, reason=reason, snapshot=event_snapshot(event))
    return event


@event_write
def check_in(actor, probe):
    actor, event, _, _ = lock_event(actor, probe.event_id, customer_id=probe.customer_id)
    require_permission(actor, event.facility.venue, desk=True)
    row = event.registrations.get(pk=probe.pk)
    now = timezone.now()
    if event.status != E.SCHEDULED or row.status != R.CONFIRMED or not event.starts_at <= now < event.ends_at:
        raise EventError("checkin_unavailable", "Check-in requires a confirmed place during the scheduled event.")
    if row.checked_in_at:
        raise EventError("already_checked_in", "Check-in is already recorded.")
    row.checked_in_at, row.checked_in_by = now, actor
    row.save(update_fields=["checked_in_at", "checked_in_by"])
    audit(event, actor, "check_in", row=row, previous=row.status, current=row.status,
          snapshot={"checkedInAt": now.isoformat()})
    return row
