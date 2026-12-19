import uuid

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q


class Publication(models.TextChoices):
    DRAFT = "draft", "Draft"
    PUBLISHED = "published", "Published"
    ARCHIVED = "archived", "Archived"


class CoachProfile(models.Model):
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="coach_profile")
    display_name = models.CharField(max_length=120)
    portrait = models.CharField(max_length=240, blank=True, validators=[RegexValidator(
        r"\A/media/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+\.(?:webp|avif|jpg|jpeg|png)\Z",
        "Use an approved bundled image under /media/.",
    )])
    biography = models.CharField(max_length=2000, blank=True)
    experience_years = models.PositiveSmallIntegerField()
    philosophy = models.CharField(max_length=1000, blank=True)
    focus = models.CharField(max_length=600, blank=True)
    primary_sport = models.ForeignKey("catalogue.Sport", on_delete=models.PROTECT, related_name="+")
    specializations = models.ManyToManyField("catalogue.Sport", related_name="specialist_coaches", blank=True)
    venues = models.ManyToManyField("catalogue.Venue", related_name="coach_profiles")
    status = models.CharField(max_length=12, choices=Publication, default=Publication.DRAFT)
    is_synthetic = models.BooleanField(default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_name", "pk"]
        indexes = [models.Index(fields=["status", "display_name"], name="coach_status_name_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=Publication.values), name="coach_status_valid"),
            models.CheckConstraint(condition=Q(experience_years__lte=80), name="coach_experience_valid"),
        ]


class Qualification(models.Model):
    coach = models.ForeignKey(CoachProfile, on_delete=models.PROTECT, related_name="qualifications")
    title = models.CharField(max_length=120)
    issuer = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["title", "issuer"]
        constraints = [models.UniqueConstraint(fields=["coach", "title", "issuer"], name="coach_qualification_unique")]


class TrainingProgramme(models.Model):
    class Level(models.TextChoices):
        BEGINNER = "beginner", "Beginner"
        INTERMEDIATE = "intermediate", "Intermediate"
        ADVANCED = "advanced", "Advanced"
        ALL_LEVELS = "all_levels", "All levels"

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=120)
    sport = models.ForeignKey("catalogue.Sport", on_delete=models.PROTECT)
    venue = models.ForeignKey("catalogue.Venue", on_delete=models.PROTECT, related_name="training_programmes")
    description = models.CharField(max_length=2000, blank=True)
    objectives = models.CharField(max_length=1000, blank=True)
    audience = models.CharField(max_length=600, blank=True)
    level = models.CharField(max_length=16, choices=Level)
    duration_minutes = models.PositiveIntegerField(null=True, blank=True)
    coaches = models.ManyToManyField(CoachProfile, related_name="programmes", blank=True)
    facilities = models.ManyToManyField("catalogue.Facility", related_name="training_programmes", blank=True)
    status = models.CharField(max_length=12, choices=Publication, default=Publication.DRAFT)
    is_synthetic = models.BooleanField(default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "pk"]
        indexes = [models.Index(fields=["status", "venue", "sport"], name="training_public_scope_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=Publication.values), name="training_status_valid"),
            models.CheckConstraint(condition=Q(level__in=["beginner", "intermediate", "advanced", "all_levels"]),
                                   name="training_level_valid"),
            models.CheckConstraint(condition=Q(duration_minutes__isnull=True) | Q(duration_minutes__gte=1),
                                   name="training_duration_positive"),
        ]


class TrainingBatch(models.Model):
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    programme = models.ForeignKey(TrainingProgramme, on_delete=models.PROTECT, related_name="batches")
    name = models.CharField(max_length=120)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_synthetic = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["name", "pk"]
        constraints = [models.UniqueConstraint(fields=["programme", "name"], name="training_batch_name_unique")]


class TrainingSession(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SCHEDULED = "scheduled", "Scheduled"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed"

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    batch = models.ForeignKey(TrainingBatch, on_delete=models.PROTECT, related_name="sessions")
    facility = models.ForeignKey("catalogue.Facility", on_delete=models.PROTECT, related_name="training_sessions")
    coaches = models.ManyToManyField(CoachProfile, through="SessionCoach", related_name="training_sessions")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    local_date = models.DateField()
    time_zone = models.CharField(max_length=64)
    enrolment_capacity = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status, default=Status.DRAFT)
    cancellation_reason = models.CharField(max_length=400, blank=True)
    cancelled_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True)
    allocation_key = models.CharField(max_length=64, null=True, unique=True, editable=False)
    revision = models.PositiveIntegerField(default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["starts_at", "pk"]
        indexes = [
            models.Index(fields=["facility", "status", "starts_at", "ends_at"], name="session_facility_interval"),
            models.Index(fields=["batch", "status", "local_date"], name="session_batch_calendar"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(starts_at__lt=models.F("ends_at")), name="session_positive_interval"),
            models.CheckConstraint(condition=Q(revision__gte=1), name="session_positive_revision"),
            models.CheckConstraint(condition=Q(enrolment_capacity__isnull=True) | Q(enrolment_capacity__gt=0),
                                   name="training_enrolment_capacity"),
            models.CheckConstraint(condition=(
                Q(status="cancelled", cancelled_at__isnull=False, completed_at__isnull=True, allocation_key__isnull=True)
                & ~Q(cancellation_reason="")
            ) | (
                Q(status__in=["draft", "scheduled", "completed"], cancelled_at__isnull=True, allocation_key__isnull=False,
                  cancellation_reason="")
                & (Q(status="completed", completed_at__isnull=False) | (~Q(status="completed") & Q(completed_at__isnull=True)))
            ), name="session_lifecycle_valid"),
        ]


class SessionCoach(models.Model):
    session = models.ForeignKey(TrainingSession, on_delete=models.PROTECT)
    coach = models.ForeignKey(CoachProfile, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["session", "coach"], name="session_coach_unique")]


class SessionChange(models.Model):
    session = models.ForeignKey(TrainingSession, on_delete=models.PROTECT, related_name="changes")
    revision = models.PositiveIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(auto_now_add=True)
    snapshot = models.JSONField()

    class Meta:
        ordering = ["revision"]
        constraints = [models.UniqueConstraint(fields=["session", "revision"], name="session_change_revision_unique")]


class TrainingEnrolment(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        WAITLISTED = "waitlisted", "Waitlisted"
        CUSTOMER_CANCELLED = "customer_cancelled", "Cancelled by customer"
        STAFF_CANCELLED = "staff_cancelled", "Cancelled by staff"
        SESSION_CANCELLED = "session_cancelled", "Session cancelled"
        WITHDRAWN = "withdrawn", "Waitlist withdrawn"
        INELIGIBLE = "ineligible", "Waitlist eligibility ended"
        EXPIRED = "expired", "Waitlist expired"

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    session = models.ForeignKey(TrainingSession, on_delete=models.PROTECT, related_name="enrolments")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="training_enrolments")
    status = models.CharField(max_length=20, choices=Status)
    active = models.BooleanField(null=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    confirmed_at = models.DateTimeField(null=True)
    waitlisted_at = models.DateTimeField(null=True)
    closed_at = models.DateTimeField(null=True)
    is_synthetic = models.BooleanField(default=False, editable=False)

    class Meta:
        indexes = [
            models.Index(fields=["session", "status", "waitlisted_at", "id"], name="training_waitlist_fifo"),
            models.Index(fields=["customer", "status"], name="training_customer_state"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["session", "customer", "active"], name="training_one_active_customer"),
            models.CheckConstraint(condition=Q(status__in=[
                "confirmed", "waitlisted", "customer_cancelled", "staff_cancelled", "session_cancelled",
                "withdrawn", "ineligible", "expired",
            ]), name="training_enrolment_status"),
            models.CheckConstraint(condition=(
                Q(status__in=["confirmed", "waitlisted"], active=True, active__isnull=False, closed_at__isnull=True)
                | (~Q(status__in=["confirmed", "waitlisted"]) & Q(active__isnull=True, closed_at__isnull=False))
            ), name="training_enrolment_active"),
            models.CheckConstraint(condition=(
                (~Q(status="confirmed") | Q(confirmed_at__isnull=False))
                & (~Q(status="waitlisted") | Q(waitlisted_at__isnull=False, confirmed_at__isnull=True))
                & (Q(waitlisted_at__isnull=False) | Q(confirmed_at__isnull=False))
            ), name="training_enrolment_lifecycle"),
        ]


class EnrolmentEvent(models.Model):
    enrolment = models.ForeignKey(TrainingEnrolment, on_delete=models.PROTECT, related_name="events")
    from_status = models.CharField(max_length=20, choices=TrainingEnrolment.Status, blank=True)
    to_status = models.CharField(max_length=20, choices=TrainingEnrolment.Status)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    reason = models.CharField(max_length=400, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["recorded_at", "pk"]


class EnrolmentRequest(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    key_digest = models.CharField(max_length=64)
    payload_digest = models.CharField(max_length=64)
    enrolment = models.ForeignKey(TrainingEnrolment, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["actor", "key_digest"], name="training_actor_request_key")]


class TrainingAttendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        LATE = "late", "Late"
        ABSENT = "absent", "Absent"
        EXCUSED = "excused", "Excused"

    class Method(models.TextChoices):
        DESK = "desk", "Manual check-in"
        PASS = "athlete_pass", "Athlete Pass lookup"
        ROSTER = "roster", "Roster decision"
        CORRECTION = "correction", "Administrative correction"
        FINALIZATION = "finalization", "Finalization disposition"

    enrolment = models.OneToOneField(TrainingEnrolment, on_delete=models.PROTECT, related_name="attendance")
    status = models.CharField(max_length=10, choices=Status)
    method = models.CharField(max_length=14, choices=Method)
    checked_in_at = models.DateTimeField(null=True, blank=True, editable=False)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(status__in=["present", "late", "absent", "excused"]),
                                   name="attendance_status_valid"),
            models.CheckConstraint(condition=Q(method__in=["desk", "athlete_pass", "roster", "correction", "finalization"]),
                                   name="attendance_method_valid"),
            models.CheckConstraint(condition=(
                Q(method__in=["desk", "athlete_pass"], status__in=["present", "late"], checked_in_at__isnull=False)
                | ~Q(method__in=["desk", "athlete_pass"])
            ), name="attendance_checkin_evidence"),
            models.CheckConstraint(condition=Q(revision__gte=1), name="attendance_positive_revision"),
        ]


class AttendanceEvent(models.Model):
    attendance = models.ForeignKey(TrainingAttendance, on_delete=models.PROTECT, related_name="events")
    revision = models.PositiveIntegerField()
    previous_status = models.CharField(max_length=10, choices=TrainingAttendance.Status, blank=True)
    status = models.CharField(max_length=10, choices=TrainingAttendance.Status)
    method = models.CharField(max_length=14, choices=TrainingAttendance.Method)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=400, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["revision"]
        constraints = [
            models.UniqueConstraint(fields=["attendance", "revision"], name="attendance_unique_event_revision"),
            models.CheckConstraint(condition=~Q(method="correction") | ~Q(reason=""), name="attendance_correction_reason"),
            models.CheckConstraint(condition=Q(status__in=["present", "late", "absent", "excused"]),
                                   name="attendance_event_status_valid"),
            models.CheckConstraint(condition=Q(revision=1, previous_status="") | Q(
                revision__gte=2, previous_status__in=["present", "late", "absent", "excused"],
            ), name="attendance_event_prior_state"),
        ]


class AttendanceFinalization(models.Model):
    session = models.OneToOneField(TrainingSession, on_delete=models.PROTECT, related_name="attendance_finalization")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=400, blank=True)
    disposition = models.CharField(max_length=10, blank=True)
    finalized_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(disposition="") | (
                Q(disposition__in=["absent", "excused", "retain"]) & ~Q(reason="")
            ), name="attendance_disposition_reason"),
        ]
