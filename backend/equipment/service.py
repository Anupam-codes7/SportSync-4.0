import hashlib
import json
import re
import time
from collections import defaultdict
from datetime import timedelta

from config.workflow_policy import synthetic_data_visible
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from accounts.models import VenueRoleAssignment
from accounts.security import active_roles, lock_accounts
from catalogue.models import Facility
from coaching.models import TrainingEnrolment, TrainingSession
from config.mysql_transactions import mysql_transaction
from reservations.models import Reservation
from reservations.service import customer_eligible

from .models import (
    EquipmentAsset, EquipmentAuditEvent, EquipmentItem, EquipmentMaintenance,
    EquipmentRental, EquipmentRentalAsset, EquipmentRequest, Publication, VenueEquipmentStock,
)

Role = VenueRoleAssignment.Role
RentalStatus = EquipmentRental.Status
AssetStatus = EquipmentAsset.OperationalStatus
Condition = EquipmentAsset.Condition
TrackingMode = EquipmentItem.TrackingMode
AuditKind = EquipmentAuditEvent.Kind
MAX_RENTAL_DAYS = 14


class EquipmentError(Exception):
    def __init__(self, code, message, status=409, *, fields=None, warnings=None):
        self.code = code
        self.status = status
        self.fields = fields
        self.warnings = warnings or []
        super().__init__(message)


equipment_write = mysql_transaction(
    lambda: EquipmentError("equipment_busy", "Equipment inventory is busy. Retry the operation.", 503),
    durable=False,
)


def payload_digest(payload):
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def key_digest(raw_key):
    if not isinstance(raw_key, str) or not re.fullmatch(r"[A-Za-z0-9._~-]{8,128}", raw_key):
        raise EquipmentError("invalid_idempotency_key", "Provide an Idempotency-Key of 8-128 URL-safe characters.", 400)
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def venue_permissions(actor, venue_id):
    if not actor.is_authenticated or not actor.is_active or not actor.email_verified_at:
        return set()
    if actor.is_superuser:
        return {"admin", "desk", "coach"}
    roles = set(active_roles(actor).filter(venue_id=venue_id).values_list("role", flat=True))
    perms = set()
    if Role.ADMIN in roles:
        perms.update({"admin", "desk", "coach"})
    if Role.RECEPTION in roles:
        perms.add("desk")
    if Role.COACH in roles:
        perms.add("coach")
    return perms


def require_venue_permission(actor, venue_id, permission):
    if permission not in venue_permissions(actor, venue_id):
        raise EquipmentError("equipment_forbidden", "You do not have permission for this venue equipment action.", 403)


def enforce_fresh(fresh_until):
    if type(fresh_until) not in (int, float) or time.time() >= fresh_until:
        raise EquipmentError(
            "fresh_authentication_required",
            "Confirm your password to complete this inventory adjustment.",
            403,
        )


def lock_stock(actor, stock_id, customers=(), *, reservation_ref=None, enrolment_ref=None, rental=None):
    accounts = lock_accounts(actor.pk, *customers)
    current = accounts.get(actor.pk)
    if not current or not constant_time_compare(current.get_session_auth_hash(), actor.get_session_auth_hash()):
        raise EquipmentError("authentication_required", "Sign in to continue.", 401)
    if rental:
        if rental.reservation_id:
            Facility.objects.select_for_update().get(pk=rental.reservation.facility_id)
        if rental.enrolment_id:
            TrainingSession.objects.select_for_update().get(pk=rental.enrolment.session_id)
    elif reservation_ref:
        facility_id = Reservation.objects.filter(reference=reservation_ref, customer=current).values_list("facility_id", flat=True).first()
        if facility_id:
            Facility.objects.select_for_update().get(pk=facility_id)
    elif enrolment_ref:
        session_id = TrainingEnrolment.objects.filter(reference=enrolment_ref, customer=current).values_list("session_id", flat=True).first()
        if session_id:
            TrainingSession.objects.select_for_update().get(pk=session_id)
    stock = VenueEquipmentStock.objects.select_for_update().get(pk=stock_id)
    assets = list(EquipmentAsset.objects.select_for_update().filter(stock_id=stock.pk).order_by("pk"))
    return current, stock, assets, accounts


def reserved_peak(stock, start, end=None, *, rentals=None):
    rows = rentals if rentals is not None else stock.rentals.filter(status=RentalStatus.RESERVED, due_at__gt=start)
    events = defaultdict(int)
    for rental in rows:
        if rental.status != RentalStatus.RESERVED or rental.due_at <= start or (end and rental.starts_at >= end):
            continue
        events[max(start, rental.starts_at)] += rental.quantity
        events[min(end, rental.due_at) if end else rental.due_at] -= rental.quantity
    count = peak = 0
    for boundary in sorted(events):
        count += events[boundary]
        peak = max(count, peak)
    return peak


def compute_stock_metrics(stock, *, starts_at=None, due_at=None, now=None):
    now = now or timezone.now()
    rentals = list(
        EquipmentRental.objects.filter(
            stock=stock,
            status__in=[RentalStatus.RESERVED, RentalStatus.ISSUED],
        )
    )
    overdue_count = sum(1 for r in rentals if r.status == RentalStatus.ISSUED and r.due_at < now)
    overdue_units = sum(max(0, r.issued_quantity - r.returned_quantity) for r in rentals if r.status == RentalStatus.ISSUED and r.due_at < now)

    if stock.item.tracking_mode == TrackingMode.INDIVIDUAL:
        assets = list(stock.assets.all())
        total = len(assets)
        available_now = sum(1 for a in assets if a.operational_status == AssetStatus.AVAILABLE and a.condition != Condition.DAMAGED)
        issued_now = sum(1 for a in assets if a.operational_status == AssetStatus.ISSUED)
        maintenance_now = sum(1 for a in assets if a.operational_status == AssetStatus.MAINTENANCE)
        damaged_now = sum(1 for a in assets if a.operational_status == AssetStatus.DAMAGED)
        retired_now = sum(1 for a in assets if a.operational_status == AssetStatus.RETIRED)
        usable_total = available_now + issued_now

        available_for_window = max(0, available_now - reserved_peak(stock, starts_at or now, due_at, rentals=rentals))
        reserved_active = sum(r.quantity for r in rentals if r.status == RentalStatus.RESERVED and r.due_at > now)
        return {
            "trackingMode": TrackingMode.INDIVIDUAL,
            "totalQuantity": total,
            "usableQuantity": usable_total,
            "availableQuantity": available_for_window,
            "availableNow": available_now,
            "reservedQuantity": reserved_active,
            "issuedQuantity": issued_now,
            "maintenanceQuantity": maintenance_now,
            "damagedQuantity": damaged_now,
            "retiredQuantity": retired_now,
            "overdueRentals": overdue_count,
            "overdueUnits": overdue_units,
        }

    # Bulk quantity tracking
    total = stock.total_quantity
    maintenance_now = stock.maintenance_quantity
    damaged_now = stock.damaged_quantity
    usable_total = max(0, total - maintenance_now - damaged_now)
    issued_now = sum(max(0, r.issued_quantity - r.returned_quantity) for r in rentals if r.status == RentalStatus.ISSUED)

    available_for_window = max(0, usable_total - issued_now - reserved_peak(stock, starts_at or now, due_at, rentals=rentals))
    reserved_active = sum(r.quantity for r in rentals if r.status == RentalStatus.RESERVED and r.due_at > now)
    return {
        "trackingMode": TrackingMode.BULK,
        "totalQuantity": total,
        "usableQuantity": usable_total,
        "availableQuantity": available_for_window,
        "availableNow": max(0, usable_total - issued_now),
        "reservedQuantity": reserved_active,
        "issuedQuantity": issued_now,
        "maintenanceQuantity": maintenance_now,
        "damagedQuantity": damaged_now,
        "retiredQuantity": 0,
        "overdueRentals": overdue_count,
        "overdueUnits": overdue_units,
    }


def is_public_stock(stock):
    return (
        stock.is_active
        and stock.venue.is_published
        and stock.item.status == Publication.PUBLISHED
        and (synthetic_data_visible() or not (stock.venue.is_synthetic or stock.item.is_synthetic))
    )


@equipment_write
def reserve_equipment(
    actor,
    *,
    stock_id,
    quantity,
    starts_at,
    due_at,
    raw_key,
    reservation_ref=None,
    enrolment_ref=None,
):
    digest_k = key_digest(raw_key)
    digest_p = payload_digest({
        "stock_id": stock_id,
        "quantity": quantity,
        "starts_at": starts_at.isoformat(),
        "due_at": due_at.isoformat(),
        "reservation_ref": str(reservation_ref or ""),
        "enrolment_ref": str(enrolment_ref or ""),
    })

    if not customer_eligible(actor):
        raise EquipmentError("customer_ineligible", "Verified active customer account required to reserve equipment.", 403)
    if type(quantity) is not int or not 1 <= quantity <= 25:
        raise EquipmentError("invalid_quantity", "Choose a quantity between 1 and 25.", 400, fields={"quantity": ["Enter 1 to 25."]})
    if reservation_ref and enrolment_ref:
        raise EquipmentError("invalid_link", "Choose either one booking or one training enrolment.", 400)
    current, stock, _assets, _accounts = lock_stock(actor, stock_id, reservation_ref=reservation_ref, enrolment_ref=enrolment_ref)
    if not customer_eligible(current):
        raise EquipmentError("customer_ineligible", "A verified customer account is required.", 403)

    existing_req = EquipmentRequest.objects.select_related("rental").filter(
        actor=current, operation="reserve", key_digest=digest_k
    ).first()
    if existing_req:
        if existing_req.payload_digest != digest_p:
            raise EquipmentError("idempotency_conflict", "Idempotency-Key was already used with different rental parameters.", 409)
        return existing_req.rental, False

    now = timezone.now()
    validate_window(starts_at, due_at, now)
    if not is_public_stock(stock):
        raise EquipmentError("equipment_unavailable", "This equipment is not available for reservation at this venue.", 409)

    linked_reservation = None
    if reservation_ref:
        linked_reservation = Reservation.objects.select_related("facility").filter(
            reference=reservation_ref, customer=current, facility__venue=stock.venue, status=Reservation.Status.CONFIRMED,
            starts_at__lt=due_at, ends_at__gt=max(starts_at, now),
        ).first()
        if linked_reservation is None:
            raise EquipmentError("invalid_reservation", "Selected facility reservation is not active for your account at this venue.", 400)

    linked_enrolment = None
    if enrolment_ref:
        linked_enrolment = TrainingEnrolment.objects.select_related("session__batch__programme").filter(
            reference=enrolment_ref,
            customer=current,
            session__batch__programme__venue=stock.venue,
            status=TrainingEnrolment.Status.CONFIRMED,
            session__status=TrainingSession.Status.SCHEDULED,
            session__starts_at__lt=due_at, session__ends_at__gt=max(starts_at, now),
        ).first()
        if linked_enrolment is None:
            raise EquipmentError("invalid_enrolment", "Selected training enrolment is not confirmed for your account at this venue.", 400)

    metrics = compute_stock_metrics(stock, starts_at=starts_at, due_at=due_at, now=now)
    if metrics["availableQuantity"] < quantity:
        raise EquipmentError(
            "insufficient_stock",
            f"Only {metrics['availableQuantity']} unit(s) available for the selected window.",
            409,
        )

    rental = EquipmentRental.objects.create(
        stock=stock,
        customer=current,
        reservation=linked_reservation,
        enrolment=linked_enrolment,
        quantity=quantity,
        starts_at=starts_at,
        due_at=due_at,
        status=RentalStatus.RESERVED,
    )
    EquipmentRequest.objects.create(
        actor=current,
        operation="reserve",
        key_digest=digest_k,
        payload_digest=digest_p,
        rental=rental,
    )
    EquipmentAuditEvent.objects.create(
        stock=stock,
        rental=rental,
        kind=AuditKind.RENTAL_RESERVED,
        previous_state="",
        new_state=RentalStatus.RESERVED,
        quantity_delta=quantity,
        reason="Customer equipment reservation created.",
        actor=current,
    )
    return rental, True


def validate_window(start, due, now):
    if start >= due or due <= now or start < now - timedelta(minutes=5):
        raise EquipmentError("invalid_window", "Choose a valid upcoming rental window.", 400)
    if due - start > timedelta(days=MAX_RENTAL_DAYS):
        raise EquipmentError("window_too_long", f"Rental duration cannot exceed {MAX_RENTAL_DAYS} days.", 400)


def record_cancellation(rental, actor, reason, now):
    rental.status = RentalStatus.CANCELLED
    rental.cancelled_at = now
    rental.cancellation_reason = reason
    rental.save(update_fields=["status", "cancelled_at", "cancellation_reason", "updated_at"])
    EquipmentAuditEvent.objects.create(stock_id=rental.stock_id, rental=rental, kind=AuditKind.RENTAL_CANCELLED,
                                       previous_state=RentalStatus.RESERVED, new_state=rental.status,
                                       quantity_delta=-rental.quantity, reason=reason, actor=actor)


def cancel_linked_rentals(actor, **link):
    """Caller already holds the linked facility or session lock."""
    rentals = EquipmentRental.objects.filter(**link, status=RentalStatus.RESERVED)
    stock_ids = set(rentals.values_list("stock_id", flat=True))
    list(VenueEquipmentStock.objects.select_for_update().filter(pk__in=stock_ids).order_by("pk"))
    now = timezone.now()
    for rental in rentals.order_by("pk"):
        if rental.due_at > now:
            record_cancellation(rental, actor, "Linked booking or training enrolment was cancelled.", now)


@equipment_write
def cancel_rental(actor, *, rental_id, reason=""):
    probe = EquipmentRental.objects.select_related("stock").get(pk=rental_id)
    current, stock, _assets, _accounts = lock_stock(actor, probe.stock_id, customers=(probe.customer_id,))
    rental = EquipmentRental.objects.select_for_update().get(pk=rental_id)

    is_owner = rental.customer_id == current.pk
    is_staff = "desk" in venue_permissions(current, stock.venue_id)
    if not ((is_owner and customer_eligible(current)) or is_staff):
        raise EquipmentError("equipment_forbidden", "You do not have permission to cancel this rental.", 403)

    if rental.status == RentalStatus.CANCELLED:
        return rental, False
    if rental.status != RentalStatus.RESERVED:
        raise EquipmentError("invalid_rental_state", "Only reserved rentals that have not been issued can be cancelled.", 409)
    now = timezone.now()
    if now >= rental.due_at:
        raise EquipmentError("rental_expired", "The uncollected reservation has expired.", 409)

    clean_reason = (reason or "").strip()[:200] or ("Cancelled by customer." if is_owner and not is_staff else "Cancelled by venue staff.")
    record_cancellation(rental, current, clean_reason, now)
    return rental, True


@equipment_write
def issue_equipment(actor, *, rental_id, asset_codes=(), quantity=None, raw_key=None):
    probe = EquipmentRental.objects.select_related("stock").get(pk=rental_id)
    require_venue_permission(actor, probe.stock.venue_id, "desk")

    digest_k = key_digest(raw_key) if raw_key else None
    digest_p = payload_digest({"rental_id": rental_id, "asset_codes": sorted(asset_codes), "quantity": quantity})

    current, stock, locked_assets, accounts = lock_stock(actor, probe.stock_id, customers=(probe.customer_id,), rental=probe)
    require_venue_permission(current, stock.venue_id, "desk")
    rental = EquipmentRental.objects.select_for_update().get(pk=rental_id)

    if digest_k:
        existing_req = EquipmentRequest.objects.select_related("rental").filter(
            actor=current, operation="issue", key_digest=digest_k
        ).first()
        if existing_req:
            if existing_req.payload_digest != digest_p:
                raise EquipmentError("idempotency_conflict", "Idempotency-Key was already used with different issue parameters.", 409)
            return existing_req.rental, False

    if rental.status != RentalStatus.RESERVED:
        raise EquipmentError("invalid_rental_state", f"Cannot issue equipment from rental in '{rental.status}' state.", 409)

    now = timezone.now()
    if now < rental.starts_at:
        raise EquipmentError("issue_too_early", "Physical issue opens at the reserved start time.", 409)
    if now >= rental.due_at:
        raise EquipmentError("rental_expired", "This reservation has passed its due time and cannot be issued.", 409)
    if not stock.is_active or not customer_eligible(accounts[rental.customer_id]):
        raise EquipmentError("issue_ineligible", "This inventory or customer is unavailable for issue.", 409)
    if (rental.reservation_id and rental.reservation.status != Reservation.Status.CONFIRMED) or (
        rental.enrolment_id and (rental.enrolment.status != TrainingEnrolment.Status.CONFIRMED
                                 or rental.enrolment.session.status == TrainingSession.Status.CANCELLED)
    ):
        raise EquipmentError("linked_cancelled", "The linked booking or enrolment is unavailable.", 409)

    asset_by_code = {a.asset_code: a for a in locked_assets}
    chosen_assets = []
    if stock.item.tracking_mode == TrackingMode.INDIVIDUAL:
        codes = [c.strip() for c in asset_codes if isinstance(c, str) and c.strip()]
        if len(codes) != rental.quantity or len(set(codes)) != len(codes):
            raise EquipmentError(
                "invalid_assets",
                f"Select exactly {rental.quantity} distinct available asset code(s).",
                400,
                fields={"assetCodes": [f"Select {rental.quantity} distinct available asset(s)."]},
            )
        for code in codes:
            asset = asset_by_code.get(code)
            if asset is None:
                raise EquipmentError("asset_not_found", f"Asset '{code}' does not belong to this venue equipment item.", 400)
            if asset.operational_status != AssetStatus.AVAILABLE or asset.condition == Condition.DAMAGED:
                raise EquipmentError("asset_unavailable", f"Asset '{code}' is currently '{asset.operational_status}' and cannot be issued.", 409)
            chosen_assets.append(asset)
        issue_qty = len(chosen_assets)
    else:
        issue_qty = rental.quantity if quantity is None else quantity
        if type(issue_qty) is not int or issue_qty != rental.quantity:
            raise EquipmentError("invalid_quantity", f"Issue quantity must match the reserved quantity ({rental.quantity}).", 400)
        metrics = compute_stock_metrics(stock, now=now)
        if metrics["availableNow"] < issue_qty:
            raise EquipmentError("insufficient_stock", "Insufficient usable physical stock to issue this rental.", 409)

    for asset in chosen_assets:
        prev = asset.operational_status
        asset.operational_status = AssetStatus.ISSUED
        asset.save(update_fields=["operational_status", "updated_at"])
        EquipmentRentalAsset.objects.create(rental=rental, asset=asset, issued_at=now, outstanding=True)
        EquipmentAuditEvent.objects.create(
            stock=stock,
            asset=asset,
            rental=rental,
            kind=AuditKind.ASSET_STATUS,
            previous_state=prev,
            new_state=AssetStatus.ISSUED,
            quantity_delta=0,
            reason=f"Issued on rental {rental.reference}.",
            actor=current,
        )

    rental.status = RentalStatus.ISSUED
    rental.issued_quantity = issue_qty
    rental.issued_at = now
    rental.issued_by = current
    rental.save(update_fields=["status", "issued_quantity", "issued_at", "issued_by", "updated_at"])

    if digest_k:
        EquipmentRequest.objects.create(
            actor=current, operation="issue", key_digest=digest_k, payload_digest=digest_p, rental=rental
        )

    EquipmentAuditEvent.objects.create(
        stock=stock,
        rental=rental,
        kind=AuditKind.RENTAL_ISSUED,
        previous_state=RentalStatus.RESERVED,
        new_state=RentalStatus.ISSUED,
        quantity_delta=issue_qty,
        reason="Physical equipment handover confirmed.",
        actor=current,
    )
    return rental, True


@equipment_write
def return_equipment(
    actor,
    *,
    rental_id,
    returned_quantity=None,
    damaged_quantity=0,
    asset_returns=None,
    condition=Condition.GOOD,
    inspection_notes="",
    raw_key=None,
    expected_returned=None,
):
    probe = EquipmentRental.objects.select_related("stock").get(pk=rental_id)
    require_venue_permission(actor, probe.stock.venue_id, "desk")

    digest_k = key_digest(raw_key) if raw_key else None
    digest_p = payload_digest({
        "rental_id": rental_id,
        "returned_quantity": returned_quantity,
        "damaged_quantity": damaged_quantity,
        "asset_returns": asset_returns or [],
        "condition": condition,
        "inspection_notes": inspection_notes,
        "expected_returned": expected_returned,
    })

    current, stock, locked_assets, _accounts = lock_stock(actor, probe.stock_id, customers=(probe.customer_id,))
    require_venue_permission(current, stock.venue_id, "desk")
    rental = EquipmentRental.objects.select_for_update().get(pk=rental_id)

    if digest_k:
        existing_req = EquipmentRequest.objects.select_related("rental").filter(
            actor=current, operation="return", key_digest=digest_k
        ).first()
        if existing_req:
            if existing_req.payload_digest != digest_p:
                raise EquipmentError("idempotency_conflict", "Idempotency-Key was already used with different return parameters.", 409)
            return existing_req.rental, False

    if rental.status != RentalStatus.ISSUED:
        raise EquipmentError("invalid_rental_state", f"Cannot process return for rental in '{rental.status}' state.", 409)
    if type(expected_returned) is not int or expected_returned != rental.returned_quantity:
        raise EquipmentError("stale_return", "Reload the rental before confirming this return.", 409)

    remaining = rental.issued_quantity - rental.returned_quantity
    if remaining <= 0:
        raise EquipmentError("already_returned", "All issued units for this rental have already been returned.", 409)

    if condition not in Condition.values:
        raise EquipmentError("invalid_condition", "Choose a valid inspection condition.", 400)

    now = timezone.now()
    notes = (inspection_notes or "").strip()[:400]
    asset_by_code = {a.asset_code: a for a in locked_assets}

    if stock.item.tracking_mode == TrackingMode.INDIVIDUAL:
        open_allocs = {
            ra.asset.asset_code: ra
            for ra in EquipmentRentalAsset.objects.select_related("asset").select_for_update().filter(
                rental=rental, returned_at__isnull=True
            )
        }
        items = asset_returns or [
            {"assetCode": code, "condition": condition, "notes": notes}
            for code in open_allocs
        ]
        if not items or len(items) > len(open_allocs):
            raise EquipmentError("invalid_return_assets", "Specify valid unreturned assets for this rental.", 400)
        seen = set()
        batch_returned = 0
        batch_damaged = 0
        for entry in items:
            code = (entry.get("assetCode") or "").strip()
            if not code or code in seen or code not in open_allocs:
                raise EquipmentError("invalid_return_assets", f"Asset '{code}' is not currently outstanding on this rental.", 400)
            seen.add(code)
            item_cond = entry.get("condition") or condition
            if item_cond not in Condition.values:
                raise EquipmentError("invalid_condition", "Choose a valid return condition for each asset.", 400)
            item_notes = (entry.get("notes") if entry.get("notes") is not None else notes)[:400]
            ra = open_allocs[code]
            asset = asset_by_code[code]
            if asset.operational_status != AssetStatus.ISSUED or ra.outstanding is not True:
                raise EquipmentError("invalid_asset_state", "The physical asset is no longer marked as issued.", 409)
            prev_op = asset.operational_status
            is_damaged = item_cond == Condition.DAMAGED
            asset.condition = item_cond
            asset.operational_status = AssetStatus.DAMAGED if is_damaged else AssetStatus.AVAILABLE
            if item_notes:
                asset.notes = item_notes
            asset.save(update_fields=["condition", "operational_status", "notes", "updated_at"])

            ra.returned_at = now
            ra.outstanding = None
            ra.return_condition = item_cond
            ra.inspection_notes = item_notes
            ra.save(update_fields=["returned_at", "outstanding", "return_condition", "inspection_notes"])

            batch_returned += 1
            if is_damaged:
                batch_damaged += 1

            EquipmentAuditEvent.objects.create(
                stock=stock,
                asset=asset,
                rental=rental,
                kind=AuditKind.ASSET_STATUS,
                previous_state=prev_op,
                new_state=asset.operational_status,
                quantity_delta=0,
                reason=item_notes or f"Returned from rental {rental.reference} in '{item_cond}' condition.",
                actor=current,
            )
    else:
        batch_returned = remaining if returned_quantity is None else returned_quantity
        if type(batch_returned) is not int or not (1 <= batch_returned <= remaining):
            raise EquipmentError("invalid_return_quantity", f"Return quantity must be between 1 and {remaining}.", 400)
        batch_damaged = damaged_quantity if condition != Condition.DAMAGED else batch_returned
        if type(batch_damaged) is not int or not (0 <= batch_damaged <= batch_returned):
            raise EquipmentError("invalid_damaged_quantity", "Damaged quantity cannot exceed returned quantity.", 400)
        if batch_damaged > 0:
            stock.damaged_quantity += batch_damaged
            stock.save(update_fields=["damaged_quantity", "updated_at"])

    rental.returned_quantity += batch_returned
    rental.damaged_returned_quantity += batch_damaged
    rental.return_condition = condition
    if notes:
        rental.inspection_notes = notes
    fully_returned = rental.returned_quantity == rental.issued_quantity
    if fully_returned:
        rental.status = RentalStatus.RETURNED
        rental.returned_at = now
        rental.returned_by = current

    rental.save(update_fields=[
        "returned_quantity", "damaged_returned_quantity", "return_condition",
        "inspection_notes", "status", "returned_at", "returned_by", "updated_at",
    ])

    if digest_k:
        EquipmentRequest.objects.create(
            actor=current, operation="return", key_digest=digest_k, payload_digest=digest_p, rental=rental
        )

    EquipmentAuditEvent.objects.create(
        stock=stock,
        rental=rental,
        kind=AuditKind.RENTAL_RETURNED,
        previous_state=RentalStatus.ISSUED,
        new_state=rental.status,
        quantity_delta=batch_returned,
        reason=notes or f"Returned {batch_returned} unit(s) ({batch_damaged} damaged).",
        actor=current,
    )
    return rental, True


@equipment_write
def open_maintenance(actor, *, stock_id, reason, reported_condition=Condition.WORN, asset_code=None, quantity=1, from_damaged=False):
    probe = VenueEquipmentStock.objects.get(pk=stock_id)
    require_venue_permission(actor, probe.venue_id, "desk")
    clean_reason = (reason or "").strip()[:400]
    if not clean_reason:
        raise EquipmentError("missing_reason", "Provide a maintenance reason.", 400, fields={"reason": ["Enter a maintenance reason."]})
    if reported_condition not in Condition.values:
        raise EquipmentError("invalid_condition", "Choose a valid equipment condition.", 400)

    current, stock, locked_assets, _accounts = lock_stock(actor, stock_id)
    require_venue_permission(current, stock.venue_id, "desk")
    now = timezone.now()
    warnings = []

    if stock.item.tracking_mode == TrackingMode.INDIVIDUAL:
        code = (asset_code or "").strip()
        asset = next((a for a in locked_assets if a.asset_code == code), None)
        if asset is None:
            raise EquipmentError("asset_not_found", "Select an existing asset at this venue.", 400)
        if asset.operational_status == AssetStatus.ISSUED:
            raise EquipmentError("asset_currently_issued", "Cannot place a currently issued asset into maintenance before return.", 409)
        if asset.operational_status in (AssetStatus.MAINTENANCE, AssetStatus.RETIRED):
            raise EquipmentError("invalid_asset_state", f"Asset is already '{asset.operational_status}'.", 409)
        prev = asset.operational_status
        if prev == AssetStatus.AVAILABLE and reported_condition != Condition.DAMAGED and compute_stock_metrics(stock, now=now)["availableQuantity"] < 1:
            raise EquipmentError("stock_below_allocations", "Resolve reserved allocations before opening a planned maintenance hold.", 409)
        asset.operational_status = AssetStatus.MAINTENANCE
        asset.condition = reported_condition
        asset.notes = clean_reason
        asset.save(update_fields=["operational_status", "condition", "notes", "updated_at"])
        case = EquipmentMaintenance.objects.create(
            stock=stock,
            asset=asset,
            quantity=1,
            reason=clean_reason,
            reported_condition=reported_condition,
            opened_by=current,
        )
        EquipmentAuditEvent.objects.create(
            stock=stock,
            asset=asset,
            maintenance=case,
            kind=AuditKind.MAINTENANCE_OPENED,
            previous_state=prev,
            new_state=AssetStatus.MAINTENANCE,
            quantity_delta=-1,
            reason=clean_reason,
            actor=current,
        )
    else:
        if type(quantity) is not int or quantity < 1:
            raise EquipmentError("invalid_quantity", "Enter a positive maintenance quantity.", 400)
        metrics = compute_stock_metrics(stock, now=now)
        # Allow moving available stock or damaged stock into maintenance without exceeding total
        if type(from_damaged) is not bool or (from_damaged and reported_condition != Condition.DAMAGED):
            raise EquipmentError("invalid_damage_source", "A transfer from damaged stock requires a damaged condition.", 400)
        move_from_damaged = quantity if from_damaged else 0
        if move_from_damaged > stock.damaged_quantity:
            raise EquipmentError("invalid_damaged_quantity", "Select only physically damaged units for this transfer.", 409)
        net_increase = quantity - move_from_damaged
        available = metrics["availableNow"] if reported_condition == Condition.DAMAGED else metrics["availableQuantity"]
        if available < net_increase:
            raise EquipmentError("insufficient_stock", "Maintenance quantity exceeds currently available physical stock.", 409)
        stock.damaged_quantity -= move_from_damaged
        stock.maintenance_quantity += quantity
        stock.save(update_fields=["damaged_quantity", "maintenance_quantity", "updated_at"])
        case = EquipmentMaintenance.objects.create(
            stock=stock,
            quantity=quantity,
            reason=clean_reason,
            reported_condition=reported_condition,
            opened_by=current,
        )
        EquipmentAuditEvent.objects.create(
            stock=stock,
            maintenance=case,
            kind=AuditKind.MAINTENANCE_OPENED,
            previous_state="available",
            new_state="maintenance",
            quantity_delta=-quantity,
            reason=clean_reason,
            actor=current,
        )

    post_metrics = compute_stock_metrics(stock, now=now)
    upcoming_reserved = reserved_peak(stock, now)
    if upcoming_reserved > post_metrics["availableNow"]:
        warnings.append(
            f"Maintenance hold reduces usable stock to {post_metrics['availableNow']} while {upcoming_reserved} reserved unit(s) remain scheduled."
        )
    return case, warnings


@equipment_write
def clear_maintenance(actor, *, case_id, clearance_condition=Condition.GOOD, clearance_notes=""):
    probe = EquipmentMaintenance.objects.select_related("stock").get(pk=case_id)
    require_venue_permission(actor, probe.stock.venue_id, "admin")
    if clearance_condition not in Condition.values or clearance_condition == Condition.DAMAGED:
        raise EquipmentError("invalid_condition", "Choose a serviceable condition (new, good, fair, or worn) to clear maintenance.", 400)

    current, stock, locked_assets, _accounts = lock_stock(actor, probe.stock_id)
    require_venue_permission(current, stock.venue_id, "admin")
    case = EquipmentMaintenance.objects.select_for_update().get(pk=case_id)
    if case.status == EquipmentMaintenance.Status.CLEARED:
        return case, False

    now = timezone.now()
    notes = (clearance_notes or "").strip()[:400]
    if case.asset_id:
        asset = next(a for a in locked_assets if a.pk == case.asset_id)
        if asset.operational_status != AssetStatus.MAINTENANCE:
            raise EquipmentError("invalid_asset_state", "The asset is no longer held for maintenance.", 409)
        asset.operational_status = AssetStatus.AVAILABLE
        asset.condition = clearance_condition
        if notes:
            asset.notes = notes
        asset.save(update_fields=["operational_status", "condition", "notes", "updated_at"])
        EquipmentAuditEvent.objects.create(
            stock=stock,
            asset=asset,
            maintenance=case,
            kind=AuditKind.MAINTENANCE_CLEARED,
            previous_state=AssetStatus.MAINTENANCE,
            new_state=AssetStatus.AVAILABLE,
            quantity_delta=1,
            reason=notes or "Maintenance inspection cleared.",
            actor=current,
        )
    else:
        if stock.maintenance_quantity < case.quantity:
            raise EquipmentError("invalid_stock_state", "The maintenance accounting is inconsistent.", 409)
        stock.maintenance_quantity -= case.quantity
        stock.save(update_fields=["maintenance_quantity", "updated_at"])
        EquipmentAuditEvent.objects.create(
            stock=stock,
            maintenance=case,
            kind=AuditKind.MAINTENANCE_CLEARED,
            previous_state="maintenance",
            new_state="available",
            quantity_delta=case.quantity,
            reason=notes or "Bulk maintenance cleared.",
            actor=current,
        )

    case.status = EquipmentMaintenance.Status.CLEARED
    case.clearance_condition = clearance_condition
    case.clearance_notes = notes
    case.cleared_by = current
    case.cleared_at = now
    case.save(update_fields=["status", "clearance_condition", "clearance_notes", "cleared_by", "cleared_at"])
    return case, True


@equipment_write
def adjust_bulk_stock(actor, *, stock_id, new_total, reason, fresh_until, new_damaged=None):
    probe = VenueEquipmentStock.objects.select_related("item").get(pk=stock_id)
    require_venue_permission(actor, probe.venue_id, "admin")
    enforce_fresh(fresh_until)
    if probe.item.tracking_mode != TrackingMode.BULK:
        raise EquipmentError("invalid_tracking_mode", "Bulk stock adjustments only apply to bulk-tracked equipment.", 400)
    clean_reason = (reason or "").strip()[:400]
    if not clean_reason:
        raise EquipmentError("missing_reason", "Provide an audit reason for the stock adjustment.", 400, fields={"reason": ["Enter an adjustment reason."]})
    if type(new_total) is not int or new_total < 0:
        raise EquipmentError("invalid_quantity", "Enter a non-negative total quantity.", 400)

    current, stock, _assets, _accounts = lock_stock(actor, stock_id)
    require_venue_permission(current, stock.venue_id, "admin")
    enforce_fresh(fresh_until)
    now = timezone.now()
    damaged_target = stock.damaged_quantity if new_damaged is None else new_damaged
    if damaged_target != stock.damaged_quantity:
        raise EquipmentError("use_maintenance", "Track damage through returns and maintenance clearance.", 400)

    rentals = list(EquipmentRental.objects.filter(stock=stock, status__in=[RentalStatus.RESERVED, RentalStatus.ISSUED]))
    issued_now = sum(max(0, r.issued_quantity - r.returned_quantity) for r in rentals if r.status == RentalStatus.ISSUED)
    reserved_now = reserved_peak(stock, now, rentals=rentals)
    minimum_required = stock.maintenance_quantity + damaged_target + issued_now + reserved_now
    if new_total < minimum_required:
        raise EquipmentError(
            "stock_below_allocations",
            f"Total quantity cannot be reduced below {minimum_required} due to active reservations, issued items, or maintenance holds.",
            409,
        )

    prev_total = stock.total_quantity
    delta = new_total - prev_total
    stock.total_quantity = new_total
    stock.damaged_quantity = damaged_target
    stock.save(update_fields=["total_quantity", "damaged_quantity", "updated_at"])

    EquipmentAuditEvent.objects.create(
        stock=stock,
        kind=AuditKind.STOCK_ADJUSTMENT,
        previous_state=f"total={prev_total}",
        new_state=f"total={new_total}",
        quantity_delta=delta,
        reason=clean_reason,
        actor=current,
    )
    return stock


@equipment_write
def register_individual_asset(actor, *, stock_id, asset_code, condition=Condition.NEW, notes="", fresh_until=None):
    probe = VenueEquipmentStock.objects.select_related("item").get(pk=stock_id)
    require_venue_permission(actor, probe.venue_id, "admin")
    enforce_fresh(fresh_until)
    if probe.item.tracking_mode != TrackingMode.INDIVIDUAL:
        raise EquipmentError("invalid_tracking_mode", "Asset registration only applies to individually tracked equipment.", 400)
    code = (asset_code or "").strip().upper()[:48]
    if not code:
        raise EquipmentError("invalid_asset_code", "Enter a unique asset code.", 400, fields={"assetCode": ["Enter an asset code."]})
    if condition not in Condition.values or condition == Condition.DAMAGED:
        raise EquipmentError("invalid_condition", "Choose new, good, fair, or worn condition for a newly registered asset.", 400)

    current, stock, _assets, _accounts = lock_stock(actor, stock_id)
    require_venue_permission(current, stock.venue_id, "admin")
    enforce_fresh(fresh_until)
    if EquipmentAsset.objects.filter(asset_code=code).exists():
        raise EquipmentError("duplicate_asset_code", f"Asset code '{code}' already exists.", 409, fields={"assetCode": ["Asset code already exists."]})

    asset = EquipmentAsset.objects.create(
        stock=stock,
        asset_code=code,
        condition=condition,
        operational_status=AssetStatus.AVAILABLE,
        notes=(notes or "").strip()[:400],
    )
    stock.total_quantity = stock.assets.count()
    stock.save(update_fields=["total_quantity", "updated_at"])

    EquipmentAuditEvent.objects.create(
        stock=stock,
        asset=asset,
        kind=AuditKind.ASSET_REGISTERED,
        previous_state="",
        new_state=AssetStatus.AVAILABLE,
        quantity_delta=1,
        reason=f"Registered asset {code}.",
        actor=current,
    )
    return asset


@equipment_write
def retire_asset(actor, *, stock_id, asset_code, reason, fresh_until):
    current, stock, assets, _ = lock_stock(actor, stock_id)
    require_venue_permission(current, stock.venue_id, "admin")
    enforce_fresh(fresh_until)
    asset = next((item for item in assets if item.asset_code == asset_code), None)
    if not asset or asset.operational_status not in (AssetStatus.AVAILABLE, AssetStatus.DAMAGED):
        raise EquipmentError("invalid_asset_state", "Only available or damaged assets can be retired.", 409)
    if asset.operational_status == AssetStatus.AVAILABLE and compute_stock_metrics(stock)["availableQuantity"] < 1:
        raise EquipmentError("stock_below_allocations", "Retirement would invalidate an existing reservation.", 409)
    previous = asset.operational_status
    asset.operational_status = AssetStatus.RETIRED
    asset.save(update_fields=["operational_status", "updated_at"])
    EquipmentAuditEvent.objects.create(stock=stock, asset=asset, kind=AuditKind.ASSET_STATUS,
                                       previous_state=previous, new_state=AssetStatus.RETIRED, reason=reason, actor=current)
    return asset
