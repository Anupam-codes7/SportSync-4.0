from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Reservation(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    reference = models.CharField(max_length=35, unique=True, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reservations")
    facility = models.ForeignKey("catalogue.Facility", on_delete=models.PROTECT, related_name="reservations")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    cancel_until = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status, default=Status.CONFIRMED)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=200, blank=True)
    confirmation = models.JSONField(editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(starts_at__lt=F("ends_at"), cancel_until__lt=F("starts_at")),
                                   name="reservation_time_bounds"),
            models.CheckConstraint(
                condition=Q(status="confirmed", cancelled_at__isnull=True, cancellation_reason="")
                | Q(status="cancelled", cancelled_at__isnull=False),
                name="reservation_state_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["facility", "status", "starts_at", "ends_at"], name="reservation_occupancy_idx"),
            models.Index(fields=["customer", "-starts_at", "-id"], name="reservation_history_idx"),
        ]


class ReservationRequest(models.Model):
    class Operation(models.TextChoices):
        CREATE = "create", "Create"
        CANCEL = "cancel", "Cancel"

    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reservation = models.ForeignKey(Reservation, on_delete=models.PROTECT)
    operation = models.CharField(max_length=6, choices=Operation)
    key_digest = models.CharField(max_length=64)
    payload_digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["customer", "operation", "key_digest"], name="reservation_request_unique"),
        ]
