import re
from datetime import UTC
from functools import wraps
from uuid import UUID
from zoneinfo import ZoneInfo

from config.workflow_policy import synthetic_data_visible
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.dateparse import parse_datetime

from accounts.security import active_roles, api_error, lock_accounts
from accounts.views import InvalidInput, endpoint, text_field
from catalogue.models import Sport, Venue
from catalogue.availability import wall_instants
from coaching.models import TrainingEnrolment, TrainingSession
from reservations.models import Reservation
from reservations.service import customer_eligible
from reservations.views import idempotency_key

from .models import EquipmentAsset, EquipmentAuditEvent, EquipmentItem, EquipmentMaintenance, EquipmentRental, Publication, VenueEquipmentStock
from .service import (
    EquipmentError, RentalStatus, Role, adjust_bulk_stock, cancel_rental, clear_maintenance, compute_stock_metrics, enforce_fresh,
    equipment_write, issue_equipment, open_maintenance, register_individual_asset, reserve_equipment, retire_asset,
    return_equipment, validate_window, venue_permissions,
)


def api(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except EquipmentError as error:
            return api_error(error.code, str(error), error.status, fields=error.fields, retry_after=1 if error.status == 503 else None)
        except IntegrityError:
            return api_error("inventory_conflict", "An inventory identifier or allocation conflicts with an existing record.", 409)
    return wrapped


def invalid(field, message):
    raise InvalidInput({field: [message]})


def number(payload, key, low=1, high=65535):
    value = payload.get(key)
    if type(value) is not int or not low <= value <= high:
        invalid(key, f"Enter a whole number from {low} to {high}.")
    return value


def uuid_value(value, field):
    try:
        if isinstance(value, str) and len(value) == 36:
            return UUID(value)
    except ValueError:
        pass
    invalid(field, "Choose a valid reference.")


def instant(value, field, zone=None):
    if isinstance(value, str) and 16 <= len(value) <= 40:
        try:
            result = parse_datetime(value)
            if result and result.utcoffset() is not None:
                return result.astimezone(UTC)
            if result and zone:
                choices = wall_instants(result, zone)
                if len(choices) == 1:
                    return choices.pop()
                invalid(field, "Choose an unambiguous venue-local time.")
        except (ValueError, OverflowError):
            pass
    invalid(field, "Provide a timestamp with its UTC offset.")


def window(data, zone=None):
    start, end = (instant(data.get(key), key, zone) for key in ("startsAt", "dueAt"))
    validate_window(start, end, timezone.now())
    return start, end


def query(request, key):
    return request.GET.get(key, "").strip()[:120]


def missing():
    return api_error("equipment_not_found", "Equipment record unavailable.", 404)


def forbidden():
    return api_error("equipment_forbidden", "Equipment access is unavailable for this account.", 403)


def venue_data(venue):
    return {"slug": venue.slug, "name": venue.name, "timeZone": venue.time_zone, "isSynthetic": venue.is_synthetic}


def item_data(item, *, private=False):
    return {
        "reference": str(item.reference), "slug": item.slug, "name": item.name, "category": item.category,
        "description": item.description, "trackingMode": item.tracking_mode, "brandModel": item.brand_model,
        "specifications": item.specifications, "hotspots": item.hotspots, "image": item.image, "imageAlt": item.image_alt,
        "isSynthetic": item.is_synthetic, "sports": [{"slug": sport.slug, "name": sport.name}
                                                   for sport in item.sports.all() if private or sport.is_published],
        **({"status": item.status} if private else {}),
    }


def stock_data(stock, *, private=False, start=None, due=None):
    metrics = compute_stock_metrics(stock, starts_at=start, due_at=due)
    return {"reference": str(stock.reference), "venue": venue_data(stock.venue),
            **({"metrics": metrics, "item": item_data(stock.item, private=True), "active": stock.is_active}
               if private else {"availableQuantity": metrics["availableQuantity"]})}


def public_stocks():
    rows = VenueEquipmentStock.objects.filter(is_active=True, venue__is_published=True, item__status=Publication.PUBLISHED)
    if not synthetic_data_visible():
        rows = rows.filter(venue__is_synthetic=False, item__is_synthetic=False)
    return rows.select_related("venue", "item")


def rentals():
    return EquipmentRental.objects.select_related(
        "stock__item", "stock__venue", "customer", "reservation", "enrolment__session",
    ).prefetch_related("rental_assets__asset")


def rental_data(rental, *, private=False):
    now = timezone.now()
    status = rental.status
    if status == RentalStatus.RESERVED and rental.due_at <= now:
        status = RentalStatus.EXPIRED
    zone = ZoneInfo(rental.stock.venue.time_zone)
    actual = rental.issued_quantity - rental.returned_quantity
    return {
        "reference": str(rental.reference), "stock": str(rental.stock.reference), "item": rental.stock.item.name,
        "itemReference": str(rental.stock.item.reference), "trackingMode": rental.stock.item.tracking_mode,
        "venue": venue_data(rental.stock.venue), "status": status, "overdue": status == RentalStatus.ISSUED and rental.due_at <= now,
        "quantity": rental.quantity, "issuedQuantity": rental.issued_quantity, "returnedQuantity": rental.returned_quantity,
        "damagedReturnedQuantity": rental.damaged_returned_quantity, "outstandingQuantity": actual,
        "startsAt": rental.starts_at.astimezone(zone).isoformat(), "dueAt": rental.due_at.astimezone(zone).isoformat(),
        "issuedAt": rental.issued_at, "returnedAt": rental.returned_at, "canCancel": status == RentalStatus.RESERVED,
        "reservation": rental.reservation.reference if rental.reservation_id else None,
        "enrolment": str(rental.enrolment.reference) if rental.enrolment_id else None,
        **({"customer": rental.customer.get_full_name() or "Verified customer", "assets": [
            {"code": link.asset.asset_code, "returned": link.returned_at is not None}
            for link in rental.rental_assets.all()]} if private else {}),
    }


def scope(user, roles):
    if not user.is_active or not user.email_verified_at:
        return set()
    return None if user.is_superuser else set(active_roles(user).filter(role__in=roles).values_list("venue_id", flat=True))


def restrict(rows, field, allowed):
    return rows if allowed is None else rows.filter(**{field + "__in": allowed})


@endpoint("GET")
@api
def catalogue(request, payload, reference=None):
    rows = public_stocks()
    start = due = None
    if reference:
        rows = rows.filter(item__reference=reference)
        first = rows.first()
        if first is None:
            return missing()
        if "startsAt" in request.GET or "dueAt" in request.GET:
            selected = rows.filter(venue__slug=query(request, "venue")).first()
            zone = ZoneInfo(selected.venue.time_zone) if selected else None
            start, due = window(request.GET, zone)
            if selected:
                rows = rows.filter(pk=selected.pk)
        return JsonResponse({"item": item_data(first.item), "venues": [stock_data(row, start=start, due=due) for row in rows]},
                            headers={"Cache-Control": "no-store"})
    items = EquipmentItem.objects.filter(pk__in=rows.values("item_id")).prefetch_related("sports")
    term, sport, category, venue = (query(request, key) for key in ("q", "sport", "category", "venue"))
    if term:
        items = items.filter(Q(name__icontains=term) | Q(description__icontains=term) | Q(brand_model__icontains=term))
    if sport:
        items = items.filter(sports__slug=sport, sports__is_published=True)
    if category:
        items = items.filter(category=category)
    if venue:
        items = items.filter(pk__in=rows.filter(venue__slug=venue).values("item_id"))
    return JsonResponse({
        "results": [item_data(item) for item in items.distinct()],
        "sports": list(Sport.objects.filter(is_published=True, equipment_items__venue_stocks__in=rows)
                       .order_by("name").values("slug", "name").distinct()),
        "categories": list(rows.order_by("item__category").values_list("item__category", flat=True).distinct()),
        "venues": [venue_data(row) for row in Venue.objects.filter(pk__in=rows.values("venue_id")).order_by("name")],
    })


@endpoint("GET", "POST", fields=("stock", "quantity", "startsAt", "dueAt", "reservation", "enrolment"), verified=True)
@api
def customer_rentals(request, payload):
    if not customer_eligible(request.user):
        return forbidden()
    if request.method == "GET":
        return JsonResponse({"results": [rental_data(row) for row in rentals().filter(customer=request.user)]})
    stock = VenueEquipmentStock.objects.filter(reference=uuid_value(payload.get("stock"), "stock")).first()
    if stock is None:
        return missing()
    start, due = (instant(payload.get(key), key, ZoneInfo(stock.venue.time_zone)) for key in ("startsAt", "dueAt"))
    reference = text_field(payload, "reservation", maximum=35, required=False)
    enrolment = payload.get("enrolment")
    rental, created = reserve_equipment(request.user, stock_id=stock.pk, quantity=number(payload, "quantity", high=25),
                                        starts_at=start, due_at=due, raw_key=idempotency_key(request, required=True),
                                        reservation_ref=reference, enrolment_ref=uuid_value(enrolment, "enrolment") if enrolment else None)
    return JsonResponse({"rental": rental_data(rental)}, status=201 if created else 200)


@endpoint("PATCH", fields=("reason",), verified=True)
@api
def customer_cancel(request, payload, reference):
    if not customer_eligible(request.user):
        return forbidden()
    rental = rentals().filter(reference=reference, customer=request.user).first()
    if rental is None:
        return missing()
    result, _ = cancel_rental(request.user, rental_id=rental.pk, reason=text_field(payload, "reason", maximum=200, required=False))
    return JsonResponse({"rental": rental_data(result)})


@endpoint("GET", verified=True)
@api
def commitments(request, payload):
    if not customer_eligible(request.user):
        return forbidden()
    now = timezone.now()
    venue = query(request, "venue")
    reservations = Reservation.objects.filter(customer=request.user, facility__venue__slug=venue,
                                             status=Reservation.Status.CONFIRMED, ends_at__gt=now).select_related("facility")
    enrolments = TrainingEnrolment.objects.filter(customer=request.user, status=TrainingEnrolment.Status.CONFIRMED,
                                                 session__batch__programme__venue__slug=venue, session__ends_at__gt=now,
                                                 session__status=TrainingSession.Status.SCHEDULED).select_related("session__batch__programme")
    return JsonResponse({
        "reservations": [{"reference": r.reference, "name": r.facility.name, "startsAt": r.starts_at, "endsAt": r.ends_at} for r in reservations],
        "enrolments": [{"reference": str(e.reference), "name": e.session.batch.programme.name,
                        "startsAt": e.session.starts_at, "endsAt": e.session.ends_at} for e in enrolments],
    })


DESK_ROLES = (Role.ADMIN, Role.RECEPTION)
ITEM_FIELDS = ("name", "category", "slug", "description", "brandModel", "trackingMode", "sports", "specifications", "hotspots",
               "image", "imageAlt", "status", "venue")


@endpoint("GET", verified=True)
@api
def workspace(request, payload):
    allowed = scope(request.user, DESK_ROLES)
    if allowed == set():
        coached = scope(request.user, (Role.COACH,))
        if not coached:
            return forbidden()
        sessions = TrainingSession.objects.filter(coaches__user=request.user, batch__programme__venue_id__in=coached,
                                                  status=TrainingSession.Status.SCHEDULED, ends_at__gt=timezone.now())
        related = Q(pk__in=[])
        for venue_id, sport_id in sessions.values_list("batch__programme__venue_id", "batch__programme__sport_id").distinct():
            related |= Q(venue_id=venue_id, item__sports=sport_id)
        return JsonResponse({"coach": True, "results": [
            {**stock_data(row), "item": item_data(row.item)} for row in public_stocks().filter(related).distinct()
        ]})
    inventory = restrict(VenueEquipmentStock.objects.select_related("item", "venue"), "venue_id", allowed)
    venue, term, status = (query(request, key) for key in ("venue", "q", "status"))
    if venue:
        inventory = inventory.filter(venue__slug=venue)
    if term:
        inventory = inventory.filter(Q(item__name__icontains=term) | Q(item__category__icontains=term))
    queue = rentals().filter(stock__in=inventory)
    if status == "expired":
        queue = queue.filter(Q(status="expired") | Q(status="reserved", due_at__lte=timezone.now()))
    elif status == "overdue":
        queue = queue.filter(status="issued", due_at__lte=timezone.now())
    elif status:
        queue = queue.filter(status=status).exclude(status="reserved", due_at__lte=timezone.now())
    admins = scope(request.user, (Role.ADMIN,))
    return JsonResponse({
        "results": [stock_data(row, private=True) for row in inventory],
        "rentals": [rental_data(row, private=True) for row in queue[:100]],
        "venues": [venue_data(row) for row in restrict(Venue.objects.all(), "pk", allowed)],
        "adminVenues": [venue_data(row) for row in restrict(Venue.objects.all(), "pk", admins)],
        "sports": list(Sport.objects.order_by("name").values("slug", "name")),
    })


def stock_for(request, reference, permission="desk"):
    stock = VenueEquipmentStock.objects.select_related("venue", "item").filter(reference=reference).first()
    if stock and permission in venue_permissions(request.user, stock.venue_id):
        return stock
    return None


@endpoint("GET", verified=True)
@api
def stock_detail(request, payload, reference):
    stock = stock_for(request, reference)
    if stock is None:
        return missing()
    admin = "admin" in venue_permissions(request.user, stock.venue_id)
    audit = stock.audit_events.select_related("actor", "rental", "asset", "maintenance")[:80] if admin else ()
    return JsonResponse({
        **stock_data(stock, private=True), "admin": admin,
        "assets": [{"code": row.asset_code, "status": row.operational_status, "condition": row.condition} for row in stock.assets.all()],
        "maintenance": [{"reference": str(row.reference), "status": row.status, "quantity": row.quantity,
                         "assetCode": row.asset.asset_code if row.asset_id else None, "reason": row.reason}
                        for row in stock.maintenance_cases.select_related("asset")[:60]],
        "audit": [{"kind": row.kind, "before": row.previous_state, "after": row.new_state, "reason": row.reason,
                   "quantityDelta": row.quantity_delta, "actor": row.actor.get_full_name() or "Account " + str(row.actor_id),
                   "rental": str(row.rental.reference) if row.rental_id else None, "assetCode": row.asset.asset_code if row.asset_id else None,
                   "at": row.recorded_at} for row in audit],
    })


def enum(payload, key, choices, default=None):
    value = payload.get(key, default)
    if value not in choices:
        invalid(key, "Choose a valid option.")
    return value


def codes(value):
    if not isinstance(value, list) or len(value) > 25 or any(not isinstance(entry, str) or not 1 <= len(entry.strip()) <= 48 for entry in value):
        invalid("assetCodes", "Select up to 25 valid asset codes.")
    return sorted(entry.strip().upper() for entry in value)


@endpoint("POST", fields=("assetCodes", "quantity", "damagedQuantity", "assetReturns", "condition", "notes", "reason", "expectedReturned"), verified=True)
@api
def rental_action(request, payload, reference, action):
    rental = rentals().filter(reference=reference).first()
    if rental is None or "desk" not in venue_permissions(request.user, rental.stock.venue_id):
        return missing()
    if action == "cancel":
        result, _ = cancel_rental(request.user, rental_id=rental.pk, reason=text_field(payload, "reason", maximum=200))
    elif action == "issue":
        result, _ = issue_equipment(request.user, rental_id=rental.pk, asset_codes=codes(payload.get("assetCodes", [])),
                                    raw_key=idempotency_key(request, required=True))
    else:
        returns = payload.get("assetReturns")
        if returns is not None:
            if not isinstance(returns, list) or not returns or len(returns) > 25 or any(
                not isinstance(entry, dict) or entry.keys() - {"assetCode", "condition", "notes"} for entry in returns
            ):
                invalid("assetReturns", "Enter the inspection for each returned asset.")
            returns = sorted([
                {"assetCode": text_field(row, "assetCode", maximum=48).upper(),
                 "condition": enum(row, "condition", EquipmentAsset.Condition.values),
                 "notes": text_field(row, "notes", maximum=400, required=False)} for row in returns
            ], key=lambda row: row["assetCode"])
        if rental.stock.item.tracking_mode == EquipmentItem.TrackingMode.INDIVIDUAL and not returns:
            invalid("assetReturns", "Select the returned assets.")
        result, _ = return_equipment(
            request.user, rental_id=rental.pk, returned_quantity=number(payload, "quantity", high=25) if "quantity" in payload else None,
            damaged_quantity=number(payload, "damagedQuantity", 0, 25) if "damagedQuantity" in payload else 0,
            condition=enum(payload, "condition", EquipmentAsset.Condition.values, EquipmentAsset.Condition.GOOD),
            inspection_notes=text_field(payload, "notes", maximum=400, required=False), asset_returns=returns,
            expected_returned=number(payload, "expectedReturned", 0, 25), raw_key=idempotency_key(request, required=True),
        )
    return JsonResponse({"rental": rental_data(result, private=True)})


@endpoint("POST", fields=("quantity", "assetCode", "condition", "notes", "reason", "fromDamaged"), verified=True)
@api
def inventory_action(request, payload, reference, action):
    stock = stock_for(request, reference, "desk" if action == "maintenance" else "admin")
    if stock is None:
        return missing()
    code = text_field(payload, "assetCode", maximum=48, required=False).upper()
    notes = text_field(payload, "notes", maximum=400, required=False)
    proof = request.session.get("identity_fresh_until")
    if action == "adjust":
        adjust_bulk_stock(request.user, stock_id=stock.pk, new_total=number(payload, "quantity", 0),
                          reason=text_field(payload, "reason", maximum=400), fresh_until=proof)
    elif action == "register":
        register_individual_asset(request.user, stock_id=stock.pk, asset_code=code, notes=notes, fresh_until=proof,
                                  condition=enum(payload, "condition", EquipmentAsset.Condition.values, EquipmentAsset.Condition.NEW))
    elif action == "retire":
        retire_asset(request.user, stock_id=stock.pk, asset_code=code, reason=text_field(payload, "reason", maximum=400), fresh_until=proof)
    else:
        case, warnings = open_maintenance(request.user, stock_id=stock.pk, asset_code=code,
                                          quantity=number(payload, "quantity") if "quantity" in payload else 1,
                                          reported_condition=enum(payload, "condition", EquipmentAsset.Condition.values),
                                          reason=text_field(payload, "reason", maximum=400), from_damaged=payload.get("fromDamaged", False))
        return JsonResponse({"reference": str(case.reference), "warnings": warnings}, status=201)
    return JsonResponse({"saved": True})


@endpoint("POST", fields=("condition", "notes"), verified=True)
@api
def clear_hold(request, payload, reference, case_reference):
    stock = stock_for(request, reference, "admin")
    case = stock.maintenance_cases.filter(reference=case_reference).first() if stock else None
    if case is None:
        return missing()
    clear_maintenance(request.user, case_id=case.pk, clearance_condition=enum(payload, "condition", EquipmentAsset.Condition.values),
                      clearance_notes=text_field(payload, "notes", maximum=400))
    return JsonResponse({"saved": True})


def entries(payload, field, properties):
    rows = payload.get(field, [])
    if not isinstance(rows, list) or len(rows) > 20 or any(not isinstance(row, dict) or row.keys() != properties for row in rows):
        invalid(field, "Enter up to twenty entries with the documented fields.")
    return rows


@endpoint("POST", "PATCH", fields=ITEM_FIELDS, verified=True)
@api
@equipment_write
def manage_item(request, payload, reference=None):
    current = lock_accounts(request.user.pk)[request.user.pk]
    if not constant_time_compare(current.get_session_auth_hash(), request.user.get_session_auth_hash()):
        return forbidden()
    allowed = scope(current, (Role.ADMIN,))
    if allowed == set():
        return forbidden()
    creating = request.method == "POST" and reference is None
    if not creating and (request.method != "PATCH" or reference is None):
        return missing()
    item = EquipmentItem() if creating else EquipmentItem.objects.select_for_update().filter(reference=reference).first()
    if not item:
        return missing()
    if creating:
        venue = restrict(Venue.objects.all(), "pk", allowed).filter(slug=text_field(payload, "venue", maximum=50)).first()
        if venue is None:
            return missing()
        item.tracking_mode = enum(payload, "trackingMode", EquipmentItem.TrackingMode.values)
        item.slug = text_field(payload, "slug", maximum=50)
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", item.slug):
            invalid("slug", "Use lowercase words separated by hyphens.")
    else:
        stocks = list(item.venue_stocks.select_for_update().order_by("pk").values_list("venue_id", flat=True))
        if allowed is not None and (not stocks or not set(stocks) <= allowed):
            return forbidden()
        if payload.keys() & {"trackingMode", "slug", "venue"}:
            invalid("item", "An existing item keeps its slug, tracking mode and venue stock relationships.")
    if item.status == Publication.ARCHIVED:
        invalid("status", "Archived items are read-only.")
    for key, attr, length in (("name", "name", 120), ("category", "category", 60), ("description", "description", 2000),
                              ("brandModel", "brand_model", 120), ("image", "image", 240), ("imageAlt", "image_alt", 220)):
        if key in payload or (creating and key in {"name", "category"}):
            setattr(item, attr, text_field(payload, key, maximum=length, required=key in {"name", "category"}))
    if "status" in payload:
        item.status = enum(payload, "status", Publication.values)
    if "specifications" in payload:
        item.specifications = [{"label": text_field(row, "label", maximum=60), "value": text_field(row, "value", maximum=120)}
                               for row in entries(payload, "specifications", {"label", "value"})]
    if "hotspots" in payload:
        item.hotspots = [{"label": text_field(row, "label", maximum=60), "detail": text_field(row, "detail", maximum=240),
                          "angle": number(row, "angle", 0, 359)} for row in entries(payload, "hotspots", {"label", "detail", "angle"})]
    sports = None
    if "sports" in payload:
        slugs = payload["sports"]
        if not isinstance(slugs, list) or len(slugs) > 24 or any(not isinstance(value, str) or len(value) > 50 for value in slugs):
            invalid("sports", "Select valid sport slugs.")
        sports = list(Sport.objects.filter(slug__in=slugs))
        if len(sports) != len(set(slugs)):
            invalid("sports", "Select existing sports.")
    try:
        item.full_clean(exclude=["sports"])
    except ValidationError as error:
        raise InvalidInput(error.message_dict) from error
    item.save()
    if sports is not None:
        item.sports.set(sports)
    if creating:
        stock = VenueEquipmentStock.objects.create(item=item, venue=venue)
        EquipmentAuditEvent.objects.create(stock=stock, kind=EquipmentAuditEvent.Kind.STOCK_ADJUSTMENT,
                                           actor=current, reason="Venue stock registered.")
    return JsonResponse({"item": item_data(item, private=True)}, status=201 if creating else 200)


@endpoint("POST", fields=("venue",), verified=True)
@api
@equipment_write
def add_venue_stock(request, payload, reference):
    current = lock_accounts(request.user.pk)[request.user.pk]
    if not constant_time_compare(current.get_session_auth_hash(), request.user.get_session_auth_hash()):
        return forbidden()
    allowed = scope(current, (Role.ADMIN,))
    venue = restrict(Venue.objects.all(), "pk", allowed).filter(slug=text_field(payload, "venue", maximum=50)).first()
    item = EquipmentItem.objects.select_for_update().filter(reference=reference).exclude(status=Publication.ARCHIVED).first()
    if not venue or not item:
        return missing()
    existing = set(item.venue_stocks.select_for_update().order_by("pk").values_list("venue_id", flat=True))
    if allowed is not None and (not existing or not existing <= allowed):
        return forbidden()
    stock, created = VenueEquipmentStock.objects.get_or_create(item=item, venue=venue)
    if created:
        EquipmentAuditEvent.objects.create(stock=stock, kind=EquipmentAuditEvent.Kind.STOCK_ADJUSTMENT,
                                           actor=current, reason="Venue stock registered.")
    return JsonResponse({"reference": str(stock.reference)}, status=201 if created else 200)
