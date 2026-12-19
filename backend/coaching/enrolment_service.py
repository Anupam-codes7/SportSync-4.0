import json
from functools import wraps

from django.utils import timezone
from django.utils.crypto import constant_time_compare

from accounts.models import VenueRoleAssignment
from accounts.security import lock_accounts, venue_is_allowed
from catalogue.models import Facility
from config.mysql_transactions import mysql_transaction
from reservations.models import Reservation
from reservations.service import confirmed_training_commitments, customer_eligible, digest

from .enrolment_state import Seat, close_waitlist, transition
from .models import EnrolmentRequest, TrainingAttendance, TrainingEnrolment, TrainingSession
from .records import programme_records
from .scheduling import public_session


class EnrolmentError(Exception):
    def __init__(self, code, message, status=409):
        self.code = code
        self.status = status
        super().__init__(message)


class QueueChanged(Exception):
    pass


def busy():
    return EnrolmentError("enrolment_busy", "Enrolment is busy. Retry the request.", 503)


def enrolment_transaction(operation):
    atomic_write = mysql_transaction(busy, durable=False)(operation)

    @wraps(operation)
    def run(*args, **kwargs):
        for _ in range(3):
            try:
                return atomic_write(*args, **kwargs)
            except QueueChanged:
                continue
        raise busy()

    return run


def waitlist(session_id):
    return TrainingEnrolment.objects.filter(session_id=session_id, status=Seat.WAITLISTED).order_by("waitlisted_at", "pk")


def lock_enrolment(actor, session_id, customer_id=None):
    # Snapshot before account locks. A new queue entrant detected under the
    # session lock requires a fresh transaction, never an out-of-order lock.
    candidate_ids = set(waitlist(session_id).values_list("customer_id", flat=True))
    account_ids = {actor.pk, *candidate_ids}
    if customer_id is not None:
        account_ids.add(customer_id)
    accounts = lock_accounts(*account_ids)
    current = accounts.get(actor.pk)
    if current is None or not constant_time_compare(current.get_session_auth_hash(), actor.get_session_auth_hash()):
        raise EnrolmentError("authentication_required", "Sign in to continue.", 401)
    session = TrainingSession.objects.select_for_update().get(pk=session_id)
    queue = list(waitlist(session_id))
    if any(item.customer_id not in accounts for item in queue):
        raise QueueChanged()
    return current, session, accounts, queue


def staff_allowed(actor, session):
    return venue_is_allowed(actor, session.batch.programme.venue, [VenueRoleAssignment.Role.ADMIN])


def session_accepts_enrolment(session, now=None):
    if (session.status != TrainingSession.Status.SCHEDULED or session.starts_at <= (now or timezone.now())
            or session.enrolment_capacity is None):
        return False
    programme = programme_records().get(pk=session.batch.programme_id)
    return public_session(session, programme)


def overlapping_commitment(customer, session):
    from sports_events.availability import customer_events

    return (
        Reservation.objects.filter(customer=customer, status=Reservation.Status.CONFIRMED,
                                   starts_at__lt=session.ends_at, ends_at__gt=session.starts_at).exists()
        or confirmed_training_commitments(customer, session.starts_at, session.ends_at).exclude(session=session).exists()
        or customer_events(customer, session.starts_at, session.ends_at).exists()
    )


def eligibility_error(customer, session, *, now=None):
    if customer is None or not customer_eligible(customer):
        return EnrolmentError("customer_required", "An active, verified customer account is required.", 403)
    if not session_accepts_enrolment(session, now):
        return EnrolmentError("session_unavailable", "This session is unavailable for enrolment.")
    if overlapping_commitment(customer, session):
        return EnrolmentError("schedule_conflict", "A confirmed reservation, training session or event overlaps this time.")
    return None


def confirmed_count(session):
    return session.enrolments.filter(status=Seat.CONFIRMED).count()


def fill_waitlist(session, accounts, queue, actor, *, open_session=False):
    count = confirmed_count(session)
    if not queue:
        return count
    now = timezone.now()
    if session.starts_at <= now:
        close_waitlist(session, actor)
        return count
    if not open_session and not session_accepts_enrolment(session, now):
        return count
    for item in queue:
        if count >= session.enrolment_capacity or timezone.now() >= session.starts_at:
            break
        customer = accounts[item.customer_id]
        if not customer_eligible(customer):
            transition(item, Seat.INELIGIBLE, actor, "The account is no longer an eligible verified customer.")
        elif overlapping_commitment(customer, session):
            transition(item, Seat.INELIGIBLE, actor, "A confirmed reservation or training session overlaps this time.")
        elif timezone.now() < session.starts_at:
            transition(item, Seat.CONFIRMED, actor, "Promoted from the waitlist.")
            count += 1
    return count


def request_lookup(actor, key, intent):
    lookup = {"actor": actor, "key_digest": digest(key)}
    payload_digest = digest(json.dumps(intent, sort_keys=True))
    previous = EnrolmentRequest.objects.filter(**lookup).select_related("enrolment").first()
    if previous and previous.payload_digest != payload_digest:
        raise EnrolmentError("idempotency_conflict", "This request key was already used with different input.")
    return {**lookup, "payload_digest": payload_digest}, previous


@enrolment_transaction
def admit(actor, session_id, customer_id, action, key, *, staff=False, synthetic=False):
    current, session, accounts, queue = lock_enrolment(actor, session_id, customer_id)
    customer = accounts.get(customer_id)
    if staff and not staff_allowed(current, session) or not staff and current.pk != customer_id:
        raise EnrolmentError("permission_required", "You do not have permission for this enrolment.", 403)
    if not staff and not customer_eligible(current):
        raise EnrolmentError("customer_required", "An active, verified customer account is required.", 403)
    request, previous = request_lookup(current, key, [action, session_id, customer_id, staff])
    if previous:
        return previous.enrolment, True
    if error := eligibility_error(customer, session):
        raise error
    if session.enrolments.filter(customer_id=customer_id, active=True).exists():
        raise EnrolmentError("already_enrolled", "This customer already has an active enrolment or waitlist place.")
    count = fill_waitlist(session, accounts, queue, current, open_session=True)
    if session.starts_at <= timezone.now():
        return EnrolmentError("session_unavailable", "This session has started."), False
    full = count >= session.enrolment_capacity
    # Preserve valid promotions even if the new request must be declined.
    if action == "enrol" and full:
        return EnrolmentError("session_full", "This session is full. Join the waitlist if you wish."), False
    if action == "waitlist" and not full:
        return EnrolmentError("seat_available", "A seat is available. Choose Enrol now to claim it."), False
    enrolment = transition(TrainingEnrolment(session=session, customer=customer, is_synthetic=synthetic),
                           Seat.WAITLISTED if action == "waitlist" else Seat.CONFIRMED, current)
    EnrolmentRequest.objects.create(**request, enrolment=enrolment)
    return enrolment, False


@enrolment_transaction
def cancel(actor, enrolment, reason, key, *, staff=False):
    current, session, accounts, queue = lock_enrolment(actor, enrolment.session_id, enrolment.customer_id)
    if staff:
        if not staff_allowed(current, session):
            raise EnrolmentError("permission_required", "You do not have permission for this enrolment.", 403)
    elif current.pk != enrolment.customer_id or not customer_eligible(current):
        raise EnrolmentError("customer_required", "An active, verified customer account is required.", 403)
    request, previous = request_lookup(current, key, ["cancel", enrolment.pk, reason, staff])
    if previous:
        return previous.enrolment, True
    enrolment = session.enrolments.get(pk=enrolment.pk)
    if not enrolment.active:
        raise EnrolmentError("enrolment_closed", "This enrolment is already closed.")
    if TrainingAttendance.objects.filter(enrolment=enrolment).exists():
        raise EnrolmentError("attendance_recorded", "An enrolment with recorded attendance cannot be cancelled individually.")
    if not staff and session.starts_at <= timezone.now():
        raise EnrolmentError("session_started", "Customer cancellation closes when the session starts.")
    seated = enrolment.status == Seat.CONFIRMED
    status = Seat.STAFF_CANCELLED if staff else Seat.CUSTOMER_CANCELLED if seated else Seat.WITHDRAWN
    transition(enrolment, status, current, reason)
    from equipment.service import cancel_linked_rentals
    cancel_linked_rentals(current, enrolment=enrolment)
    EnrolmentRequest.objects.create(**request, enrolment=enrolment)
    if seated:
        fill_waitlist(session, accounts, queue, current)
    return enrolment, False


@enrolment_transaction
def configure_capacity(actor, session_id, capacity):
    current, session, accounts, queue = lock_enrolment(actor, session_id)
    if not staff_allowed(current, session):
        raise EnrolmentError("permission_required", "You do not have permission for this session.", 403)
    facility = Facility.objects.select_for_update().get(pk=session.facility_id)
    if session.status not in (TrainingSession.Status.DRAFT, TrainingSession.Status.SCHEDULED) or session.starts_at <= timezone.now():
        raise EnrolmentError("session_unavailable", "Capacity can only be configured before a current session starts.")
    if type(capacity) is not int or not 1 <= capacity <= facility.participant_capacity:
        raise EnrolmentError("invalid_capacity", f"Enter a capacity from 1 to the facility limit of {facility.participant_capacity}.", 400)
    if capacity < confirmed_count(session):
        raise EnrolmentError("below_confirmed", "Capacity cannot be lower than the current confirmed roster.")
    session.enrolment_capacity = capacity
    session.updated_by = current
    session.save(update_fields=["enrolment_capacity", "updated_at", "updated_by"])
    fill_waitlist(session, accounts, queue, current)
    return session
