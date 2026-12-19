from datetime import date, timedelta
from uuid import UUID

from config.workflow_policy import synthetic_data_visible
from django.http import JsonResponse
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from accounts.models import VenueRoleAssignment
from accounts.security import active_roles, api_error, lock_accounts
from accounts.views import endpoint, text_field

from .models import CoachProfile, Publication, TrainingAttendance, TrainingBatch, TrainingProgramme, TrainingSession
from .enrolment_state import Seat, capacity_payload
from .records import fail, ids, integer, programme_records, row_id, supported_coach
from .scheduling import (
    SESSION_FIELDS, Status, ScheduleConflict, assert_available, assignment, calendar_date, interval_conflicts,
    lock_resources, occurrence_times, public_session, session_times, store_occurrence, terminate_session, venue_zone,
)
from .views import admin_scope, coach_link, forbidden, in_scope, missing, option, query, write_transaction


def batch_data(batch):
    programme = batch.programme
    return {
        "id": batch.pk, "reference": str(batch.reference), "name": batch.name,
        "programme": {"reference": str(programme.reference), "name": programme.name}, "venue": option(programme.venue, True),
        "sport": option(programme.sport, True), "timeZone": programme.venue.time_zone, "isSynthetic": batch.is_synthetic,
    }


def records():
    return TrainingSession.objects.select_related("batch__programme__venue", "batch__programme__sport", "facility__venue").prefetch_related("coaches")


def session_data(session, *, private=False, own=False, now=None):
    programme = session.batch.programme
    return {
        "reference": str(session.reference), "programme": {"reference": str(programme.reference), "name": programme.name},
        "batch": {"name": session.batch.name, **({"id": session.batch_id} if private else {})},
        "venue": option(programme.venue, private), "sport": option(programme.sport, private),
        "facility": option(session.facility, private), "coaches": [coach_link(coach, private) for coach in session.coaches.all()],
        "status": session.status, "isSynthetic": session.batch.is_synthetic or programme.is_synthetic,
        **session_times(session, now=now),
        **({"revision": session.revision, "updatedAt": session.updated_at} if private or own else {}),
        **({"cancellationReason": session.cancellation_reason, "cancelledAt": session.cancelled_at,
            "completedAt": session.completed_at} if private else {}),
    }


def locked_actor(request, coach_ids=()):
    coach_accounts = CoachProfile.objects.filter(pk__in=coach_ids).values_list("user_id", flat=True)
    return lock_accounts(request.user.pk, *coach_accounts).get(request.user.pk)


def actor_scope(request, actor):
    if actor is None or not constant_time_compare(actor.get_session_auth_hash(), request.user.get_session_auth_hash()):
        return set()
    return admin_scope(actor)


@endpoint("GET", verified=True)
def schedule_options(request, payload):
    scope = admin_scope(request.user)
    if scope == set():
        return forbidden()
    programmes = in_scope(programme_records().exclude(status=Publication.ARCHIVED), "venue_id", scope)
    batches = list(in_scope(TrainingBatch.objects.select_related("programme__venue", "programme__sport"), "programme__venue_id", scope))
    programmes = list(programmes)
    venues = {}
    sports = {}
    for programme in [*programmes, *(batch.programme for batch in batches)]:
        venue, sport = programme.venue, programme.sport
        if venue.pk not in venues:
            venues[venue.pk] = {**option(venue, True), "timeZone": venue.time_zone,
                                "today": timezone.localdate(timezone=venue_zone(venue)).isoformat()}
        sports[sport.pk] = option(sport, True)
    values = []
    for programme in programmes:
        venue, sport = programme.venue, programme.sport
        values.append({
            "id": programme.pk, "name": programme.name, "reference": str(programme.reference),
            "venue": venue.pk, "sport": sport.pk, "status": programme.status,
            "coaches": [coach_link(coach, True) for coach in programme.coaches.all()
                        if supported_coach(coach, venue.pk, sport.pk)],
            "facilities": [facility.pk for facility in programme.facilities.all()],
        })
    return JsonResponse({"programmes": values, "batches": [batch_data(batch) for batch in batches],
                         "venues": list(venues.values()), "sports": list(sports.values())})


@endpoint("POST", fields=("programme", "name"), verified=True)
@write_transaction
def create_batch(request, payload):
    actor = locked_actor(request)
    scope = actor_scope(request, actor)
    if scope == set():
        return forbidden()
    programme = in_scope(TrainingProgramme.objects.select_for_update(), "venue_id", scope).filter(
        pk=row_id(payload, "programme"),
    ).exclude(status=Publication.ARCHIVED).first()
    if programme is None:
        return missing()
    batch = TrainingBatch.objects.create(programme=programme, name=text_field(payload, "name", maximum=120),
                                         created_by=actor, updated_by=actor)
    return JsonResponse({"batch": batch_data(batch)}, status=201)


@endpoint("PATCH", fields=("name",), verified=True)
@write_transaction
def rename_batch(request, payload, reference):
    actor = locked_actor(request)
    scope = actor_scope(request, actor)
    if scope == set():
        return forbidden()
    batch = in_scope(TrainingBatch.objects.all(), "programme__venue_id", scope).filter(reference=reference).first()
    if batch is None:
        return missing()
    programme = TrainingProgramme.objects.select_for_update().get(pk=batch.programme_id)
    if programme.status == Publication.ARCHIVED:
        fail("name", "Batches from archived programmes are read-only.")
    batch.name = text_field(payload, "name", maximum=120)
    batch.updated_by = actor
    batch.save(update_fields=["name", "updated_by", "updated_at"])
    return JsonResponse({"batch": batch_data(batch)})


@endpoint("GET", verified=True)
def calendar(request, payload):
    scope = admin_scope(request.user)
    if scope == set():
        return forbidden()
    first = calendar_date(query(request, "date"))
    if first > date.max - timedelta(days=7):
        fail("date", "Choose a calendar date in the supported range.")
    value = query(request, "days") or "7"
    if value not in {"1", "7"}:
        fail("days", "Choose a one-day or seven-day view.")
    days = int(value)
    sessions = in_scope(records(), "batch__programme__venue_id", scope).filter(
        local_date__gte=first, local_date__lt=first + timedelta(days=days),
    )
    for key, field in (("venue", "batch__programme__venue__slug"), ("sport", "batch__programme__sport__slug"), ("status", "status")):
        if value := query(request, key):
            sessions = sessions.filter(**{field: value})
    now = timezone.now()
    return JsonResponse({"results": [session_data(session, private=True, now=now) for session in sessions]})


def conflict_response(error):
    return api_error("schedule_conflict", str(error), 409, fields={"dates": [error.date]})


@endpoint("POST", fields=SESSION_FIELDS, verified=True)
def create_sessions(request, payload):
    try:
        return _create_sessions(request, payload)
    except ScheduleConflict as error:
        return conflict_response(error)


@write_transaction
def _create_sessions(request, payload):
    if admin_scope(request.user) == set():
        return forbidden()
    action = text_field(payload, "action", maximum=12)
    if action not in {"preview", "draft", "publish"}:
        fail("action", "Choose preview, draft or publish.")
    coach_ids = ids(payload, "coaches")
    actor = locked_actor(request, coach_ids)
    scope = actor_scope(request, actor)
    if scope == set():
        return forbidden()
    batch = in_scope(TrainingBatch.objects.all(), "programme__venue_id", scope).filter(pk=row_id(payload, "batch")).first()
    if batch is None:
        return missing()
    programme = TrainingProgramme.objects.select_for_update().get(pk=batch.programme_id)
    batch.programme = programme
    facility_id = row_id(payload, "facility")
    facility = lock_resources({facility_id}, coach_ids).get(facility_id)
    zone = venue_zone(programme.venue)
    coaches = assignment(programme, facility, coach_ids, publishing=action == "publish")
    occurrences = occurrence_times(payload, zone)
    issues = interval_conflicts(batch, facility, coach_ids, occurrences, zone)
    if action == "preview":
        return JsonResponse({"occurrences": [
            {**issue, "localStartsAt": start.astimezone(zone).isoformat(), "localEndsAt": end.astimezone(zone).isoformat()}
            for issue, (_, start, end) in zip(issues, occurrences, strict=True)
        ], "timeZone": zone.key})
    assert_available(issues)
    status = Status.SCHEDULED if action == "publish" else Status.DRAFT
    result = [store_occurrence(batch, facility, coaches, occurrence, zone, status, actor) for occurrence in occurrences]
    return JsonResponse({"results": [session_data(session, private=True) for session in result]}, status=201)


@endpoint("GET", "PATCH", fields=SESSION_FIELDS, verified=True)
def session_detail(request, payload, reference):
    try:
        return _session_detail(request, payload, reference)
    except ScheduleConflict as error:
        return conflict_response(error)


@write_transaction
def _session_detail(request, payload, reference):
    scope = admin_scope(request.user)
    if scope == set():
        return forbidden()
    if request.method == "GET":
        session = in_scope(records(), "batch__programme__venue_id", scope).filter(reference=reference).first()
        if session is None:
            return missing()
        return JsonResponse({"session": session_data(session, private=True), "changes": list(
            session.changes.values("revision", "recorded_at", "snapshot"),
        ), "hasAttendance": TrainingAttendance.objects.filter(enrolment__session=session).exists()})
    existing = in_scope(TrainingSession.objects.all(), "batch__programme__venue_id", scope).filter(reference=reference).first()
    if existing is None:
        return missing()
    action = text_field(payload, "action", maximum=12)
    if action not in {"edit", "preview", "publish", "cancel", "complete"}:
        fail("action", "Choose a supported session operation.")
    if "batch" in payload:
        fail("batch", "A saved session keeps its training batch.")
    revision = integer(payload, "revision", 1, 2**31 - 1)
    old_ids = set(existing.coaches.values_list("pk", flat=True))
    coach_ids = ids(payload, "coaches") if action in {"edit", "preview"} else old_ids
    actor = locked_actor(request, coach_ids | old_ids)
    scope = actor_scope(request, actor)
    if scope == set() or (scope is not None and existing.batch.programme.venue_id not in scope):
        return forbidden()
    programme = TrainingProgramme.objects.select_for_update().get(pk=existing.batch.programme_id)
    session = TrainingSession.objects.select_for_update().get(pk=existing.pk)
    if session.revision != revision:
        return api_error("stale_session", "This session changed. Reload the record and try again.", 409)
    if session.status not in (Status.DRAFT, Status.SCHEDULED):
        fail("action", "Cancelled and completed sessions are read-only.")
    editing = action in {"edit", "preview"}
    facility_id = row_id(payload, "facility") if editing else session.facility_id
    facility = lock_resources({facility_id, session.facility_id}, coach_ids | old_ids).get(facility_id)
    if action in {"cancel", "complete"}:
        reason = text_field(payload, "reason", maximum=400) if action == "cancel" else ""
        disposition = text_field(payload, "attendanceDisposition", maximum=24, required=False)
        return JsonResponse({"session": session_data(terminate_session(
            session, actor, action, reason, attendance_disposition=disposition,
        ), private=True)})
    if session.starts_at <= timezone.now() and (session.status == Status.SCHEDULED or not editing):
        fail("action", "An already-started session cannot be published or rescheduled.")
    if action == "publish" and session.status != Status.DRAFT:
        fail("action", "Only a draft can be published.")
    zone = venue_zone(programme.venue)
    if not editing and zone.key != session.time_zone:
        fail("dates", "The venue time zone changed. Edit the draft’s local time before publishing.")
    status = Status.SCHEDULED if action == "publish" else session.status
    coaches = assignment(programme, facility, coach_ids, publishing=status == Status.SCHEDULED)
    occurrences = occurrence_times(payload, zone, single=True) if editing else [(session.local_date, session.starts_at, session.ends_at)]
    _, start, end = occurrences[0]
    if (facility.pk != session.facility_id or start != session.starts_at or end != session.ends_at) and session.enrolments.filter(
        status=Seat.CONFIRMED,
    ).exists():
        fail("dates", "A confirmed enrolment prevents changing this session’s time or facility. Cancel the session and create a replacement.")
    if session.enrolment_capacity is not None and session.enrolment_capacity > facility.participant_capacity:
        fail("facility", "Reduce the configured enrolment capacity before using this facility.")
    issues = interval_conflicts(session.batch, facility, coach_ids, occurrences, zone, exclude=session.pk)
    if action == "preview":
        return JsonResponse({"occurrences": [
            {**issues[0], "localStartsAt": occurrences[0][1].astimezone(zone).isoformat(),
             "localEndsAt": occurrences[0][2].astimezone(zone).isoformat()}
        ], "timeZone": zone.key})
    assert_available(issues)
    saved = store_occurrence(session.batch, facility, coaches, occurrences[0], zone, status, actor, session=session)
    return JsonResponse({"session": session_data(saved, private=True)})


@endpoint("GET")
def public_schedule(request, payload, kind, reference):
    now = timezone.now()
    sessions = records().filter(status=Status.SCHEDULED, starts_at__gt=now, batch__programme__status=Publication.PUBLISHED)
    if not synthetic_data_visible():
        sessions = sessions.filter(batch__is_synthetic=False, batch__programme__is_synthetic=False, batch__programme__venue__is_synthetic=False)
    if kind == "programme":
        sessions = sessions.filter(batch__programme__reference=reference)
    else:
        sessions = sessions.filter(coaches__reference=reference)
    programme_map = {programme.pk: programme for programme in programme_records().filter(
        pk__in=sessions.order_by().values("batch__programme_id"),
    )}
    results = []
    for session in sessions:
        programme = programme_map.get(session.batch.programme_id)
        if not programme or not public_session(session, programme):
            continue
        results.append({**session_data(session, now=now), "availability": capacity_payload(session, now=now)})
        if len(results) == 30:
            break
    return JsonResponse({"results": results}, headers={"Cache-Control": "no-store"})


@endpoint("GET", verified=True)
def own_schedule(request, payload):
    scope = set(active_roles(request.user).filter(role=VenueRoleAssignment.Role.COACH).values_list("venue_id", flat=True))
    if not scope:
        return forbidden()
    sessions = records().filter(coaches__user=request.user, batch__programme__venue_id__in=scope).exclude(status=Status.DRAFT)
    now = timezone.now()
    return JsonResponse({
        "upcoming": [session_data(session, own=True, now=now) for session in sessions.filter(status=Status.SCHEDULED, ends_at__gt=now)[:60]],
        "history": [session_data(session, own=True, now=now) for session in sessions.exclude(
            status=Status.SCHEDULED, ends_at__gt=now,
        ).order_by("-starts_at", "-pk")[:60]],
    })
