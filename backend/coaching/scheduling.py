import re
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils import timezone

from catalogue.availability import interval_schedule_issue, wall_instants
from catalogue.models import Facility
from reservations.service import confirmed_intervals, digest, public_facility, training_intervals

from .models import CoachProfile, Publication, SessionChange, TrainingAttendance, TrainingSession
from .enrolment_state import close_session_enrolments, close_waitlist
from .records import coach_records, fail, ids, public_coach_venues, public_programme, row_id, supported_coach


TIMING_FIELDS = ("facility", "coaches", "dates", "startTime", "endTime", "endNextDay")
SESSION_FIELDS = ("batch", *TIMING_FIELDS, "action", "revision", "reason", "attendanceDisposition")
Status = TrainingSession.Status


class ScheduleConflict(Exception):
    def __init__(self, date, message):
        self.date = date
        super().__init__(message)


def calendar_date(value, field="date"):
    try:
        if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return date.fromisoformat(value)
    except ValueError:
        pass
    fail(field, "Enter a valid date in YYYY-MM-DD format.")


def clock(value, field):
    try:
        if isinstance(value, str) and re.fullmatch(r"[0-9]{2}:[0-9]{2}", value):
            return time.fromisoformat(value)
    except ValueError:
        pass
    fail(field, "Enter a valid venue-local time in HH:MM format.")


def venue_zone(venue):
    try:
        return ZoneInfo(venue.time_zone)
    except (ValueError, ZoneInfoNotFoundError):
        fail("timeZone", "The venue time zone is unavailable.")


def occurrence_times(payload, zone, *, single=False):
    dates = payload.get("dates")
    limit = 1 if single else 24
    if not isinstance(dates, list) or not 1 <= len(dates) <= limit:
        fail("dates", f"Choose between 1 and {limit} occurrence dates." if not single else "Choose one occurrence date.")
    days = [calendar_date(value, "dates") for value in dates]
    if len(set(days)) != len(days):
        fail("dates", "Choose distinct occurrence dates.")
    begins = clock(payload.get("startTime"), "startTime")
    closes = clock(payload.get("endTime"), "endTime")
    overnight = payload.get("endNextDay", False)
    if type(overnight) is not bool:
        fail("endNextDay", "Indicate whether the session ends the following day.")
    result = []
    for day in sorted(days):
        try:
            end_day = day + timedelta(days=overnight)
            starts = wall_instants(datetime.combine(day, begins), zone)
            ends = wall_instants(datetime.combine(end_day, closes), zone)
        except (OverflowError, ValueError):
            fail("dates", "These dates are outside the supported date range.")
        if len(starts) != 1 or len(ends) != 1:
            fail("dates", f"{day.isoformat()} includes an ambiguous or nonexistent venue-local time. Choose another time.")
        start, end = next(iter(starts)), next(iter(ends))
        if start >= end:
            fail("endTime", "The end must follow the start.")
        result.append((day, start, end))
    return result


def lock_resources(facility_ids, coach_ids):
    # Existing inventory mutations lock facilities before reading their schedules.
    # Use ordered primary key reads for changes involving more than one resource.
    facilities = {}
    for pk in sorted(facility_ids):
        facility = Facility.objects.select_for_update().filter(pk=pk).first()
        if facility:
            facilities[pk] = facility
    for pk in sorted(coach_ids):
        CoachProfile.objects.select_for_update().filter(pk=pk).first()
    return facilities


def assignment(programme, facility, coach_ids, *, publishing):
    if programme.status == Publication.ARCHIVED:
        fail("batch", "Choose a batch from a current training programme.")
    venue = programme.venue
    if not facility or facility.venue_id != venue.pk or not facility.is_active:
        fail("facility", "Choose an active facility at this batch’s venue.")
    if not venue.sports.filter(pk=programme.sport_id).exists() or not facility.sports.filter(pk=programme.sport_id).exists():
        fail("facility", "Choose a facility and venue that support this programme’s sport.")
    allowed_facilities = programme.facilities.all()
    if allowed_facilities.exists() and not allowed_facilities.filter(pk=facility.pk).exists():
        fail("facility", "Choose a facility assigned to this training programme.")
    assigned = set(programme.coaches.values_list("pk", flat=True))
    coaches = list(coach_records().filter(pk__in=coach_ids))
    if not coach_ids or not coach_ids <= assigned or len(coaches) != len(coach_ids) or any(
        not supported_coach(coach, venue.pk, programme.sport_id) for coach in coaches
    ):
        fail("coaches", "Choose active, eligible coaches assigned to the programme, venue and sport.")
    if publishing and (
        programme.status != Publication.PUBLISHED or not programme.sport.is_published or not public_facility(facility)
        or any(not any(item.pk == venue.pk for item in public_coach_venues(coach)) for coach in coaches)
    ):
        fail("batch", "Scheduling for publication requires a published programme, venue, sport, facility and coach profiles.")
    return coaches


def public_session(session, programme):
    allowed = {coach.pk for coach in programme.coaches.all()
               if any(venue.pk == programme.venue_id for venue in public_coach_venues(coach))}
    return (
        public_programme(programme) and public_facility(session.facility)
        and all(coach.pk in allowed for coach in session.coaches.all())
        and session.facility.sports.filter(pk=programme.sport_id).exists()
    )


def allocation_key(batch, facility, start, end):
    return digest(f"{batch.pk}/{facility.pk}/{start.isoformat()}/{end.isoformat()}")


def interval_conflicts(batch, facility, coach_ids, occurrences, zone, *, exclude=None):
    from sports_events.availability import facility_events

    now = timezone.now()
    issues = []
    previous_end = None
    for day, start, end in occurrences:
        same_coach = TrainingSession.objects.filter(
            coaches__in=coach_ids, status=Status.SCHEDULED, starts_at__lt=end, ends_at__gt=start,
        ).exclude(pk=exclude)
        key = allocation_key(batch, facility, start, end)
        if start <= now:
            message = "Choose a session start in the future."
        elif previous_end and start < previous_end:
            message = "Selected occurrences overlap one another."
        elif issue := interval_schedule_issue(facility, start, end, zone):
            message = issue
        elif TrainingSession.objects.filter(allocation_key=key).exclude(pk=exclude).exists():
            message = "This batch already has an occurrence at this facility and time."
        elif confirmed_intervals(facility, start, end).exists():
            message = "A confirmed reservation overlaps this facility interval."
        elif training_intervals(facility, start, end).exclude(pk=exclude).exists():
            message = "A scheduled training session overlaps this facility interval."
        elif facility_events(facility, start, end).exists():
            message = "A scheduled event overlaps this facility interval."
        elif same_coach.exists():
            message = "An assigned coach already has an overlapping session."
        else:
            message = ""
        issues.append({"date": day.isoformat(), "message": message})
        previous_end = end if previous_end is None else max(previous_end, end)
    return issues


def assert_available(issues):
    for issue in issues:
        if issue["message"]:
            raise ScheduleConflict(issue["date"], issue["message"])


def session_times(session, *, now=None):
    zone = ZoneInfo(session.time_zone)
    current = now or timezone.now()
    timing = "elapsed" if current >= session.ends_at else "in_progress" if current >= session.starts_at else "upcoming"
    return {
        "startsAt": session.starts_at.astimezone(UTC).isoformat(),
        "endsAt": session.ends_at.astimezone(UTC).isoformat(),
        "localStartsAt": session.starts_at.astimezone(zone).isoformat(),
        "localEndsAt": session.ends_at.astimezone(zone).isoformat(),
        "date": session.local_date.isoformat(), "timeZone": zone.key, "timing": timing,
        "durationMinutes": int((session.ends_at - session.starts_at).total_seconds() // 60),
    }


def record_change(session, actor):
    SessionChange.objects.create(session=session, revision=session.revision, actor=actor, snapshot={
        "status": session.status, "startsAt": session.starts_at.isoformat(), "endsAt": session.ends_at.isoformat(),
        "timeZone": session.time_zone, "facility": session.facility_id, "cancellationReason": session.cancellation_reason,
        "coaches": list(session.coaches.order_by("pk").values_list("pk", flat=True)),
        **({"attendanceReviewRequired": TrainingAttendance.objects.filter(enrolment__session=session).exists()}
           if session.status == Status.CANCELLED else {}),
    })


def store_occurrence(batch, facility, coaches, occurrence, zone, status, actor, *, session=None, reference=None):
    day, start, end = occurrence
    if session is None:
        session = TrainingSession(batch=batch, created_by=actor)
        if reference is not None:
            session.reference = reference
    else:
        session.revision += 1
    session.facility = facility
    session.starts_at = start
    session.ends_at = end
    session.local_date = day
    session.time_zone = zone.key
    session.status = status
    session.updated_by = actor
    session.allocation_key = allocation_key(batch, facility, start, end)
    session.save()
    session.coaches.set(coaches)
    record_change(session, actor)
    return session


def terminate_session(session, actor, action, reason="", *, attendance_disposition=""):
    now = timezone.now()
    if session.status not in (Status.DRAFT, Status.SCHEDULED):
        fail("action", "Cancelled and completed sessions are read-only.")
    if action == "complete":
        if session.status != Status.SCHEDULED or session.ends_at > now:
            fail("action", "Confirm completion only after a scheduled session ends.")
        session.status = Status.COMPLETED
        session.completed_at = now
        close_waitlist(session, actor)
    else:
        if (TrainingAttendance.objects.filter(enrolment__session=session).exists()
                and attendance_disposition != "retain_for_review"):
            fail("attendanceDisposition", "Confirm that the recorded attendance will be retained for administrative review.")
        session.status = Status.CANCELLED
        session.cancelled_at = now
        session.cancellation_reason = reason
        session.allocation_key = None
        close_session_enrolments(session, actor, reason)
    session.updated_by = actor
    session.revision += 1
    session.save()
    record_change(session, actor)
    return session
