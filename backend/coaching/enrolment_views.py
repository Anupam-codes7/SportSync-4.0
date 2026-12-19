from functools import wraps

from config.workflow_policy import synthetic_data_visible
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone

from accounts.models import User, VenueRoleAssignment
from accounts.security import active_roles, api_error, rate_limit
from accounts.views import email_field, endpoint, text_field
from reservations.service import customer_eligible
from reservations.views import idempotency_key

from .attendance import attendance_payload
from .enrolment_service import EnrolmentError, admit, cancel, configure_capacity, eligibility_error, waitlist
from .enrolment_state import Seat, capacity_payload
from .models import TrainingEnrolment, TrainingSession
from .records import fail, programme_records, row_id
from .schedule_views import records, session_data
from .scheduling import public_session
from .views import admin_scope, forbidden, in_scope, missing, query


def enrolment_api(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except EnrolmentError as error:
            return api_error(error.code, str(error), error.status, retry_after=1 if error.status == 503 else None)

    return wrapped


def customer_required(user):
    if not customer_eligible(user):
        raise EnrolmentError("customer_required", "An active, verified customer account is required.", 403)


def customer_name(enrolment):
    return enrolment.customer.get_full_name() or "Participant " + str(enrolment.reference)[:8]


def ticket(enrolment, *, staff=False):
    session = enrolment.session
    now = timezone.now()
    expired = enrolment.status == Seat.WAITLISTED and session.starts_at <= now
    position = None
    if enrolment.status == Seat.WAITLISTED and not expired:
        position = 1 + waitlist(session.pk).filter(
            Q(waitlisted_at__lt=enrolment.waitlisted_at)
            | Q(waitlisted_at=enrolment.waitlisted_at, pk__lt=enrolment.pk),
        ).count()
    return {
        "reference": str(enrolment.reference), "status": Seat.EXPIRED if expired else enrolment.status,
        "createdAt": enrolment.created_at, "updatedAt": enrolment.updated_at, "confirmedAt": enrolment.confirmed_at,
        "promotedAt": enrolment.confirmed_at if enrolment.waitlisted_at else None,
        "waitlistedAt": enrolment.waitlisted_at, "closedAt": enrolment.closed_at, "waitlistPosition": position,
        "canCancel": bool(enrolment.active and (staff or session.starts_at > now) and not hasattr(enrolment, "attendance")),
        "isSynthetic": enrolment.is_synthetic,
        **({"customerName": customer_name(enrolment), "customerId": enrolment.customer_id} if staff else {}),
    }


def write_result(session, result, *, staff=False, new=False):
    enrolment, replay = result
    if isinstance(enrolment, EnrolmentError):
        raise enrolment
    session.refresh_from_db()
    response = JsonResponse({
        "enrolment": ticket(enrolment, staff=staff),
        "availability": capacity_payload(session),
    }, status=201 if new and not replay else 200)
    if replay:
        response["Idempotent-Replay"] = "true"
    return response


def public_record(reference):
    sessions = records().filter(reference=reference, status=TrainingSession.Status.SCHEDULED, starts_at__gt=timezone.now())
    if not synthetic_data_visible():
        sessions = sessions.filter(batch__is_synthetic=False, batch__programme__is_synthetic=False)
    session = sessions.first()
    if session and public_session(session, programme_records().get(pk=session.batch.programme_id)):
        return session
    return None


def staff_record(user, reference):
    scope = admin_scope(user)
    if scope == set():
        raise EnrolmentError("permission_required", "Authorized venue administration is required.", 403)
    return in_scope(records(), "batch__programme__venue_id", scope).filter(reference=reference).first()


def intent(payload):
    action = text_field(payload, "action", maximum=8)
    if action not in {"enrol", "waitlist"}:
        fail("action", "Choose enrolment or explicit waitlist entry.")
    return action


@endpoint("GET")
def public_session_detail(request, payload, reference):
    session = public_record(reference)
    if session is None:
        return missing()
    return JsonResponse({"session": session_data(session), "availability": capacity_payload(session)}, headers={"Cache-Control": "no-store"})


@endpoint("GET", "POST", fields=("action",), verified=True)
@enrolment_api
def customer_session(request, payload, reference):
    customer_required(request.user)
    if request.method == "POST":
        # Let a previously committed request replay after the session closes.
        session = records().filter(reference=reference).first()
        if session is None:
            return missing()
        return write_result(session, admit(request.user, session.pk, request.user.pk, intent(payload),
                                           idempotency_key(request, required=True)), new=True)
    session = public_record(reference)
    if session is None:
        return missing()
    current = session.enrolments.filter(customer=request.user, active=True).first()
    problem = None if current else eligibility_error(request.user, session)
    return JsonResponse({
        "enrolment": ticket(current) if current else None,
        "availability": capacity_payload(session),
        "eligibility": {"allowed": problem is None, "message": str(problem) if problem else ""},
    })


@endpoint("GET", verified=True)
@enrolment_api
def customer_directory(request, payload):
    customer_required(request.user)
    now = timezone.now()
    rows = request.user.training_enrolments.select_related(
        "session__batch__programme__venue", "session__batch__programme__sport", "session__facility", "attendance",
    ).prefetch_related("session__coaches")
    upcoming = rows.filter(active=True, session__starts_at__gt=now, session__status=TrainingSession.Status.SCHEDULED)
    history = rows.exclude(active=True, session__starts_at__gt=now, session__status=TrainingSession.Status.SCHEDULED)
    return JsonResponse({
        "upcoming": [{**ticket(item), "session": session_data(item.session, now=now)} for item in upcoming.order_by("session__starts_at", "pk")],
        "history": [{**ticket(item), "session": session_data(item.session, now=now)} for item in history.order_by("-session__starts_at", "-pk")],
    })


@endpoint("GET", "PATCH", fields=("reason",), verified=True)
@enrolment_api
def customer_ticket(request, payload, reference):
    customer_required(request.user)
    enrolment = request.user.training_enrolments.filter(reference=reference).select_related("attendance").first()
    if enrolment is None:
        return missing()
    if request.method == "GET":
        data = ticket(enrolment)
        if enrolment.status == Seat.INELIGIBLE:
            event = enrolment.events.last()
            data["dispositionReason"] = event.reason if event else ""
        data["attendance"] = attendance_payload(getattr(enrolment, "attendance", None), enrolment.session) if enrolment.confirmed_at else None
        return JsonResponse({"enrolment": data, "session": session_data(enrolment.session)})
    return write_result(enrolment.session, cancel(request.user, enrolment, text_field(payload, "reason", maximum=400, required=False),
                                                  idempotency_key(request, required=True)))


@endpoint("GET", "POST", "PATCH", fields=("action", "customerId", "capacity"), verified=True)
@enrolment_api
def staff_roster(request, payload, reference):
    session = staff_record(request.user, reference)
    if session is None:
        return missing()
    if request.method == "POST":
        return write_result(session, admit(request.user, session.pk, row_id(payload, "customerId"), intent(payload),
                                           idempotency_key(request, required=True), staff=True), staff=True, new=True)
    if request.method == "PATCH":
        updated = configure_capacity(request.user, session.pk, payload.get("capacity"))
        return JsonResponse({"availability": capacity_payload(updated)})
    rows = session.enrolments.select_related("customer", "attendance").prefetch_related("events")
    status = query(request, "status")
    if status == Seat.EXPIRED and session.starts_at <= timezone.now():
        rows = rows.filter(status__in=[Seat.EXPIRED, Seat.WAITLISTED])
    elif status:
        rows = rows.filter(status=status)
    term = query(request, "q").casefold()
    return JsonResponse({
        "session": session_data(session), "availability": capacity_payload(session),
        "facilityLimit": session.facility.participant_capacity,
        "results": [{**ticket(item, staff=True), "events": [
            {"from": event.from_status, "to": event.to_status, "reason": event.reason, "at": event.recorded_at,
             "actorId": event.actor_id} for event in item.events.all()
        ]} for item in rows.order_by("created_at", "pk") if not term or term in customer_name(item).casefold()],
    })


@endpoint("POST", fields=("email",), verified=True)
@enrolment_api
def staff_lookup(request, payload, reference):
    if staff_record(request.user, reference) is None:
        return missing()
    retry = rate_limit(request, "training.customer.lookup", str(request.user.pk), account_limit=24, ip_limit=80)
    if retry:
        return api_error("rate_limited", "Try customer lookup again later.", 429, retry_after=retry)
    email = email_field(payload)
    user = User.objects.filter(email=email).first()
    if user is None or User.objects.normalize_email(user.email) != email or not customer_eligible(user):
        return api_error("customer_not_found", "No eligible verified customer matches that email.", 404)
    return JsonResponse({"customer": {"id": user.pk, "name": user.get_full_name() or "Verified customer"}})


@endpoint("PATCH", fields=("reason",), verified=True)
@enrolment_api
def staff_cancel(request, payload, reference, enrolment_reference):
    session = staff_record(request.user, reference)
    if session is None:
        return missing()
    enrolment = session.enrolments.filter(reference=enrolment_reference).first()
    if enrolment is None:
        return missing()
    return write_result(session, cancel(request.user, enrolment, text_field(payload, "reason", maximum=400),
                                        idempotency_key(request, required=True), staff=True), staff=True)


@endpoint("GET", verified=True)
def coach_roster(request, payload, reference):
    venues = active_roles(request.user).filter(role=VenueRoleAssignment.Role.COACH).values_list("venue_id", flat=True)
    if not venues.exists():
        return forbidden()
    session = records().filter(reference=reference, coaches__user=request.user, batch__programme__venue_id__in=venues).exclude(
        status=TrainingSession.Status.DRAFT,
    ).first()
    if session is None:
        return missing()
    participants = [
        {"name": customer_name(item)} for item in session.enrolments.filter(status=Seat.CONFIRMED).select_related("customer")
        .order_by("customer__last_name", "customer__first_name", "pk")
    ]
    return JsonResponse({"session": session_data(session), "confirmedCount": len(participants), "participants": participants})
