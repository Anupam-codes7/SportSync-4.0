import time
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core import signing
from django.db.models import Q
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from accounts.models import VenueRoleAssignment
from accounts.security import FRESH_PROOF_AGE, active_roles, lock_accounts
from config.mysql_transactions import mysql_transaction
from reservations.service import customer_eligible

from .models import AttendanceEvent, AttendanceFinalization, TrainingAttendance, TrainingEnrolment, TrainingSession

Role = VenueRoleAssignment.Role
Status = TrainingAttendance.Status
Method = TrainingAttendance.Method
SessionStatus = TrainingSession.Status
CONFIRMED = TrainingEnrolment.Status.CONFIRMED
PRESENCE = (Status.PRESENT, Status.LATE)
EXCUSED_OR_ABSENT = (Status.EXCUSED, Status.ABSENT)
LOOKUP_SALT = "sportsync.attendance.lookup.v1"


class AttendanceError(Exception):
    def __init__(self, code, message, status=409):
        self.code = code
        self.status = status
        super().__init__(message)


attendance_write = mysql_transaction(
    lambda: AttendanceError("attendance_busy", "Attendance is busy. Retry the operation.", 503), durable=False,
)


def role_permissions(actor, session):
    if not actor.is_authenticated or not actor.is_active or not actor.email_verified_at:
        return set()
    if actor.is_superuser:
        return {"admin", "mark", "desk"}
    roles = set(active_roles(actor).filter(venue_id=session.batch.programme.venue_id).values_list("role", flat=True))
    if Role.ADMIN in roles:
        return {"admin", "mark", "desk"}
    permissions = {"desk"} if Role.RECEPTION in roles else set()
    if Role.COACH in roles and session.coaches.filter(user_id=actor.pk).exists():
        permissions.add("mark")
    return permissions


def scoped_sessions(actor, sessions, *, desk=False):
    if not actor.is_authenticated or not actor.is_active or not actor.email_verified_at:
        return sessions.none()
    if actor.is_superuser:
        return sessions
    roles = active_roles(actor)
    venue_ids = roles.filter(role__in=[Role.ADMIN, Role.RECEPTION]).values("venue_id")
    scope = Q(batch__programme__venue_id__in=venue_ids)
    if not desk:
        scope |= Q(batch__programme__venue_id__in=roles.filter(role=Role.COACH).values("venue_id"), coaches__user=actor)
    return sessions.filter(scope).distinct()


def enforce_fresh(fresh_until):
    if type(fresh_until) not in (int, float) or time.time() >= fresh_until:
        raise AttendanceError("fresh_authentication_required", "Confirm your password to continue this attendance action.", 403)


def lock_session(actor, session_id, customers=()):
    accounts = lock_accounts(actor.pk, *customers)
    current = accounts.get(actor.pk)
    if not current or not constant_time_compare(current.get_session_auth_hash(), actor.get_session_auth_hash()):
        raise AttendanceError("authentication_required", "Sign in to continue.", 401)
    session = TrainingSession.objects.select_for_update().get(pk=session_id)
    return current, session, accounts


def require_permission(actor, session, permission):
    if permission not in role_permissions(actor, session):
        raise AttendanceError("attendance_forbidden", "You do not have permission for this attendance action.", 403)


def checkin_window(session, now):
    opens = session.starts_at - timedelta(minutes=settings.ATTENDANCE_CHECK_IN_OPEN_MINUTES)
    on_time_until = session.starts_at + timedelta(minutes=settings.ATTENDANCE_ON_TIME_GRACE_MINUTES)
    if session.status != SessionStatus.SCHEDULED:
        return "closed", opens, on_time_until
    if now < opens:
        return "early", opens, on_time_until
    if now >= session.ends_at:
        return "closed", opens, on_time_until
    return Status.LATE if now > on_time_until else Status.PRESENT, opens, on_time_until


def checked_status(session, now):
    result, _, _ = checkin_window(session, now)
    if result not in PRESENCE:
        message = "Check-in has not opened yet." if result == "early" else "The check-in window is closed."
        raise AttendanceError("checkin_window_closed", message)
    return result


def require_open_attendance(session):
    if AttendanceFinalization.objects.filter(session=session).exists():
        raise AttendanceError("attendance_finalized", "This attendance roster is finalized.")
    if session.status not in (SessionStatus.SCHEDULED, SessionStatus.COMPLETED):
        raise AttendanceError("session_unavailable", "Attendance is unavailable for this session.")


def require_confirmed(enrolment):
    if enrolment.status != CONFIRMED:
        raise AttendanceError("confirmed_enrolment_required", "A confirmed enrolment for this session is required.")


def write_decision(enrolment, status, method, actor, *, record=None, reason="", checked_at=None):
    previous = record.status if record else ""
    if record is None:
        record = TrainingAttendance(enrolment=enrolment, checked_in_at=checked_at)
    else:
        record.revision += 1
    record.status = status
    record.method = method
    record.recorded_by = actor
    record.save()
    AttendanceEvent.objects.create(attendance=record, revision=record.revision, previous_status=previous, status=status,
                                  method=method, checked_in_at=record.checked_in_at, reason=reason, actor=actor)
    return record


def lookup_proof(actor, session, enrolment, source):
    return signing.dumps([actor.pk, str(session.reference), str(enrolment.reference), source], salt=LOOKUP_SALT)


def lookup_method(actor, session, enrolment, proof):
    try:
        actor_id, session_ref, enrolment_ref, method = signing.loads(proof, salt=LOOKUP_SALT, max_age=FRESH_PROOF_AGE)
    except (signing.BadSignature, TypeError, ValueError):
        raise AttendanceError("lookup_expired", "Look up this participant again before checking in.") from None
    if (actor_id, session_ref, enrolment_ref) != (actor.pk, str(session.reference), str(enrolment.reference)) or method not in (
        Method.DESK, Method.PASS,
    ):
        raise AttendanceError("lookup_expired", "Look up this participant again before checking in.")
    return method


def attendance_payload(record, session):
    return {
        "status": record.status if record else "unmarked",
        "revision": record.revision if record else 0,
        "method": record.method if record else None,
        "checkedInAt": record.checked_in_at.isoformat() if record and record.checked_in_at else None,
        "localCheckedInAt": record.checked_in_at.astimezone(ZoneInfo(session.time_zone)).isoformat()
        if record and record.checked_in_at else None,
    }


@attendance_write
def check_in(actor, session_id, reference, proof):
    customer_id = TrainingEnrolment.objects.filter(reference=reference, session_id=session_id).values_list("customer_id", flat=True).first()
    if customer_id is None:
        raise AttendanceError("attendance_not_found", "Participant unavailable for this session.", 404)
    current, session, accounts = lock_session(actor, session_id, [customer_id])
    require_permission(current, session, "desk")
    require_open_attendance(session)
    enrolment = session.enrolments.get(reference=reference)
    require_confirmed(enrolment)
    if not customer_eligible(accounts[customer_id]):
        raise AttendanceError("customer_ineligible", "This customer is no longer eligible for check-in.")
    if TrainingAttendance.objects.filter(enrolment=enrolment).exists():
        raise AttendanceError("attendance_already_recorded", "Attendance is already recorded for this enrolment.")
    method = lookup_method(current, session, enrolment, proof)
    now = timezone.now()
    return write_decision(enrolment, checked_status(session, now), method, current, checked_at=now)


@attendance_write
def mark(actor, session_id, references, status):
    customer_ids = list(TrainingEnrolment.objects.filter(session_id=session_id, reference__in=references).values_list("customer_id", flat=True))
    current, session, accounts = lock_session(actor, session_id, customer_ids)
    require_permission(current, session, "mark")
    require_open_attendance(session)
    enrolments = list(session.enrolments.filter(reference__in=references).order_by("pk"))
    if len(enrolments) != len(references):
        raise AttendanceError("attendance_not_found", "Select only participants from this session.", 404)
    now = timezone.now()
    if status in PRESENCE and (len(references) != 1 or checked_status(session, now) != status):
        raise AttendanceError("attendance_classification", "Use the current server-classified check-in status for one participant.")
    if status in EXCUSED_OR_ABSENT and now < session.ends_at:
        raise AttendanceError("session_in_progress", "Mark absences and excused attendance after the session has ended.")
    for enrolment in enrolments:
        require_confirmed(enrolment)
        if status in PRESENCE and not customer_eligible(accounts[enrolment.customer_id]):
            raise AttendanceError("customer_ineligible", "This customer is no longer eligible for check-in.")
    if TrainingAttendance.objects.filter(enrolment__in=enrolments).exists():
        raise AttendanceError("attendance_already_recorded", "Attendance is already recorded for a selected participant.")
    return [write_decision(item, status, Method.ROSTER, current, checked_at=now if status in PRESENCE else None)
            for item in enrolments]


@attendance_write
def correct(actor, session_id, reference, status, reason, revision, fresh_until, *, amend_finalized=False):
    current, session, _ = lock_session(actor, session_id)
    require_permission(current, session, "admin")
    if not amend_finalized or session.status != SessionStatus.COMPLETED:
        require_open_attendance(session)
    enforce_fresh(fresh_until)
    enrolment = session.enrolments.filter(reference=reference).first()
    if enrolment is None:
        raise AttendanceError("attendance_not_found", "Participant unavailable for this session.", 404)
    require_confirmed(enrolment)
    record = TrainingAttendance.objects.filter(enrolment=enrolment).first()
    if revision != (record.revision if record else 0):
        raise AttendanceError("stale_attendance", "Attendance changed. Reload before correcting it.")
    if record and record.status == status:
        raise AttendanceError("attendance_unchanged", "Choose a different attendance status.")
    if timezone.now() < session.starts_at - timedelta(minutes=settings.ATTENDANCE_CHECK_IN_OPEN_MINUTES):
        raise AttendanceError("attendance_not_open", "Attendance cannot be corrected before the attendance window opens.")
    result = write_decision(enrolment, status, Method.CORRECTION, current, record=record, reason=reason)
    if AttendanceFinalization.objects.filter(session=session).exists():
        from athlete_progress.service import refresh_after_commit
        refresh_after_commit((enrolment.customer_id,))
    return result


@attendance_write
def finalize(actor, session_id, disposition, reason, fresh_until):
    current, session, _ = lock_session(actor, session_id)
    require_permission(current, session, "admin")
    record = AttendanceFinalization.objects.filter(session=session).first()
    if record:
        return record, True
    enforce_fresh(fresh_until)
    if session.status == SessionStatus.CANCELLED:
        if disposition != "retain" or not reason or not TrainingAttendance.objects.filter(enrolment__session=session).exists():
            raise AttendanceError("attendance_disposition_required", "Explicitly retain the cancelled session’s recorded evidence with a reason.")
    elif session.status == SessionStatus.COMPLETED:
        unmarked = list(session.enrolments.filter(status=CONFIRMED, attendance__isnull=True).order_by("pk"))
        if unmarked:
            if disposition not in EXCUSED_OR_ABSENT or not reason:
                raise AttendanceError("unmarked_attendance", "Resolve all unmarked participants or record an explicit disposition and reason.")
            for enrolment in unmarked:
                write_decision(enrolment, disposition, Method.FINALIZATION, current, reason=reason)
        elif disposition:
            raise AttendanceError("attendance_disposition_unneeded", "There are no unmarked participants to resolve.")
    else:
        raise AttendanceError("session_completion_required", "Complete the session before finalizing attendance.")
    result = AttendanceFinalization.objects.create(session=session, actor=current, disposition=disposition, reason=reason)
    if session.status == SessionStatus.COMPLETED:
        from athlete_progress.service import refresh_after_commit
        ids = tuple(session.enrolments.filter(status=CONFIRMED).values_list("customer_id", flat=True))
        refresh_after_commit(ids)
    return result, False
