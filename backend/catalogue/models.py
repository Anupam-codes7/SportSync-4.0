from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from uuid import uuid4


def validate_equipment(items):
    if not isinstance(items, list) or any(not isinstance(item, str) or not item.strip() for item in items):
        raise ValidationError("Enter a list of non-empty equipment names.")


def validate_time_zone(value):
    try:
        ZoneInfo(value)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise ValidationError("Enter a valid IANA time zone.") from error


def validate_amenities(value):
    if not isinstance(value, list) or len(value) > 24 or any(
        not isinstance(item, str) or not item.strip() or len(item) > 80 for item in value
    ):
        raise ValidationError("Enter up to 24 amenity names of 1–80 characters each.")


class Sport(models.Model):
    class Setting(models.TextChoices):
        INDOOR = "Indoor", "Indoor"
        OUTDOOR = "Outdoor", "Outdoor"
        BOTH = "Indoor and outdoor", "Indoor and outdoor"

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=80)
    category = models.CharField(max_length=80, db_index=True)
    setting = models.CharField(max_length=24, choices=Setting.choices)
    format = models.CharField(max_length=60)
    image = models.CharField(max_length=240, validators=[RegexValidator(
        r"\A/media/[a-zA-Z0-9_-]+[.](webp|avif|jpg|jpeg|png)\Z",
        "Use a bundled image path such as /media/athletics.webp.",
    )])
    image_alt = models.CharField(max_length=220)
    line = models.CharField(max_length=100)
    summary = models.CharField(max_length=240)
    description = models.TextField()
    equipment = models.JSONField(default=list, blank=True, validators=[validate_equipment])
    featured_order = models.PositiveSmallIntegerField(default=100)
    is_published = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["featured_order", "name", "slug"]
        indexes = [models.Index(fields=["is_published", "featured_order"], name="sport_public_feature_idx")]

    def __str__(self):
        return self.name


class Venue(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=120)
    time_zone = models.CharField(max_length=64, default="Asia/Kolkata", validators=[validate_time_zone])
    sports = models.ManyToManyField(Sport, related_name="venues", blank=True)
    description = models.TextField(blank=True)
    is_published = models.BooleanField(default=False)
    is_synthetic = models.BooleanField(default=False, editable=False)
    marketplace_owner = models.ForeignKey("accounts.User", on_delete=models.PROTECT, null=True, editable=False)
    city = models.CharField(max_length=90, blank=True, db_index=True)
    locality = models.CharField(max_length=90, blank=True)
    club_details = models.JSONField(default=dict, blank=True, editable=False)

    def __str__(self):
        return self.name


class Facility(models.Model):
    class Type(models.TextChoices):
        PITCH = "pitch", "Pitch"
        COURT = "court", "Court"
        POOL = "pool", "Pool"
        TRACK = "track", "Track"
        OTHER = "other", "Other"

    venue = models.ForeignKey(Venue, on_delete=models.PROTECT, related_name="facilities")
    sports = models.ManyToManyField(Sport, related_name="facilities", blank=True)
    slug = models.SlugField()
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    facility_type = models.CharField(max_length=12, choices=Type)
    playing_environment = models.CharField(max_length=12, blank=True,
                                           choices=[("indoor", "Indoor"), ("outdoor", "Outdoor"), ("mixed", "Mixed")])
    participant_capacity = models.PositiveSmallIntegerField()
    slot_minutes = models.PositiveSmallIntegerField(
        default=60, help_text="5–240 minutes. Each facility is one independently bookable unit."
    )
    amenities = models.JSONField(default=list, blank=True, validators=[validate_amenities])
    image = models.CharField(max_length=240, blank=True, validators=[RegexValidator(
        r"\A(?:/media/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+[.](webp|avif|jpg|jpeg|png)|/api/v1/clubs/media/[0-9a-f-]{36}/)\Z",
        "Use an approved bundled or club image.",
    )])
    image_alt = models.CharField(max_length=220, blank=True)
    is_published = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["venue", "slug"], name="facility_venue_slug_unique"),
            models.CheckConstraint(condition=Q(participant_capacity__gte=1), name="facility_capacity_positive"),
            models.CheckConstraint(condition=Q(slot_minutes__range=(5, 240)), name="facility_slot_minutes_range"),
            models.CheckConstraint(condition=Q(facility_type__in=["pitch", "court", "pool", "track", "other"]),
                                   name="facility_type_valid"),
            models.CheckConstraint(condition=Q(image="", image_alt="") | (~Q(image="") & ~Q(image_alt="")),
                                   name="facility_image_alt_pair"),
        ]
        indexes = [models.Index(fields=["venue", "is_published", "is_active"], name="facility_visibility_idx")]

    def __str__(self):
        return f"{self.venue} · {self.name}"


class OperatingPeriod(models.Model):
    WEEKDAYS = tuple(enumerate(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")))
    facility = models.ForeignKey(Facility, on_delete=models.CASCADE, related_name="operating_periods")
    weekday = models.PositiveSmallIntegerField(choices=WEEKDAYS)
    opens_minute = models.PositiveSmallIntegerField(help_text="Minutes after local midnight.")
    closes_minute = models.PositiveSmallIntegerField(help_text="Minutes after local midnight. Use 1440 for end of day.")

    class Meta:
        ordering = ["weekday", "opens_minute", "closes_minute"]
        constraints = [
            models.UniqueConstraint(fields=["facility", "weekday", "opens_minute", "closes_minute"],
                                    name="operating_period_unique"),
            models.CheckConstraint(condition=Q(weekday__lte=6, opens_minute__lt=F("closes_minute"),
                                               closes_minute__lte=1440), name="operating_period_bounds"),
        ]


class ScheduleException(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.CASCADE, related_name="schedule_exceptions")
    date = models.DateField(help_text="Venue-local calendar date. Replaces the entire weekly schedule for this day.")
    opens_minute = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Minutes after local midnight. Leave both fields empty for a closed day."
    )
    closes_minute = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Minutes after local midnight. Use 1440 for end of day."
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["facility", "date"], name="schedule_exception_date_unique"),
            models.CheckConstraint(
                condition=Q(opens_minute__isnull=True, closes_minute__isnull=True)
                | Q(opens_minute__isnull=False, closes_minute__isnull=False,
                    opens_minute__lt=F("closes_minute"), closes_minute__lte=1440),
                name="schedule_exception_bounds",
            ),
        ]


class FacilityBlock(models.Model):
    class Kind(models.TextChoices):
        MAINTENANCE = "maintenance", "Maintenance"
        CLOSURE = "closure", "Temporary closure"

    facility = models.ForeignKey(Facility, on_delete=models.CASCADE, related_name="blocks")
    kind = models.CharField(max_length=12, choices=Kind)
    starts_at = models.DateTimeField(help_text="Django admin uses the site's displayed time zone.")
    ends_at = models.DateTimeField(help_text="Exclusive end. Django stores timestamps in UTC.")
    internal_note = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(starts_at__lt=F("ends_at")), name="facility_block_bounds"),
            models.CheckConstraint(condition=Q(kind__in=["maintenance", "closure"]), name="facility_block_kind_valid"),
        ]
        indexes = [models.Index(fields=["facility", "starts_at", "ends_at"], name="facility_block_lookup_idx")]


class ClubApplication(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        REVIEW = "review", "Under review"
        CHANGES = "changes", "Changes requested"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"

    reference = models.UUIDField(default=uuid4, unique=True, editable=False)
    applicant = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    venue = models.OneToOneField(Venue, on_delete=models.PROTECT, null=True, related_name="club_application")
    status = models.CharField(max_length=12, choices=Status, default=Status.DRAFT, db_index=True)
    draft = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["applicant", "updated_at"], name="club_app_owner_updated")]
        constraints = [models.CheckConstraint(
            condition=(Q(venue__isnull=False, status__in=["approved", "suspended"])
                       | Q(venue__isnull=True, status__in=["draft", "submitted", "review", "changes", "rejected"])),
            name="club_application_status_venue",
        )]


class ClubAction(models.Model):
    application = models.ForeignKey(ClubApplication, on_delete=models.PROTECT, related_name="actions")
    actor = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    action = models.CharField(max_length=24)
    previous_status = models.CharField(max_length=12)
    resulting_status = models.CharField(max_length=12)
    note = models.CharField(max_length=500, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)


class ClubImage(models.Model):
    reference = models.UUIDField(default=uuid4, unique=True, editable=False)
    application = models.ForeignKey(ClubApplication, on_delete=models.PROTECT, related_name="images")
    slot = models.SlugField(max_length=65)
    uploader = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    alt = models.CharField(max_length=180)
    webp = models.BinaryField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["application", "slot"], name="club_image_slot_unique")]
