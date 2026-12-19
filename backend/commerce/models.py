from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Case, F, Q, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from memberships.models import MAX_PRICE_MINOR, MembershipPlan, MembershipPlanVersion, MembershipPrice

LEAD_STAFF_ROLES = (
    VenueRoleAssignment.Role.SALES,
    VenueRoleAssignment.Role.RECEPTION,
    VenueRoleAssignment.Role.ADMIN,
)

ORDER_IMMUTABLE_FIELDS = (
    "reference",
    "customer_id",
    "plan_venue_id",
    "originating_venue_id",
    "plan_id",
    "plan_version_id",
    "price_id",
    "tax_profile_id",
    "lead_id",
    "created_by_id",
    "provenance",
    "interval",
    "currency",
    "gross_amount_minor",
    "base_amount_minor",
    "tax_amount_minor",
    "total_amount_minor",
    "terms_snapshot",
    "tax_snapshot",
    "expires_at",
    "created_at",
)


class CommerceWriteGuardQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Use a validated commerce service operation.")

    def bulk_update(self, *args, **kwargs):
        raise ValidationError("Use a validated commerce service operation.")

    def bulk_create(self, *args, **kwargs):
        raise ValidationError("Use a validated commerce service operation.")

    def delete(self):
        raise ValidationError("Use a validated commerce service operation.")


class TaxProfile(models.Model):
    class State(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        RETIRED = "retired", "Retired"

    class Treatment(models.TextChoices):
        TAXABLE = "taxable", "Taxable (inclusive)"
        EXEMPT = "exempt", "Exempt"
        ZERO_RATED = "zero_rated", "Zero-rated"
        UNREGISTERED = "unregistered", "Unregistered supplier"
        UNKNOWN = "unknown", "Unknown / unverified"

    reference = models.CharField(max_length=35, unique=True)
    name = models.CharField(max_length=120)
    state = models.CharField(max_length=12, choices=State, default=State.DRAFT, editable=False)
    tax_treatment = models.CharField(max_length=16, choices=Treatment, default=Treatment.UNKNOWN)
    venue = models.ForeignKey(
        "catalogue.Venue",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="tax_profiles",
    )
    currency = models.CharField(max_length=3, choices=[("INR", "INR")], default="INR")
    tax_label = models.CharField(
        max_length=140,
        default="Inclusive of all applicable taxes (including GST)",
    )
    total_tax_bps = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(10000)])
    components_spec = models.JSONField(default=list, blank=True)
    tax_code = models.CharField(max_length=32, blank=True, default="")
    issuer_registration = models.CharField(max_length=40, blank=True, default="")
    is_synthetic = models.BooleanField(default=False)
    is_verified_for_production = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True, editable=False)
    retired_at = models.DateTimeField(null=True, blank=True, editable=False)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        editable=False,
    )
    published_scope_key = models.GeneratedField(
        expression=Case(When(state="published", then=Coalesce(F("venue_id"), Value(0), output_field=models.BigIntegerField())), default=None),
        output_field=models.BigIntegerField(),
        db_persist=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CommerceWriteGuardQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["published_scope_key"], name="commerce_one_published_tax_profile"),
            models.CheckConstraint(
                condition=Q(state__in=["draft", "published", "retired"]),
                name="commerce_tax_profile_state_valid",
            ),
            models.CheckConstraint(
                condition=Q(tax_treatment__in=["taxable", "exempt", "zero_rated", "unregistered", "unknown"]),
                name="commerce_tax_profile_treatment_valid",
            ),
            models.CheckConstraint(
                condition=Q(currency="INR", total_tax_bps__range=(0, 10000)),
                name="commerce_tax_profile_bps_currency_valid",
            ),
            models.CheckConstraint(
                condition=Q(tax_treatment="taxable") | Q(total_tax_bps=0),
                name="commerce_tax_profile_zero_bps_when_non_taxable",
            ),
            models.CheckConstraint(
                condition=(
                    Q(state="draft", published_at__isnull=True, retired_at__isnull=True)
                    | Q(state="published", published_at__isnull=False, retired_at__isnull=True)
                    | Q(
                        state="retired",
                        published_at__isnull=False,
                        retired_at__isnull=False,
                        retired_at__gte=F("published_at"),
                    )
                ),
                name="commerce_tax_profile_timeline_valid",
            ),
        ]

    def __str__(self):
        scope = self.venue.slug if self.venue_id else "global"
        return f"{self.reference} ({scope} · {self.state})"

    def clean(self):
        super().clean()
        if not self.name or not self.name.strip():
            raise ValidationError({"name": "Enter a name for this tax profile."})
        if not self.tax_label or not self.tax_label.strip():
            raise ValidationError({"tax_label": "Enter a customer-facing tax disclosure label."})
        if self.tax_treatment != self.Treatment.TAXABLE and self.total_tax_bps != 0:
            raise ValidationError({"total_tax_bps": "Non-taxable or unverified treatments require 0 total tax bps."})
        if self.tax_treatment == self.Treatment.TAXABLE and self.total_tax_bps <= 0:
            raise ValidationError({"total_tax_bps": "Taxable treatment requires positive tax basis points."})
        if self.is_verified_for_production and (self.is_synthetic or self.tax_treatment == self.Treatment.UNKNOWN):
            raise ValidationError(
                {"is_verified_for_production": "Synthetic or unverified tax profiles cannot be marked production-verified."}
            )
        if not isinstance(self.components_spec, list):
            raise ValidationError({"components_spec": "Tax components must be a list."})
        component_sum = 0
        for row in self.components_spec:
            if not isinstance(row, dict):
                raise ValidationError({"components_spec": "Each tax component must be an object."})
            code = row.get("code")
            label = row.get("label")
            bps = row.get("bps")
            if not isinstance(code, str) or not code.strip() or not isinstance(label, str) or not label.strip():
                raise ValidationError({"components_spec": "Each tax component requires a non-empty code and label."})
            if type(bps) is not int or not 0 <= bps <= 10000:
                raise ValidationError({"components_spec": "Each tax component requires integer basis points (0..10000)."})
            component_sum += bps
        if component_sum != self.total_tax_bps:
            raise ValidationError({"components_spec": "Sum of tax component basis points must equal total_tax_bps."})

    @transaction.atomic
    def save(self, *args, **kwargs):
        allow_lifecycle = kwargs.pop("_allow_lifecycle_transition", False)
        if self._state.adding:
            if not allow_lifecycle and (self.state != self.State.DRAFT or self.published_at or self.retired_at):
                raise ValidationError("New tax profiles must start as drafts.")
            kwargs["force_insert"] = True
        else:
            saved = TaxProfile.objects.select_for_update().get(pk=self.pk)
            if not allow_lifecycle and saved.state != self.State.DRAFT:
                raise ValidationError("Published and retired tax profiles are immutable.")
            if not allow_lifecycle and (self.state != self.State.DRAFT or self.published_at or self.retired_at):
                raise ValidationError("Use the tax profile publication or retirement service.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Tax profiles are retained for financial audit history.")


class MembershipLead(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        QUALIFIED = "qualified", "Qualified"
        ORDER_INITIATED = "order_initiated", "Order initiated"
        CONVERTED = "converted", "Converted"
        CLOSED_LOST = "closed_lost", "Closed lost"

    reference = models.CharField(max_length=35, unique=True)
    venue = models.ForeignKey(
        "catalogue.Venue",
        on_delete=models.PROTECT,
        related_name="membership_leads",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="membership_leads",
    )
    prospect_name = models.CharField(max_length=160, blank=True, default="")
    prospect_email = models.EmailField(max_length=254, blank=True, default="")
    prospect_phone = models.CharField(max_length=32, blank=True, default="")
    interested_plan = models.ForeignKey(
        MembershipPlan,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="leads",
    )
    preferred_interval = models.CharField(
        max_length=12,
        choices=[("", "Unspecified"), ("monthly", "Monthly"), ("annual", "Annual")],
        blank=True,
        default="",
    )
    status = models.CharField(max_length=20, choices=Status, default=Status.NEW)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assigned_membership_leads",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_membership_leads",
    )
    follow_up_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(max_length=2000, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["new", "contacted", "qualified", "order_initiated", "converted", "closed_lost"]),
                name="commerce_lead_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(preferred_interval__in=["", "monthly", "annual"]),
                name="commerce_lead_interval_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(customer__isnull=False)
                    | (~Q(prospect_name="") & (~Q(prospect_email="") | ~Q(prospect_phone="")))
                ),
                name="commerce_lead_contact_present",
            ),
        ]
        indexes = [
            models.Index(fields=["venue", "status", "-updated_at"], name="lead_venue_status_idx"),
            models.Index(fields=["assigned_to", "status"], name="lead_assignee_status_idx"),
        ]

    def __str__(self):
        return f"{self.reference} ({self.venue.slug} · {self.status})"

    def clean(self):
        super().clean()
        self.prospect_name = (self.prospect_name or "").strip()
        self.prospect_email = (self.prospect_email or "").strip().lower()
        self.prospect_phone = (self.prospect_phone or "").strip()
        if not self.customer_id and (not self.prospect_name or (not self.prospect_email and not self.prospect_phone)):
            raise ValidationError("Provide either a registered customer or a prospect name with email or phone.")
        if self.assigned_to_id and self.venue_id:
            assignee = self.assigned_to
            has_role = VenueRoleAssignment.objects.filter(
                user=assignee,
                venue_id=self.venue_id,
                role__in=LEAD_STAFF_ROLES,
            ).exists()
            if not assignee.is_active or assignee.email_verified_at is None or not has_role:
                raise ValidationError(
                    {"assigned_to": "Assigned staff member must hold an active sales, reception, or admin role at this venue."}
                )

    def delete(self, *args, **kwargs):
        raise ValidationError("Membership leads are retained for sales audit history.")


class MembershipOrder(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "pending_payment", "Pending payment"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"
        PAID = "paid", "Paid"

    class Provenance(models.TextChoices):
        CUSTOMER_CHECKOUT = "customer_checkout", "Customer checkout"
        STAFF_ASSISTED = "staff_assisted", "Staff assisted"

    reference = models.CharField(max_length=35, unique=True)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="membership_orders",
    )
    plan_venue = models.ForeignKey(
        "catalogue.Venue",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="plan_scoped_orders",
    )
    originating_venue = models.ForeignKey(
        "catalogue.Venue",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="originated_orders",
    )
    plan = models.ForeignKey(
        MembershipPlan,
        on_delete=models.PROTECT,
        related_name="orders",
    )
    plan_version = models.ForeignKey(
        MembershipPlanVersion,
        on_delete=models.PROTECT,
        related_name="orders",
    )
    price = models.ForeignKey(
        MembershipPrice,
        on_delete=models.PROTECT,
        related_name="orders",
    )
    tax_profile = models.ForeignKey(
        TaxProfile,
        on_delete=models.PROTECT,
        related_name="orders",
    )
    lead = models.ForeignKey(
        MembershipLead,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="orders",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="initiated_orders",
    )
    provenance = models.CharField(max_length=24, choices=Provenance)
    status = models.CharField(max_length=20, choices=Status, default=Status.PENDING_PAYMENT)
    interval = models.CharField(max_length=12, choices=MembershipPrice.Interval)
    currency = models.CharField(max_length=3, choices=[("INR", "INR")], default="INR")
    gross_amount_minor = models.BigIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(MAX_PRICE_MINOR)]
    )
    base_amount_minor = models.BigIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(MAX_PRICE_MINOR)]
    )
    tax_amount_minor = models.BigIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(MAX_PRICE_MINOR)]
    )
    total_amount_minor = models.BigIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(MAX_PRICE_MINOR)]
    )
    terms_snapshot = models.JSONField(editable=False)
    tax_snapshot = models.JSONField(editable=False)
    expires_at = models.DateTimeField()
    paid_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    cancellation_reason = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CommerceWriteGuardQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["pending_payment", "cancelled", "expired", "paid"]),
                name="commerce_order_lifecycle_status",
            ),
            models.CheckConstraint(
                condition=Q(status="paid", paid_at__gte=F("created_at"), paid_at__lt=F("expires_at"),
                            paid_at__isnull=False) | (~Q(status="paid") & Q(paid_at__isnull=True)),
                name="commerce_order_paid_state_valid",
            ),
            models.CheckConstraint(
                condition=Q(provenance__in=["customer_checkout", "staff_assisted"]),
                name="commerce_order_provenance_valid",
            ),
            models.CheckConstraint(
                condition=Q(interval__in=["monthly", "annual"]),
                name="commerce_order_interval_valid",
            ),
            models.CheckConstraint(
                condition=Q(currency="INR"),
                name="commerce_order_currency_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(gross_amount_minor__range=(0, MAX_PRICE_MINOR))
                    & Q(base_amount_minor__range=(0, MAX_PRICE_MINOR))
                    & Q(tax_amount_minor__range=(0, MAX_PRICE_MINOR))
                    & Q(total_amount_minor=F("gross_amount_minor"))
                    & Q(total_amount_minor=F("base_amount_minor") + F("tax_amount_minor"))
                ),
                name="commerce_order_amounts_valid",
            ),
            models.CheckConstraint(
                condition=Q(provenance="customer_checkout") | Q(originating_venue__isnull=False),
                name="commerce_order_staff_venue_required",
            ),
            models.CheckConstraint(
                condition=Q(expires_at__gt=F("created_at")),
                name="commerce_order_expiry_after_creation",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="cancelled", cancelled_at__isnull=False)
                    | (
                        ~Q(status="cancelled")
                        & Q(cancelled_at__isnull=True, cancelled_by__isnull=True, cancellation_reason="")
                    )
                ),
                name="commerce_order_cancellation_state_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["customer", "status", "-created_at"], name="order_customer_status_idx"),
            models.Index(fields=["originating_venue", "status", "-created_at"], name="order_venue_status_idx"),
            models.Index(fields=["status", "expires_at"], name="order_status_expiry_idx"),
        ]

    def __str__(self):
        return f"{self.reference} ({self.plan.slug} · {self.effective_status()})"

    def effective_status(self, at=None):
        moment = at or timezone.now()
        if self.status == self.Status.PENDING_PAYMENT and moment >= self.expires_at:
            return self.Status.EXPIRED
        return self.status

    def clean(self):
        super().clean()
        if self.plan_version_id and self.plan_id and self.plan_version.plan_id != self.plan_id:
            raise ValidationError({"plan_version": "Selected plan version does not belong to the chosen plan."})
        if self.plan_version_id and self.plan_venue_id != self.plan_version.venue_id:
            raise ValidationError({"plan_venue": "Order plan_venue must match the purchased plan version venue scope."})
        if self.price_id:
            if self.plan_version_id and self.price.version_id != self.plan_version_id:
                raise ValidationError({"price": "Selected price does not belong to the purchased plan version."})
            if self.price.interval != self.interval:
                raise ValidationError({"interval": "Order billing interval must match the selected price interval."})
            if self.price.currency != self.currency:
                raise ValidationError({"currency": "Order currency must match the selected price currency."})
            if self.gross_amount_minor != self.price.amount_minor:
                raise ValidationError({"gross_amount_minor": "Gross amount must equal the published price amount."})
        if self.provenance == self.Provenance.STAFF_ASSISTED and not self.originating_venue_id:
            raise ValidationError({"originating_venue": "Staff-assisted orders must record an originating venue."})
        if self.provenance == self.Provenance.CUSTOMER_CHECKOUT and self.customer_id and self.created_by_id != self.customer_id:
            raise ValidationError({"created_by": "Customer checkout orders must be initiated by the customer."})
        if self.lead_id:
            if self.originating_venue_id and self.lead.venue_id != self.originating_venue_id:
                raise ValidationError({"lead": "Linked lead venue must match the order originating venue."})
            if self.lead.customer_id and self.customer_id and self.lead.customer_id != self.customer_id:
                raise ValidationError({"lead": "Linked lead customer does not match the order customer."})
        if self.total_amount_minor != self.gross_amount_minor:
            raise ValidationError({"total_amount_minor": "Total payable amount must preserve the published gross price."})
        if self.base_amount_minor + self.tax_amount_minor != self.total_amount_minor:
            raise ValidationError("Base amount and tax amount must sum exactly to total_amount_minor.")
        if self.expires_at and self.created_at and self.expires_at <= self.created_at:
            raise ValidationError({"expires_at": "Order expiry must be strictly after creation."})

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self._state.adding:
            if self.status != self.Status.PENDING_PAYMENT:
                raise ValidationError("New orders must start in pending_payment status.")
            kwargs["force_insert"] = True
        else:
            saved = MembershipOrder.objects.select_for_update().get(pk=self.pk)
            for field in ORDER_IMMUTABLE_FIELDS:
                if getattr(self, field) != getattr(saved, field):
                    raise ValidationError(f"Commercial order snapshot field '{field}' is immutable.")
            if (
                self.status != saved.status
                or self.paid_at != saved.paid_at
                or self.cancelled_at != saved.cancelled_at
                or self.cancelled_by_id != saved.cancelled_by_id
                or self.cancellation_reason != saved.cancellation_reason
            ):
                raise ValidationError("Use a validated commerce lifecycle service to transition orders.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Membership orders are retained for financial audit history.")


class OrderRequest(models.Model):
    class Operation(models.TextChoices):
        CREATE = "create", "Create"
        CANCEL = "cancel", "Cancel"

    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    order = models.ForeignKey(MembershipOrder, on_delete=models.PROTECT)
    operation = models.CharField(max_length=16, choices=Operation)
    key_digest = models.CharField(max_length=64)
    payload_digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = CommerceWriteGuardQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "actor", "operation", "key_digest"],
                name="commerce_order_request_unique",
            ),
        ]

    def delete(self, *args, **kwargs):
        raise ValidationError("Order idempotency records are retained for audit history.")


class FinancialRecord(models.Model):
    objects = CommerceWriteGuardQuerySet.as_manager()

    class Meta:
        abstract = True
        base_manager_name = "objects"

    def save(self, *args, **kwargs):
        raise ValidationError("Use a validated financial service operation.")

    def save_base(self, *args, **kwargs):
        raise ValidationError("Financial records cannot be imported or written directly.")

    def delete(self, *args, **kwargs):
        raise ValidationError("Financial history is retained.")


class MembershipPayment(FinancialRecord):
    class Method(models.TextChoices):
        CASH = "cash", "Cash"
        UPI = "offline_upi", "Offline UPI"
        BANK = "bank_transfer", "Bank transfer"
        CARD = "external_card_terminal", "External card terminal"

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted claim"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Invalid claim"
        UNRECONCILED = "unreconciled", "Received funds requiring reconciliation"

    reference = models.CharField(max_length=35, unique=True)
    order = models.ForeignKey(MembershipOrder, on_delete=models.PROTECT, related_name="payments")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    method = models.CharField(max_length=24, choices=Method)
    currency = models.CharField(max_length=3, default="INR")
    amount_minor = models.PositiveBigIntegerField()
    claimed_paid_at = models.DateTimeField(null=True)
    external_digest = models.CharField(max_length=64, blank=True)
    external_mask = models.CharField(max_length=12, blank=True)
    reserved_reference = models.GeneratedField(
        expression=Case(When(~Q(status="rejected") & ~Q(external_digest=""), then=F("external_digest"))),
        output_field=models.CharField(max_length=64), db_persist=True, null=True,
    )
    verified_order_key = models.GeneratedField(
        expression=Case(When(status="verified", then=F("order_id"))),
        output_field=models.BigIntegerField(), db_persist=True, unique=True, null=True,
    )
    status = models.CharField(max_length=16, choices=Status, default=Status.SUBMITTED)
    created_at = models.DateTimeField(default=timezone.now)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    reviewed_at = models.DateTimeField(null=True)
    received_at = models.DateTimeField(null=True)
    received_amount_minor = models.PositiveBigIntegerField(null=True)
    evidence_digest = models.CharField(max_length=64, unique=True, null=True)
    evidence_mask = models.CharField(max_length=12, blank=True)
    outcome_reason = models.CharField(max_length=40, blank=True)

    class Meta(FinancialRecord.Meta):
        indexes = [models.Index(fields=["order", "-created_at"], name="payment_order_history_idx"),
                   models.Index(fields=["status", "-created_at"], name="payment_status_history_idx")]
        constraints = [
            models.UniqueConstraint(fields=["reserved_reference"], name="financial_reserved_reference_unique"),
            models.CheckConstraint(condition=Q(method__in=["cash", "offline_upi", "bank_transfer", "external_card_terminal"],
                                               currency="INR", amount_minor__range=(1, MAX_PRICE_MINOR)),
                                   name="financial_payment_terms_valid"),
            models.CheckConstraint(condition=Q(method="cash", external_digest="", external_mask="")
                                   | (~Q(method="cash") & ~Q(external_digest="") & ~Q(external_mask="")),
                                   name="financial_payment_reference_valid"),
            models.CheckConstraint(condition=(
                Q(status="submitted", reviewed_by__isnull=True, reviewed_at__isnull=True, outcome_reason="")
                | (Q(status__in=["verified", "rejected", "unreconciled"], reviewed_by__isnull=False,
                     reviewed_at__isnull=False, reviewed_at__gte=F("created_at"))
                   & ~Q(reviewed_by=F("recorded_by")) & ~Q(outcome_reason=""))),
                name="financial_payment_review_valid"),
            models.CheckConstraint(condition=(
                (Q(status__in=["verified", "unreconciled"], received_at__isnull=False,
                   received_at__lte=F("reviewed_at"), received_amount_minor__isnull=False,
                   received_amount_minor__range=(1, MAX_PRICE_MINOR), evidence_digest__isnull=False)
                 & ~Q(evidence_mask=""))
                | Q(status__in=["submitted", "rejected"], received_at__isnull=True,
                    received_amount_minor__isnull=True, evidence_digest__isnull=True, evidence_mask="")),
                name="financial_payment_evidence_valid"),
        ]


class PaymentRequest(FinancialRecord):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    payment = models.ForeignKey(MembershipPayment, on_delete=models.PROTECT)
    operation = models.CharField(max_length=8)
    key_digest = models.CharField(max_length=64)
    payload_digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(FinancialRecord.Meta):
        constraints = [models.UniqueConstraint(fields=["actor", "operation", "key_digest"],
                                               name="financial_request_unique"),
                       models.CheckConstraint(condition=Q(operation__in=["record", "verify", "reject"]),
                                              name="financial_request_operation")]


class MembershipInvoice(FinancialRecord):
    reference = models.CharField(max_length=35, unique=True)
    order = models.OneToOneField(MembershipOrder, on_delete=models.PROTECT, related_name="invoice")
    payment = models.OneToOneField(MembershipPayment, on_delete=models.PROTECT, related_name="invoice")
    subscription = models.OneToOneField("memberships.Subscription", on_delete=models.PROTECT)
    issued_at = models.DateTimeField()
    snapshot = models.JSONField(editable=False)


class PaymentReceipt(FinancialRecord):
    reference = models.CharField(max_length=35, unique=True)
    invoice = models.OneToOneField(MembershipInvoice, on_delete=models.PROTECT, related_name="receipt")
    issued_at = models.DateTimeField()


class FinancialAuditEvent(FinancialRecord):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    payment = models.ForeignKey(MembershipPayment, on_delete=models.PROTECT, related_name="audit_events")
    timestamp = models.DateTimeField(default=timezone.now)
    action = models.CharField(max_length=24)
    previous_state = models.CharField(max_length=16, blank=True)
    resulting_state = models.CharField(max_length=16)
    reason = models.CharField(max_length=40)

    class Meta(FinancialRecord.Meta):
        constraints = [models.UniqueConstraint(fields=["payment", "action"], name="financial_audit_step_unique"),
                       models.CheckConstraint(condition=(
                           Q(action="payment_recorded", previous_state="", resulting_state="submitted")
                           | Q(action="payment_verified", previous_state="submitted", resulting_state="verified")
                           | Q(action="payment_rejected", previous_state="submitted", resulting_state="rejected")
                           | Q(action="funds_unreconciled", previous_state="submitted", resulting_state="unreconciled")),
                           name="financial_audit_transition_valid")]


class RefundCase(FinancialRecord):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    class Reason(models.TextChoices):
        PURCHASE = "purchase_error", "Purchase error"
        DUPLICATE = "duplicate_payment", "Duplicate payment"
        SERVICE = "service_not_provided", "Service not provided"
        ACTIVATION = "activation_failure", "Activation failure"
        OVER = "overpayment", "Overpayment"
        UNDER = "underpayment", "Underpayment"
        LATE = "late_payment", "Late payment"
        TERMINAL = "terminal_order_payment", "Terminal order payment"

    reference = models.CharField(max_length=35, unique=True)
    payment = models.ForeignKey(MembershipPayment, on_delete=models.PROTECT, related_name="refunds")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=24, choices=Reason)
    support_digest = models.CharField(max_length=64)
    support_mask = models.CharField(max_length=12)
    requested_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=10, choices=Status, default=Status.REQUESTED)
    approved_amount_minor = models.PositiveBigIntegerField(default=0)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    decided_at = models.DateTimeField(null=True)
    finalized_at = models.DateTimeField(null=True)
    active_source = models.GeneratedField(
        expression=Case(When(status__in=["requested", "approved"], finalized_at__isnull=True, then=F("payment_id"))),
        output_field=models.BigIntegerField(), db_persist=True, null=True,
    )

    class Meta(FinancialRecord.Meta):
        constraints = [
            models.UniqueConstraint(fields=["active_source"], name="refund_one_open_case_per_payment"),
            models.CheckConstraint(condition=Q(reason__in=["purchase_error", "duplicate_payment", "service_not_provided",
                                                           "activation_failure", "overpayment", "underpayment", "late_payment",
                                                           "terminal_order_payment"], approved_amount_minor__lte=MAX_PRICE_MINOR),
                                   name="refund_reason_amount_check"),
            models.CheckConstraint(condition=(
                (Q(status="requested", decided_by__isnull=True, decided_at__isnull=True, approved_amount_minor=0)
                 | Q(status="withdrawn", finalized_at__isnull=True)
                 | (Q(status="approved", approved_amount_minor__gt=0, decided_by__isnull=False, decided_at__isnull=False)
                    & ~Q(decided_by=F("requested_by")))
                 | (Q(status="rejected", approved_amount_minor=0, decided_by__isnull=False, decided_at__isnull=False)
                    & ~Q(decided_by=F("requested_by")))) & (Q(finalized_at__isnull=True) | Q(status="approved"))),
                name="refund_decision_check"),
        ]
        indexes = [models.Index(fields=["status", "requested_at"], name="refund_queue_status_idx")]


class RefundEvidence(FinancialRecord):
    class Status(models.TextChoices):
        RECORDED = "recorded", "Recorded"
        VERIFIED = "verified", "Independently verified"
        INVALID = "invalid", "Invalid"
        DISPUTED = "disputed", "Disputed"

    reference = models.CharField(max_length=35, unique=True)
    refund = models.ForeignKey(RefundCase, on_delete=models.PROTECT, related_name="evidence")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(default=timezone.now)
    method = models.CharField(max_length=24, choices=MembershipPayment.Method)
    amount_minor = models.PositiveBigIntegerField()
    returned_at = models.DateTimeField()
    movement_digest = models.CharField(max_length=64)
    movement_mask = models.CharField(max_length=12)
    reserved_movement = models.CharField(max_length=64, unique=True, null=True)
    destination_digest = models.CharField(max_length=64)
    destination_mask = models.CharField(max_length=12)
    destination_kind = models.CharField(max_length=24, choices=[("original_payer", "Original payer"),
                                                                ("independently_authorized", "Independently authorized")])
    status = models.CharField(max_length=8, choices=Status, default=Status.RECORDED)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    reviewed_at = models.DateTimeField(null=True)
    confirmation_digest = models.CharField(max_length=64, null=True, unique=True)
    verified_case = models.GeneratedField(
        expression=Case(When(status="verified", then=F("refund_id"))),
        output_field=models.BigIntegerField(), db_persist=True, null=True, unique=True,
    )

    class Meta(FinancialRecord.Meta):
        constraints = [
            models.CheckConstraint(condition=Q(amount_minor__range=(1, MAX_PRICE_MINOR),
                                               method__in=["cash", "offline_upi", "bank_transfer", "external_card_terminal"],
                                               destination_kind__in=["original_payer", "independently_authorized"],
                                               returned_at__lte=F("recorded_at")), name="refund_evidence_terms_check"),
            models.CheckConstraint(condition=(
                Q(status="recorded", reviewed_by__isnull=True, reviewed_at__isnull=True, confirmation_digest__isnull=True)
                | (Q(status__in=["verified", "invalid", "disputed"], reviewed_by__isnull=False, reviewed_at__isnull=False)
                   & ~Q(reviewed_by=F("recorded_by")))), name="refund_evidence_review_check"),
            models.CheckConstraint(condition=~Q(status="verified") | Q(reserved_movement=F("movement_digest"),
                                               reserved_movement__isnull=False, confirmation_digest__isnull=False),
                                   name="refund_verified_proof_check"),
        ]


class ReconciliationCase(FinancialRecord):
    class Kind(models.TextChoices):
        FUNDS = "received_funds", "Unallocated received funds"
        DUPLICATE = "duplicate_claim", "Duplicate payment claim"
        RETURN = "return_exception", "Returned-funds exception"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        REVIEW = "under_review", "Under review"
        RESOLVED = "resolved", "Resolved"

    reference = models.CharField(max_length=35, unique=True)
    order = models.ForeignKey(MembershipOrder, on_delete=models.PROTECT, related_name="reconciliations")
    payment = models.ForeignKey(MembershipPayment, on_delete=models.PROTECT, null=True, related_name="reconciliations")
    evidence = models.OneToOneField(RefundEvidence, on_delete=models.PROTECT, null=True, related_name="exception")
    kind = models.CharField(max_length=18, choices=Kind)
    status = models.CharField(max_length=14, choices=Status, default=Status.OPEN)
    dedupe_digest = models.CharField(max_length=64, unique=True)
    evidence_mask = models.CharField(max_length=12, blank=True)
    opened_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    opened_at = models.DateTimeField(default=timezone.now)
    outcome = models.CharField(max_length=32, blank=True)
    resolved_at = models.DateTimeField(null=True)

    class Meta(FinancialRecord.Meta):
        constraints = [
            models.CheckConstraint(condition=(Q(kind="received_funds", payment__isnull=False, evidence__isnull=True)
                                               | Q(kind="duplicate_claim", payment__isnull=True, evidence__isnull=True)
                                               | Q(kind="return_exception", payment__isnull=False, evidence__isnull=False)),
                                   name="reconciliation_subject_check"),
            models.CheckConstraint(condition=(Q(status__in=["open", "under_review"], resolved_at__isnull=True)
                                               | (Q(status="resolved", resolved_at__isnull=False) & ~Q(outcome=""))),
                                   name="reconciliation_state_check"),
        ]
        indexes = [models.Index(fields=["status", "opened_at"], name="recon_status_queue_idx")]


class AdjustmentDocument(FinancialRecord):
    reference = models.CharField(max_length=35, unique=True)
    refund = models.OneToOneField(RefundCase, on_delete=models.PROTECT, related_name="adjustment")
    evidence = models.OneToOneField(RefundEvidence, on_delete=models.PROTECT)
    original_invoice = models.ForeignKey(MembershipInvoice, on_delete=models.PROTECT, null=True)
    issued_at = models.DateTimeField()
    snapshot = models.JSONField(editable=False)


class FinancialCaseEvent(FinancialRecord):
    refund = models.ForeignKey(RefundCase, on_delete=models.PROTECT, null=True, related_name="events")
    reconciliation = models.ForeignKey(ReconciliationCase, on_delete=models.PROTECT, null=True, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=32)
    detail = models.JSONField(default=dict, editable=False)
    recorded_at = models.DateTimeField(default=timezone.now)
    key_digest = models.CharField(max_length=64, null=True)
    payload_digest = models.CharField(max_length=64, blank=True)

    class Meta(FinancialRecord.Meta):
        constraints = [
            models.CheckConstraint(condition=(Q(refund__isnull=False, reconciliation__isnull=True)
                                               | Q(refund__isnull=True, reconciliation__isnull=False)),
                                   name="financial_case_audit_one_subject"),
            models.UniqueConstraint(fields=["actor", "action", "key_digest"], name="financial_case_request_unique"),
        ]
