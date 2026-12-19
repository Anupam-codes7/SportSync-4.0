from django.db.models import Count, Q
from django.utils import timezone

from .models import EnrolmentEvent, TrainingEnrolment, TrainingSession

Seat = TrainingEnrolment.Status


def transition(enrolment, status, actor, reason="", *, at=None):
    now = at or timezone.now()
    previous = enrolment.status
    enrolment.status = status
    enrolment.active = True if status in (Seat.CONFIRMED, Seat.WAITLISTED) else None
    if status == Seat.CONFIRMED:
        enrolment.confirmed_at = now
    elif status == Seat.WAITLISTED:
        enrolment.waitlisted_at = now
    else:
        enrolment.closed_at = now
    enrolment.save()
    EnrolmentEvent.objects.create(enrolment=enrolment, from_status=previous, to_status=status, actor=actor, reason=reason)
    return enrolment


def close_waitlist(session, actor=None):
    for item in session.enrolments.filter(status=Seat.WAITLISTED):
        transition(item, Seat.EXPIRED, actor, "The session has started.")


def close_session_enrolments(session, actor, reason):
    from equipment.service import cancel_linked_rentals
    cancel_linked_rentals(actor, enrolment__session=session)
    for item in session.enrolments.filter(active=True):
        transition(item, Seat.SESSION_CANCELLED, actor, reason)


def seat_counts(session):
    return session.enrolments.aggregate(
        confirmed=Count("pk", filter=Q(status=Seat.CONFIRMED)),
        waitlisted=Count("pk", filter=Q(status=Seat.WAITLISTED)),
    )


def capacity_payload(session, *, now=None):
    counts = seat_counts(session)
    capacity = session.enrolment_capacity
    remaining = None if capacity is None else max(0, capacity - counts["confirmed"])
    opened = bool(capacity and session.status == TrainingSession.Status.SCHEDULED and session.starts_at > (now or timezone.now()))
    return {
        "capacity": capacity, "confirmedCount": counts["confirmed"], "availableSeats": remaining,
        "open": opened, "canJoinWaitlist": opened and (not remaining or counts["waitlisted"] > 0),
        "queueHasPriority": opened and counts["waitlisted"] > 0,
    }
