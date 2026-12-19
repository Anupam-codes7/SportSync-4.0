from collections import Counter
from functools import wraps
from uuid import UUID
from zoneinfo import ZoneInfo

from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from accounts.security import active_roles, api_error
from accounts.views import email_field, endpoint, lookup_exact, text_field, throttled
from catalogue.models import Venue
from memberships.pass_service import AthletePassError, verify_athlete_pass
from memberships.subscription_service import SubscriptionError
from reservations.service import customer_eligible

from .attendance import (
    CONFIRMED, PRESENCE, AttendanceError, Method, Role, SessionStatus, Status, attendance_payload, check_in,
    checkin_window, correct, finalize, lookup_proof, mark, role_permissions, scoped_sessions,
)
from .enrolment_views import customer_name
from .models import AttendanceFinalization, TrainingEnrolment
from .records import fail, integer
from .schedule_views import records, session_data
from .scheduling import calendar_date, venue_zone
from .views import forbidden, missing, option, query


def attendance_api(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except AttendanceError as error:
            return api_error(error.code, str(error), error.status, retry_after=1 if error.status == 503 else None)
    return wrapped


def scoped_record(request, reference, permission=None):
    session = records().filter(reference=reference).first()
    permissions = role_permissions(request.user, session) if session else set()
    if not permissions or permission and permission not in permissions:
        raise AttendanceError("attendance_not_found", "Attendance session unavailable.", 404)
    return session, permissions


def uuid_value(value, field):
    try:
        if isinstance(value, str) and len(value) == 36:
            return UUID(value)
    except ValueError:
        pass
    fail(field, "Choose a valid reference.")


def selected_status(payload):
    status = text_field(payload, "status", maximum=10)
    if status not in Status.values:
        fail("status", "Choose present, late, absent or excused.")
    return status


def roster_entry(enrolment, session, *, audit=False):
    record = getattr(enrolment, "attendance", None)
    can_mark = enrolment.status == CONFIRMED
    return {
        "enrolment": str(enrolment.reference), "name": customer_name(enrolment), "confirmed": can_mark,
        "attendance": attendance_payload(record, session),
        **({"events": [{
            "previousStatus": row.previous_status or "unmarked", "status": row.status, "method": row.method,
            "at": row.recorded_at, "reason": row.reason, "actor": row.actor.get_full_name() or "Staff account",
            "checkedInAt": row.checked_in_at,
        } for row in record.events.all()] if record else []} if audit else {}),
    }


def attendance_summary(enrolments):
    confirmed = [item for item in enrolments if item.status == CONFIRMED]
    counts = Counter(item.attendance.status if hasattr(item, "attendance") else "unmarked" for item in confirmed)
    return {
        "confirmed": len(confirmed), "unmarked": counts["unmarked"], **{status: counts[status] for status in Status.values},
        "historicalRecorded": sum(item.status != CONFIRMED and hasattr(item, "attendance") for item in enrolments),
    }


def timing(session, now):
    state, opens, grace = checkin_window(session, now)
    zone = ZoneInfo(session.time_zone)
    return {
        "classification": state,
        "opensAt": opens.astimezone(zone).isoformat(),
        "onTimeUntil": grace.astimezone(zone).isoformat(),
        "closesAt": session.ends_at.astimezone(zone).isoformat(),
        "ended": now >= session.ends_at,
    }


@endpoint("GET", verified=True)
def board(request, payload):
    roles = active_roles(request.user)
    desk = query(request, "mode") == "desk" or (
        not request.user.is_superuser and not roles.filter(role__in=[Role.ADMIN, Role.COACH]).exists()
    )
    role_ids = roles.filter(role__in=[Role.ADMIN, Role.RECEPTION] if desk else [Role.ADMIN, Role.RECEPTION, Role.COACH]).values("venue_id")
    if not request.user.is_superuser and not role_ids.exists():
        return forbidden()
    venues = Venue.objects.order_by("name", "pk")
    if not request.user.is_superuser:
        venues = venues.filter(pk__in=role_ids)
    requested_venue = query(request, "venue")
    venues = list(venues)
    if requested_venue and all(venue.slug != requested_venue for venue in venues):
        return missing()
    today = {venue.pk: timezone.localdate(timezone=venue_zone(venue)) for venue in venues}
    supplied = query(request, "date")
    day = calendar_date(supplied) if supplied and not desk else None
    sessions = scoped_sessions(request.user, records(), desk=desk).exclude(status=SessionStatus.DRAFT)
    if desk:
        sessions = sessions.filter(status=SessionStatus.SCHEDULED)
    if day:
        sessions = sessions.filter(local_date=day)
    elif today:
        dates = Q(pk__in=[])
        for venue_id, date in today.items():
            dates |= Q(batch__programme__venue_id=venue_id, local_date=date)
        sessions = sessions.filter(dates)
    else:
        sessions = sessions.none()
    if requested_venue:
        sessions = sessions.filter(batch__programme__venue__slug=requested_venue)
    rows = list(sessions)
    filters = {"programmes": {}, "sports": {}, "coaches": {}}
    for session in rows:
        programme = session.batch.programme
        filters["programmes"][str(programme.reference)] = programme.name
        filters["sports"][programme.sport.slug] = programme.sport.name
        for coach in session.coaches.all():
            filters["coaches"][str(coach.reference)] = coach.display_name
    programme = query(request, "programme")
    sport = query(request, "sport")
    coach = query(request, "coach")
    result = [session_data(session) for session in rows if (
        (not programme or str(session.batch.programme.reference) == programme)
        and (not sport or session.batch.programme.sport.slug == sport)
        and (not coach or any(str(item.reference) == coach for item in session.coaches.all()))
    )]
    return JsonResponse({
        "sessions": result, "venues": [{**option(venue), "today": today[venue.pk].isoformat()} for venue in venues],
        "filters": filters,
    })


def finalization_data(item, *, audit=False):
    if item is None:
        return None
    return {
        "finalizedAt": item.finalized_at, "disposition": item.disposition,
        **({"reason": item.reason, "actor": item.actor.get_full_name() or "Staff account"} if audit else {}),
    }


@endpoint("GET", verified=True)
@attendance_api
def roster(request, payload, reference):
    session, permissions = scoped_record(request, reference)
    if session.status == SessionStatus.DRAFT:
        return missing()
    audit = "admin" in permissions
    enrolments = session.enrolments.filter(Q(status=CONFIRMED) | Q(attendance__isnull=False)).select_related(
        "customer", "attendance",
    ).order_by("customer__last_name", "customer__first_name", "pk")
    if audit:
        enrolments = enrolments.prefetch_related("attendance__events__actor")
    enrolments = list(enrolments)
    now = timezone.now()
    role_can_mark = "mark" in permissions
    status = query(request, "status")
    participants = [roster_entry(item, session, audit=audit) for item in enrolments] if role_can_mark else []
    if status:
        participants = [item for item in participants if item["attendance"]["status"] == status]
    recent = sorted((item for item in enrolments if getattr(getattr(item, "attendance", None), "checked_in_at", None)),
                    key=lambda item: item.attendance.checked_in_at, reverse=True)[:8]
    finalization = AttendanceFinalization.objects.filter(session=session).select_related("actor").first()
    return JsonResponse({
        "session": session_data(session, now=now), "permissions": sorted(permissions),
        "timing": timing(session, now), "summary": attendance_summary(enrolments), "participants": participants,
        "recent": [roster_entry(item, session) for item in recent],
        "finalization": finalization_data(finalization, audit=audit),
    })


@endpoint("POST", fields=("email", "token"), verified=True)
@attendance_api
@sensitive_variables("payload", "token")
def lookup(request, payload, reference):
    session, _ = scoped_record(request, reference, "desk")
    if session.status != SessionStatus.SCHEDULED:
        return missing()
    limit = throttled(request, "attendance_lookup", str(request.user.pk), account_limit=40, ip_limit=100)
    if limit:
        return limit
    if payload.keys() == {"token"}:
        token = text_field(payload, "token", maximum=128)
        try:
            verified = verify_athlete_pass(token=token, venue_slug=session.batch.programme.venue.slug,
                                           verifier=request.user, identity_only=True)
        except (AthletePassError, SubscriptionError) as error:
            if error.status == 503:
                raise AttendanceError("attendance_busy", "Athlete Pass verification is busy. Retry the lookup.", 503) from None
            return api_error("pass_unavailable", "This Athlete Pass could not be verified for this venue.", 404)
        if not verified["valid"]:
            return api_error("pass_unavailable", "This Athlete Pass could not be verified for this venue.", 404)
        customer_id = verified["customerId"]
        source = Method.PASS
    elif payload.keys() == {"email"}:
        customer = lookup_exact(email_field(payload))
        customer_id = customer.pk if customer and customer_eligible(customer) else None
        source = Method.DESK
    else:
        fail("lookup", "Enter a customer email or Athlete Pass verification code.")
    enrolment = session.enrolments.filter(customer_id=customer_id, status=CONFIRMED).select_related("customer", "attendance").first()
    if enrolment is None or not customer_eligible(enrolment.customer):
        return api_error("confirmed_enrolment_required", "No eligible confirmed enrolment matches this participant in this session.", 404)
    current = timing(session, timezone.now())
    entry = roster_entry(enrolment, session)
    eligible = current["classification"] in PRESENCE and entry["attendance"]["status"] == "unmarked"
    return JsonResponse({
        "participant": entry, "timing": current, "eligible": eligible, "source": source,
        "proof": lookup_proof(request.user, session, enrolment, source) if eligible else None,
    })


@endpoint("POST", fields=("enrolment", "proof"), verified=True)
@attendance_api
def checkin(request, payload, reference):
    session, _ = scoped_record(request, reference, "desk")
    record = check_in(request.user, session.pk, uuid_value(payload.get("enrolment"), "enrolment"),
                      text_field(payload, "proof", maximum=500))
    return JsonResponse({"attendance": attendance_payload(record, session)}, status=201)


@endpoint("POST", fields=("enrolments", "status"), verified=True)
@attendance_api
def mark_roster(request, payload, reference):
    session, _ = scoped_record(request, reference, "mark")
    raw = payload.get("enrolments")
    if not isinstance(raw, list) or not 1 <= len(raw) <= 50:
        fail("enrolments", "Select between one and fifty participants.")
    ids = {uuid_value(value, "enrolments") for value in raw}
    if len(ids) != len(raw):
        fail("enrolments", "Select each participant once.")
    saved = mark(request.user, session.pk, ids, selected_status(payload))
    return JsonResponse({"recorded": len(saved)}, status=201)


@endpoint("PATCH", fields=("status", "reason", "revision", "amendFinalized"), verified=True)
@attendance_api
def correct_roster(request, payload, reference, enrolment):
    session, _ = scoped_record(request, reference, "admin")
    record = correct(request.user, session.pk, enrolment, selected_status(payload),
                     text_field(payload, "reason", maximum=400), integer(payload, "revision", 0, 2**31 - 1),
                     request.session.get("identity_fresh_until"), amend_finalized=payload.get("amendFinalized") is True)
    return JsonResponse({"attendance": attendance_payload(record, session)})


@endpoint("POST", fields=("disposition", "reason"), verified=True)
@attendance_api
def finalize_roster(request, payload, reference):
    session, _ = scoped_record(request, reference, "admin")
    item, repeated = finalize(request.user, session.pk, text_field(payload, "disposition", maximum=10, required=False),
                              text_field(payload, "reason", maximum=400, required=False),
                              request.session.get("identity_fresh_until"))
    return JsonResponse({"finalization": finalization_data(item, audit=True)}, status=200 if repeated else 201)


@endpoint("GET", verified=True)
def customer_history(request, payload):
    if not customer_eligible(request.user):
        return forbidden()
    enrolments = TrainingEnrolment.objects.filter(customer=request.user, confirmed_at__isnull=False).select_related(
        "session__batch__programme__venue", "session__batch__programme__sport", "session__facility", "attendance",
    ).prefetch_related("session__coaches").order_by("-session__starts_at", "-pk")
    result = []
    count = Counter()
    for enrolment in enrolments:
        session = enrolment.session
        record = getattr(enrolment, "attendance", None)
        cancelled = session.status == SessionStatus.CANCELLED or enrolment.status != CONFIRMED
        if record and not cancelled:
            count[record.status] += 1
        result.append({
            "enrolment": str(enrolment.reference), "session": session_data(session),
            "attendance": attendance_payload(record, session), "cancelled": cancelled,
        })
    return JsonResponse({
        "results": result, "summary": {
            "attended": count[Status.PRESENT] + count[Status.LATE], "late": count[Status.LATE],
            "absent": count[Status.ABSENT], "excused": count[Status.EXCUSED],
        },
    })
