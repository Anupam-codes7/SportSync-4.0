from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models, transaction
from django.db.models import Case, F, Q, When
from django.utils import timezone


MAX_PRICE_MINOR = 9_007_199_254_740_991  # Largest exactly representable integer in a JavaScript client.
SLUG_FORMAT = RegexValidator(r"\A[a-z0-9]+(?:-[a-z0-9]+)*\Z", "Enter a lowercase slug separated by hyphens.")
DISCOUNT_TYPES = ("facility_discount", "coaching_discount")


class CatalogueWrites(models.QuerySet):
    # Instance operations validate the terms under the same plan lock as publication.
    def update(self, **kwargs):
        raise ValidationError("Use a validated membership catalogue operation.")

    def bulk_update(self, *args, **kwargs):
        raise ValidationError("Use a validated membership catalogue operation.")

    def bulk_create(self, *args, **kwargs):
        raise ValidationError("Use a validated membership catalogue operation.")

    def delete(self):
        raise ValidationError("Use a validated membership catalogue operation.")


class MembershipPlan(models.Model):
    slug = models.SlugField(max_length=50, unique=True, validators=[SLUG_FORMAT])
    is_synthetic = models.BooleanField(default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    objects = CatalogueWrites.as_manager()

    class Meta:
        ordering = ["slug"]

    def __str__(self):
        return self.slug

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self._state.adding:
            kwargs["force_insert"] = True
        else:
            saved = MembershipPlan.objects.select_for_update().get(pk=self.pk)
            if (self.slug, self.is_synthetic) != (saved.slug, saved.is_synthetic):
                raise ValidationError("Plan identity is immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Membership plans are retained for historical reference.")


class MembershipPlanVersion(models.Model):
    class State(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        RETIRED = "retired", "Retired"

    class Appearance(models.TextChoices):
        TITANIUM = "titanium-silver", "Titanium Silver"
        GOLD = "championship-gold", "Championship Gold"
        VELOCITY = "velocity-blue", "Velocity Blue and Ice Cyan"

    plan = models.ForeignKey(MembershipPlan, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    name = models.CharField(max_length=90)
    tier = models.SlugField(max_length=50, validators=[SLUG_FORMAT])
    summary = models.CharField(max_length=240)
    description = models.TextField(max_length=4000)
    appearance = models.CharField(max_length=24, choices=Appearance, default=Appearance.VELOCITY)
    display_order = models.PositiveSmallIntegerField(default=100)
    venue = models.ForeignKey("catalogue.Venue", on_delete=models.PROTECT, null=True, blank=True,
                              related_name="membership_plan_versions")
    accepts_new_purchases = models.BooleanField(default=True)
    state = models.CharField(max_length=12, choices=State, default=State.DRAFT, editable=False)
    published_at = models.DateTimeField(null=True, editable=False)
    retired_at = models.DateTimeField(null=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    published_plan_key = models.GeneratedField(
        expression=Case(When(state="published", then=F("plan_id")), default=None),
        output_field=models.BigIntegerField(), db_persist=True, null=True,
    )
    objects = CatalogueWrites.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["plan", "number"], name="membership_plan_version_unique"),
            models.UniqueConstraint(fields=["published_plan_key"], name="membership_one_published_version"),
            models.CheckConstraint(condition=Q(number__gte=1), name="membership_version_positive"),
            models.CheckConstraint(condition=Q(appearance__in=["titanium-silver", "championship-gold", "velocity-blue"]),
                                   name="membership_appearance_valid"),
            models.CheckConstraint(
                condition=Q(state="draft", published_at__isnull=True, retired_at__isnull=True)
                | Q(state="published", published_at__isnull=False, retired_at__isnull=True)
                | Q(state="retired", published_at__isnull=False, retired_at__isnull=False, retired_at__gte=F("published_at")),
                name="membership_version_timeline_valid",
            ),
        ]
        indexes = [models.Index(fields=["state", "display_order", "plan"], name="membership_public_list_idx")]

    def __str__(self):
        return f"{self.plan} v{self.number}"

    def clean(self):
        super().clean()
        for field in ("name", "summary", "description"):
            value = getattr(self, field)
            if not value or not value.strip():
                raise ValidationError({field: "Enter text for this field."})

    @transaction.atomic
    def save(self, *args, **kwargs):
        if not self.plan_id:
            raise ValidationError({"plan": "Choose a membership plan."})
        MembershipPlan.objects.select_for_update().get(pk=self.plan_id)
        if self._state.adding:
            kwargs["force_insert"] = True
        else:
            saved = MembershipPlanVersion.objects.get(pk=self.pk)
            if (self.plan_id, self.number) != (saved.plan_id, saved.number):
                raise ValidationError("A version cannot change its plan or number.")
            if saved.state != self.State.DRAFT:
                raise ValidationError("Published and retired versions are immutable.")
        if self.state != self.State.DRAFT or self.published_at or self.retired_at:
            raise ValidationError("Use the membership publication or retirement action.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Membership versions are retained for historical reference.")


class VersionTerm(models.Model):
    objects = CatalogueWrites.as_manager()

    class Meta:
        abstract = True

    def lock_draft(self):
        if not self.version_id:
            raise ValidationError({"version": "Choose a draft version."})
        plan_id = MembershipPlanVersion.objects.values_list("plan_id", flat=True).get(pk=self.version_id)
        MembershipPlan.objects.select_for_update().get(pk=plan_id)
        if self.pk is not None:
            original_id = type(self).objects.filter(pk=self.pk).values_list("version_id", flat=True).first()
            if original_id is not None and self.version_id != original_id:
                raise ValidationError("A term cannot move to a different version.")
        if MembershipPlanVersion.objects.get(pk=self.version_id).state != MembershipPlanVersion.State.DRAFT:
            raise ValidationError("Terms can only be edited on a draft version.")

    @transaction.atomic
    def save(self, *args, **kwargs):
        self.lock_draft()
        self.full_clean()
        if self._state.adding:
            kwargs["force_insert"] = True
        return super().save(*args, **kwargs)

    @transaction.atomic
    def delete(self, *args, **kwargs):
        self.lock_draft()
        return super().delete(*args, **kwargs)


class MembershipPrice(VersionTerm):
    class Interval(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        ANNUAL = "annual", "Annual"

    version = models.ForeignKey(MembershipPlanVersion, on_delete=models.PROTECT, related_name="prices")
    interval = models.CharField(max_length=12, choices=Interval)
    currency = models.CharField(max_length=3, choices=[("INR", "INR")], default="INR")
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(0), MaxValueValidator(MAX_PRICE_MINOR)])

    class Meta:
        ordering = ["interval"]
        constraints = [
            models.UniqueConstraint(fields=["version", "interval"], name="membership_price_interval_unique"),
            models.CheckConstraint(condition=Q(interval__in=["monthly", "annual"], currency="INR",
                                               amount_minor__range=(0, MAX_PRICE_MINOR)),
                                   name="membership_price_valid"),
        ]

    def __str__(self):
        return self.get_interval_display()

    def clean_fields(self, exclude=None):
        if "amount_minor" not in (exclude or ()) and type(self.amount_minor) is not int:
            raise ValidationError({"amount_minor": "Enter an integer amount in paise."})
        super().clean_fields(exclude=exclude)


class MembershipBenefit(VersionTerm):
    class Kind(models.TextChoices):
        MEMBER_ACCESS = "member_access", "Member access"
        ATHLETE_PASS = "athlete_pass", "Digital athlete pass"
        MEMBERSHIP_HISTORY = "membership_history", "Membership history"
        FACILITY_DISCOUNT = "facility_discount", "Facility discount"
        COACHING_DISCOUNT = "coaching_discount", "Coaching discount"
        BOOKING_PRIORITY = "booking_priority", "Booking privilege"
        PROGRAMME_ELIGIBILITY = "programme_eligibility", "Programme eligibility"

    class Status(models.TextChoices):
        DESCRIPTIVE = "descriptive", "Descriptive"
        PLANNED = "planned", "Planned"
        ENFORCEABLE = "enforceable", "Enforceable"

    version = models.ForeignKey(MembershipPlanVersion, on_delete=models.PROTECT, related_name="benefits")
    kind = models.CharField(max_length=25, choices=Kind)
    status = models.CharField(max_length=14, choices=Status, default=Status.PLANNED)
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=320)
    discount_bps = models.PositiveSmallIntegerField(null=True, blank=True)
    display_order = models.PositiveSmallIntegerField(default=100)

    class Meta:
        ordering = ["display_order", "kind"]
        constraints = [
            models.UniqueConstraint(fields=["version", "kind"], name="membership_benefit_type_unique"),
            models.CheckConstraint(
                condition=Q(status__in=["descriptive", "planned"], kind__in=[
                    "member_access", "athlete_pass", "membership_history", "facility_discount",
                    "coaching_discount", "booking_priority", "programme_eligibility",
                ]),
                name="membership_benefit_type_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(kind__in=DISCOUNT_TYPES, status="planned", discount_bps__isnull=False,
                            discount_bps__range=(1, 10000))
                | (~Q(kind__in=DISCOUNT_TYPES) & Q(discount_bps__isnull=True)),
                name="membership_benefit_discount_valid",
            ),
        ]

    def clean_fields(self, exclude=None):
        if ("discount_bps" not in (exclude or ()) and self.discount_bps is not None
                and type(self.discount_bps) is not int):
            raise ValidationError({"discount_bps": "Enter a whole number of basis points."})
        super().clean_fields(exclude=exclude)

    def clean(self):
        super().clean()
        if self.status == self.Status.ENFORCEABLE:
            raise ValidationError({"status": "Enforcement requires an approved benefit implementation."})
        if not self.name or not self.name.strip() or not self.description or not self.description.strip():
            raise ValidationError("Enter a name and description for this benefit.")
        if self.kind in DISCOUNT_TYPES:
            if self.status != self.Status.PLANNED:
                raise ValidationError({"status": "Discounts are planned until enforcement is available."})
            if self.discount_bps is None or not 1 <= self.discount_bps <= 10000:
                raise ValidationError({"discount_bps": "Enter 1 to 10,000 basis points for a discount."})
        elif self.discount_bps is not None:
            raise ValidationError({"discount_bps": "Only a discount benefit accepts basis points."})

    def __str__(self):
        return self.name
class Subscription(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        ACTIVE = "active", "Active"
        EXPIRED = "expired", "Expired"
        SUSPENDED = "suspended", "Suspended"
        CANCELLED = "cancelled", "Cancelled"

    class Provenance(models.TextChoices):
        VERIFIED_ORDER = "verified_order", "Verified order"
        COMPLIMENTARY_GRANT = "complimentary_grant", "Complimentary grant"
        FIXTURE_SEED = "fixture_seed", "Local fixture seed"

    reference = models.CharField(max_length=35, unique=True, editable=False)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="subscriptions"
    )
    plan = models.ForeignKey(
        MembershipPlan, on_delete=models.PROTECT, related_name="subscriptions"
    )
    plan_version = models.ForeignKey(
        MembershipPlanVersion, on_delete=models.PROTECT, related_name="subscriptions"
    )
    venue = models.ForeignKey(
        "catalogue.Venue",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="subscriptions",
    )
    interval = models.CharField(max_length=12, choices=MembershipPrice.Interval)
    currency = models.CharField(max_length=3, choices=[("INR", "INR")], default="INR")
    agreed_amount_minor = models.BigIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(MAX_PRICE_MINOR)]
    )
    terms_snapshot = models.JSONField(editable=False)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    status = models.CharField(
        max_length=12, choices=Status, default=Status.ACTIVE
    )
    provenance = models.CharField(max_length=24, choices=Provenance)
    order_reference = models.CharField(max_length=40, blank=True, default="", db_index=True)
    verified_order_key = models.GeneratedField(
        expression=Case(When(provenance="verified_order", then=F("order_reference"))),
        output_field=models.CharField(max_length=40), db_persist=True, null=True,
    )
    renewed_from = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="renewed_to",
    )
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspension_reason = models.CharField(max_length=200, blank=True, default="")
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-starts_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["verified_order_key"], name="subscription_verified_order_unique"),
            models.CheckConstraint(condition=~Q(provenance="verified_order") | ~Q(order_reference=""),
                                   name="subscription_verified_order_reference"),
            models.CheckConstraint(
                condition=Q(starts_at__lt=F("ends_at")),
                name="subscription_validity_bounds",
            ),
            models.CheckConstraint(
                condition=Q(
                    interval__in=["monthly", "annual"],
                    currency="INR",
                    agreed_amount_minor__range=(0, MAX_PRICE_MINOR),
                ),
                name="subscription_commercial_terms_valid",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=["scheduled", "active", "expired", "suspended", "cancelled"],
                    provenance__in=["verified_order", "complimentary_grant", "fixture_seed"],
                ),
                name="subscription_status_provenance_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="suspended", suspended_at__isnull=False)
                    | (~Q(status="suspended") & Q(suspended_at__isnull=True, suspension_reason=""))
                ),
                name="subscription_suspension_state_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="cancelled", cancelled_at__isnull=False)
                    | (~Q(status="cancelled") & Q(cancelled_at__isnull=True, cancellation_reason=""))
                ),
                name="subscription_cancellation_state_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["customer", "status", "ends_at"], name="sub_customer_active_idx"),
            models.Index(fields=["customer", "-starts_at", "-id"], name="sub_customer_history_idx"),
            models.Index(fields=["venue", "status", "ends_at"], name="sub_venue_active_idx"),
        ]

    def __str__(self):
        return f"{self.reference} ({self.plan.slug} · {self.status})"

    def effective_status(self, at=None):
        moment = at or timezone.now()
        if self.status in (self.Status.SCHEDULED, self.Status.ACTIVE) and moment >= self.ends_at:
            return self.Status.EXPIRED
        if self.status == self.Status.SCHEDULED and moment >= self.starts_at:
            return self.Status.ACTIVE
        return self.status

    def clean(self):
        super().clean()
        if self.plan_version_id and self.plan_id and self.plan_version.plan_id != self.plan_id:
            raise ValidationError({"plan_version": "Selected version does not belong to the chosen plan."})
        if self.plan_version_id and self.venue_id != self.plan_version.venue_id:
            raise ValidationError({"venue": "Subscription venue scope must match the purchased plan version."})
        if self.starts_at and self.ends_at and self.starts_at >= self.ends_at:
            raise ValidationError({"ends_at": "Subscription end must be strictly after start."})
        if self.renewed_from_id:
            if self.pk and self.renewed_from_id == self.pk:
                raise ValidationError({"renewed_from": "A subscription cannot renew itself."})
            if self.customer_id and self.renewed_from.customer_id != self.customer_id:
                raise ValidationError({"renewed_from": "Renewal must belong to the same customer."})
            if self.venue_id != self.renewed_from.venue_id:
                raise ValidationError({"renewed_from": "Renewal scope must match the prior subscription."})


class SubscriptionRequest(models.Model):
    class Operation(models.TextChoices):
        ACTIVATE = "activate", "Activate"
        RENEW = "renew", "Renew"

    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    subscription = models.ForeignKey(Subscription, on_delete=models.PROTECT)
    operation = models.CharField(max_length=10, choices=Operation)
    key_digest = models.CharField(max_length=64)
    payload_digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "operation", "key_digest"],
                name="subscription_request_unique",
            ),
        ]

class AthletePass(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        REVOKED = "revoked", "Revoked"

    reference = models.CharField(max_length=35, unique=True)
    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.PROTECT,
        related_name="passes",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="athlete_passes",
    )
    venue = models.ForeignKey(
        "catalogue.Venue",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="athlete_passes",
    )
    token_digest = models.CharField(max_length=64, unique=True)
    token_preview = models.CharField(max_length=12)
    status = models.CharField(
        max_length=12,
        choices=Status,
        default=Status.ACTIVE,
    )
    issued_at = models.DateTimeField(default=timezone.now)
    rotated_from = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="rotated_to",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    revocation_reason = models.CharField(max_length=200, blank=True, default="")
    last_verified_at = models.DateTimeField(null=True, blank=True)
    last_verified_venue = models.ForeignKey(
        "catalogue.Venue",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    verification_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-issued_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["active", "revoked"]),
                name="athlete_pass_status_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="revoked", revoked_at__isnull=False)
                    | (Q(status="active") & Q(revoked_at__isnull=True, revocation_reason=""))
                ),
                name="athlete_pass_revocation_state_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["customer", "status", "-issued_at"], name="pass_customer_status_idx"),
            models.Index(fields=["subscription", "status"], name="pass_subscription_status_idx"),
        ]

    def __str__(self):
        return f"{self.reference} ({self.subscription.reference} · {self.status})"

    def effective_status(self, at=None):
        if self.status == self.Status.REVOKED:
            return self.Status.REVOKED
        return self.subscription.effective_status(at=at)

    def is_valid_now(self, at=None):
        moment = at or timezone.now()
        return (
            self.status == self.Status.ACTIVE
            and self.subscription.effective_status(at=moment) == Subscription.Status.ACTIVE
            and self.subscription.starts_at <= moment < self.subscription.ends_at
        )

    def clean(self):
        super().clean()
        if self.subscription_id:
            if self.customer_id and self.subscription.customer_id != self.customer_id:
                raise ValidationError({"customer": "Athlete pass customer must match subscription customer."})
            if self.venue_id != self.subscription.venue_id:
                raise ValidationError({"venue": "Athlete pass venue scope must match subscription venue scope."})
        if self.rotated_from_id:
            if self.pk and self.rotated_from_id == self.pk:
                raise ValidationError({"rotated_from": "An athlete pass cannot rotate from itself."})
            if self.subscription_id and self.rotated_from.subscription_id != self.subscription_id:
                raise ValidationError({"rotated_from": "Rotated pass must belong to the same subscription."})
