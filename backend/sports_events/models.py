from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Event(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SCHEDULED = "scheduled", "Scheduled"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed"
        ARCHIVED = "archived", "Archived"

    class Category(models.TextChoices):
        TOURNAMENT = "tournament", "Tournament"
        WORKSHOP = "workshop", "Sports workshop"
        CAMP = "camp", "Training camp"
        COMMUNITY = "community", "Community sports event"
        DEMONSTRATION = "demonstration", "Sports demonstration"

    reference = models.UUIDField(default=uuid4, unique=True, editable=False)
    facility = models.ForeignKey("catalogue.Facility", on_delete=models.PROTECT)
    sport = models.ForeignKey("catalogue.Sport", on_delete=models.PROTECT)
    title = models.CharField(max_length=120)
    category = models.CharField(max_length=16, choices=Category)
    description = models.CharField(max_length=1600)
    organizer = models.CharField(max_length=120)
    eligibility = models.CharField(max_length=400, blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    opens_at = models.DateTimeField()
    closes_at = models.DateTimeField()
    time_zone = models.CharField(max_length=64)
    capacity = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=12, choices=Status, default=Status.DRAFT)
    featured = models.BooleanField(default=False)
    is_synthetic = models.BooleanField(default=False, editable=False)
    revision = models.PositiveIntegerField(default=1)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["facility", "status", "starts_at", "ends_at"], name="event_facility_interval"),
                   models.Index(fields=["status", "starts_at"], name="event_public_schedule")]
        constraints = [
            models.CheckConstraint(condition=Q(capacity__gte=1, revision__gte=1), name="event_positive_capacity_revision"),
            models.CheckConstraint(condition=Q(opens_at__lt=F("closes_at"), closes_at__lte=F("starts_at"),
                                                starts_at__lt=F("ends_at")), name="event_valid_windows"),
            models.CheckConstraint(condition=Q(status__in=["draft", "scheduled", "cancelled", "completed", "archived"]),
                                   name="event_valid_status"),
            models.CheckConstraint(condition=Q(category__in=["tournament", "workshop", "camp", "community", "demonstration"]),
                                   name="event_valid_category"),
            models.CheckConstraint(condition=Q(status="draft", published_at__isnull=True)
                                   | (~Q(status="draft") & Q(published_at__isnull=False)), name="event_publication_state"),
        ]


class Registration(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        WAITLISTED = "waitlisted", "Waitlisted"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"
        INELIGIBLE = "ineligible", "Ineligible"

    reference = models.UUIDField(default=uuid4, unique=True, editable=False)
    event = models.ForeignKey(Event, on_delete=models.PROTECT, related_name="registrations")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status)
    queued_at = models.DateTimeField(null=True)
    promoted_at = models.DateTimeField(null=True)
    checked_in_at = models.DateTimeField(null=True)
    checked_in_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["event", "status", "queued_at", "id"], name="event_fifo_queue"),
                   models.Index(fields=["customer", "status", "event"], name="event_customer_state")]
        constraints = [
            models.UniqueConstraint(fields=["event", "customer"], name="event_one_registration_per_customer"),
            models.CheckConstraint(condition=Q(status__in=["confirmed", "waitlisted", "cancelled", "expired", "ineligible"]),
                                   name="event_registration_valid_status"),
            models.CheckConstraint(condition=~Q(status="waitlisted") | Q(queued_at__isnull=False), name="event_queue_has_time"),
            models.CheckConstraint(condition=(Q(checked_in_at__isnull=True, checked_in_by__isnull=True)
                                   | Q(status="confirmed", checked_in_at__isnull=False, checked_in_by__isnull=False)),
                                   name="event_checkin_requires_confirmed"),
        ]


class EventAudit(models.Model):
    event = models.ForeignKey(Event, on_delete=models.PROTECT, related_name="audit")
    registration = models.ForeignKey(Registration, on_delete=models.PROTECT, null=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=24)
    previous = models.CharField(max_length=12, blank=True)
    current = models.CharField(max_length=12, blank=True)
    reason = models.CharField(max_length=400, blank=True)
    revision = models.PositiveIntegerField()
    snapshot = models.JSONField(default=dict)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["event", "-id"], name="event_recent_audit")]


class RegistrationRequest(models.Model):
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    key = models.CharField(max_length=64)
    signature = models.CharField(max_length=64)
    registration = models.ForeignKey(Registration, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["customer", "key"], name="event_registration_request_unique")]
