import uuid

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q


class Publication(models.TextChoices):
    DRAFT = "draft", "Draft"
    PUBLISHED = "published", "Published"
    ARCHIVED = "archived", "Archived"


class EquipmentItem(models.Model):
    class TrackingMode(models.TextChoices):
        INDIVIDUAL = "individual", "Individually tracked"
        BULK = "bulk", "Bulk quantity"

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=60, db_index=True)
    tracking_mode = models.CharField(max_length=12, choices=TrackingMode)
    description = models.CharField(max_length=2000, blank=True)
    brand_model = models.CharField(max_length=120, blank=True)
    specifications = models.JSONField(default=list, blank=True)
    hotspots = models.JSONField(default=list, blank=True)
    image = models.CharField(max_length=240, blank=True, validators=[RegexValidator(
        r"\A/media/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+\.(?:webp|avif|jpg|jpeg|png)\Z",
        "Use an approved bundled image under /media/.",
    )])
    image_alt = models.CharField(max_length=220, blank=True)
    sports = models.ManyToManyField("catalogue.Sport", related_name="equipment_items", blank=True)
    status = models.CharField(max_length=12, choices=Publication, default=Publication.DRAFT)
    is_synthetic = models.BooleanField(default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "name", "pk"]
        indexes = [models.Index(fields=["status", "category", "name"], name="equipment_public_cat_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=Publication.values), name="equipment_item_status_valid"),
            models.CheckConstraint(condition=Q(tracking_mode__in=["individual", "bulk"]), name="equipment_tracking_mode_valid"),
            models.CheckConstraint(condition=Q(image="", image_alt="") | (~Q(image="") & ~Q(image_alt="")),
                                   name="equipment_image_alt_pair"),
        ]

    def __str__(self):
        return self.name


class VenueEquipmentStock(models.Model):
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    venue = models.ForeignKey("catalogue.Venue", on_delete=models.PROTECT, related_name="equipment_stocks")
    item = models.ForeignKey(EquipmentItem, on_delete=models.PROTECT, related_name="venue_stocks")
    total_quantity = models.PositiveIntegerField(default=0)
    maintenance_quantity = models.PositiveIntegerField(default=0)
    damaged_quantity = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["venue__name", "item__category", "item__name"]
        constraints = [
            models.UniqueConstraint(fields=["venue", "item"], name="venue_equipment_unique"),
            models.CheckConstraint(condition=Q(maintenance_quantity__lte=F("total_quantity")),
                                   name="equipment_maint_lte_total"),
            models.CheckConstraint(condition=Q(damaged_quantity__lte=F("total_quantity")),
                                   name="equipment_damaged_lte_total"),
            models.CheckConstraint(condition=Q(maintenance_quantity__lte=F("total_quantity") - F("damaged_quantity")),
                                   name="equipment_unavailable_lte_total"),
        ]
        indexes = [models.Index(fields=["venue", "is_active"], name="venue_equipment_active_idx")]

    def __str__(self):
        return f"{self.venue} · {self.item}"


class EquipmentAsset(models.Model):
    class Condition(models.TextChoices):
        NEW = "new", "New"
        GOOD = "good", "Good"
        FAIR = "fair", "Fair"
        WORN = "worn", "Worn"
        DAMAGED = "damaged", "Damaged"

    class OperationalStatus(models.TextChoices):
        AVAILABLE = "available", "Available"
        ISSUED = "issued", "Issued"
        MAINTENANCE = "maintenance", "Maintenance"
        DAMAGED = "damaged", "Damaged"
        RETIRED = "retired", "Retired"

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    stock = models.ForeignKey(VenueEquipmentStock, on_delete=models.PROTECT, related_name="assets")
    asset_code = models.CharField(max_length=48, unique=True)
    condition = models.CharField(max_length=16, choices=Condition, default=Condition.GOOD)
    operational_status = models.CharField(max_length=16, choices=OperationalStatus, default=OperationalStatus.AVAILABLE)
    notes = models.CharField(max_length=400, blank=True)
    is_synthetic = models.BooleanField(default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["asset_code"]
        indexes = [models.Index(fields=["stock", "operational_status"], name="equipment_asset_status_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(condition__in=["new", "good", "fair", "worn", "damaged"]),
                                   name="equipment_asset_cond_valid"),
            models.CheckConstraint(condition=Q(operational_status__in=["available", "issued", "maintenance", "damaged", "retired"]),
                                   name="equipment_asset_op_valid"),
        ]

    def __str__(self):
        return f"{self.asset_code} ({self.stock.item.name})"


class EquipmentRental(models.Model):
    class Status(models.TextChoices):
        RESERVED = "reserved", "Reserved"
        ISSUED = "issued", "Issued"
        RETURNED = "returned", "Returned"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    stock = models.ForeignKey(VenueEquipmentStock, on_delete=models.PROTECT, related_name="rentals")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="equipment_rentals")
    reservation = models.ForeignKey("reservations.Reservation", on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="equipment_rentals")
    enrolment = models.ForeignKey("coaching.TrainingEnrolment", on_delete=models.PROTECT, null=True, blank=True,
                                  related_name="equipment_rentals")
    quantity = models.PositiveSmallIntegerField(default=1)
    issued_quantity = models.PositiveSmallIntegerField(default=0)
    returned_quantity = models.PositiveSmallIntegerField(default=0)
    damaged_returned_quantity = models.PositiveSmallIntegerField(default=0)
    starts_at = models.DateTimeField()
    due_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status, default=Status.RESERVED)
    issued_at = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    returned_at = models.DateTimeField(null=True, blank=True)
    returned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    return_condition = models.CharField(max_length=16, blank=True)
    inspection_notes = models.CharField(max_length=400, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=200, blank=True)
    assets = models.ManyToManyField(EquipmentAsset, through="EquipmentRentalAsset", related_name="rentals", blank=True)
    is_synthetic = models.BooleanField(default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-starts_at", "-id"]
        indexes = [
            models.Index(fields=["stock", "status", "starts_at", "due_at"], name="equipment_rental_window_idx"),
            models.Index(fields=["customer", "-starts_at", "-id"], name="equipment_customer_hist_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(starts_at__lt=F("due_at")), name="equipment_rental_bounds"),
            models.CheckConstraint(condition=Q(quantity__gte=1), name="equipment_rental_qty_positive"),
            models.CheckConstraint(condition=Q(issued_quantity__lte=F("quantity")), name="equipment_issued_lte_qty"),
            models.CheckConstraint(condition=Q(returned_quantity__lte=F("issued_quantity")), name="equipment_returned_lte_issued"),
            models.CheckConstraint(condition=Q(damaged_returned_quantity__lte=F("returned_quantity")),
                                   name="equipment_dmg_lte_returned"),
            models.CheckConstraint(condition=Q(status__in=["reserved", "issued", "returned", "cancelled", "expired"]),
                                   name="equipment_rental_status_valid"),
            models.CheckConstraint(condition=Q(reservation__isnull=True) | Q(enrolment__isnull=True),
                                   name="equipment_one_commitment"),
        ]


class EquipmentRentalAsset(models.Model):
    rental = models.ForeignKey(EquipmentRental, on_delete=models.PROTECT, related_name="rental_assets")
    asset = models.ForeignKey(EquipmentAsset, on_delete=models.PROTECT, related_name="rental_allocations")
    issued_at = models.DateTimeField(null=True, blank=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    return_condition = models.CharField(max_length=16, blank=True)
    inspection_notes = models.CharField(max_length=400, blank=True)
    outstanding = models.BooleanField(null=True, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["rental", "asset"], name="equipment_rental_asset_unique"),
            models.UniqueConstraint(fields=["asset", "outstanding"], name="equipment_one_open_asset"),
            models.CheckConstraint(condition=(
                Q(outstanding=True, outstanding__isnull=False, issued_at__isnull=False, returned_at__isnull=True)
                | (Q(outstanding__isnull=True) & (Q(issued_at__isnull=True) | Q(returned_at__isnull=False)))
            ), name="equipment_asset_handover_state"),
        ]


class EquipmentRequest(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    operation = models.CharField(max_length=16)
    key_digest = models.CharField(max_length=64)
    payload_digest = models.CharField(max_length=64)
    rental = models.ForeignKey(EquipmentRental, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["actor", "operation", "key_digest"], name="equipment_actor_request_key"),
        ]


class EquipmentMaintenance(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLEARED = "cleared", "Cleared"

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    stock = models.ForeignKey(VenueEquipmentStock, on_delete=models.PROTECT, related_name="maintenance_cases")
    asset = models.ForeignKey(EquipmentAsset, on_delete=models.PROTECT, null=True, blank=True,
                              related_name="maintenance_cases")
    quantity = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=12, choices=Status, default=Status.OPEN)
    reason = models.CharField(max_length=400)
    reported_condition = models.CharField(max_length=16, choices=EquipmentAsset.Condition)
    clearance_condition = models.CharField(max_length=16, blank=True)
    clearance_notes = models.CharField(max_length=400, blank=True)
    opened_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    opened_at = models.DateTimeField(auto_now_add=True)
    cleared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    cleared_at = models.DateTimeField(null=True, blank=True)
    is_synthetic = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["-opened_at", "-id"]
        indexes = [models.Index(fields=["stock", "status"], name="equipment_maint_status_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gte=1), name="equipment_maint_qty_positive"),
            models.CheckConstraint(condition=Q(status__in=["open", "cleared"]), name="equipment_maint_status_valid"),
            models.CheckConstraint(
                condition=Q(status="open", cleared_at__isnull=True) | Q(status="cleared", cleared_at__isnull=False),
                name="equipment_maint_cleared_pair",
            ),
        ]


class EquipmentAuditEvent(models.Model):
    class Kind(models.TextChoices):
        STOCK_ADJUSTMENT = "stock_adjustment", "Stock adjustment"
        ASSET_REGISTERED = "asset_registered", "Asset registered"
        ASSET_STATUS = "asset_status", "Asset status change"
        RENTAL_RESERVED = "rental_reserved", "Rental reserved"
        RENTAL_ISSUED = "rental_issued", "Equipment issued"
        RENTAL_RETURNED = "rental_returned", "Equipment returned"
        RENTAL_CANCELLED = "rental_cancelled", "Rental cancelled"
        MAINTENANCE_OPENED = "maintenance_opened", "Maintenance opened"
        MAINTENANCE_CLEARED = "maintenance_cleared", "Maintenance cleared"

    stock = models.ForeignKey(VenueEquipmentStock, on_delete=models.PROTECT, related_name="audit_events")
    asset = models.ForeignKey(EquipmentAsset, on_delete=models.PROTECT, null=True, blank=True, related_name="audit_events")
    rental = models.ForeignKey(EquipmentRental, on_delete=models.PROTECT, null=True, blank=True, related_name="audit_events")
    maintenance = models.ForeignKey(EquipmentMaintenance, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="audit_events")
    kind = models.CharField(max_length=24, choices=Kind)
    previous_state = models.CharField(max_length=64, blank=True)
    new_state = models.CharField(max_length=64, blank=True)
    quantity_delta = models.IntegerField(default=0)
    reason = models.CharField(max_length=400, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at", "-id"]
        indexes = [models.Index(fields=["stock", "-recorded_at", "-id"], name="equipment_audit_stock_idx")]
