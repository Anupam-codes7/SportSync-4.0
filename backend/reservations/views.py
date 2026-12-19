import re
from datetime import UTC, datetime

from django.http import JsonResponse
from django.utils.timezone import now

from accounts.security import api_error
from accounts.views import InvalidInput, endpoint, text_field, throttled

from .models import Reservation
from .service import ReservationError, cancel_reservation, create_reservation, customer_eligible, reservation_payload


def customer_error(request):
    if not customer_eligible(request.user):
        return api_error("customer_required", "A verified customer account is required.", 403)
    return None


def idempotency_key(request, *, required):
    key = request.headers.get("Idempotency-Key")
    if key is None and not required:
        return None
    if not key or not re.fullmatch(r"[A-Za-z0-9._~-]{8,128}", key):
        raise InvalidInput({"idempotencyKey": ["Send an Idempotency-Key header of 8–128 URL-safe characters."]})
    return key


def slug_field(payload, name):
    value = text_field(payload, name, maximum=50)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise InvalidInput({name: ["Enter a valid resource slug."]})
    return value.lower()


def utc_start(payload):
    value = text_field(payload, "startsAt", maximum=32)
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:Z|\+00:00)", value):
            raise ValueError
        return datetime.fromisoformat(value).astimezone(UTC)
    except ValueError:
        raise InvalidInput({"startsAt": ["Provide a UTC timestamp with seconds and Z or +00:00."]}) from None


def reservation_not_found():
    return api_error("reservation_not_found", "Reservation unavailable.", 404)


def operation_response(operation, *args, status):
    try:
        data, replayed = operation(*args)
    except ReservationError as error:
        return api_error(error.code, str(error), error.status, retry_after=1 if error.code == "reservation_busy" else None)
    response = JsonResponse(data, status=200 if replayed else status)
    if replayed:
        response["Idempotent-Replay"] = "true"
    return response


@endpoint("GET", "POST", verified=True, fields=("venueSlug", "facilitySlug", "startsAt"))
def reservations(request, payload):
    denied = customer_error(request)
    if denied:
        return denied
    if request.method == "GET":
        return history(request)
    limited = throttled(request, "reservation_create", str(request.user.pk), account_limit=24)
    if limited:
        return limited
    key = idempotency_key(request, required=True)
    venue = slug_field(payload, "venueSlug")
    facility = slug_field(payload, "facilitySlug")
    return operation_response(create_reservation, request.user, venue, facility, utc_start(payload), key, status=201)


def history(request):
    status = request.GET.get("status", "")
    if status and status not in Reservation.Status.values:
        raise InvalidInput({"status": ["Use confirmed or cancelled."]})
    period = request.GET.get("period", "")
    if period not in ("", "upcoming", "past"):
        raise InvalidInput({"period": ["Use upcoming or past."]})
    try:
        limit = int(request.GET.get("limit", 24))
        offset = int(request.GET.get("offset", 0))
        if not 1 <= limit <= 50 or not 0 <= offset <= 100_000:
            raise ValueError
    except ValueError:
        raise InvalidInput({"pagination": ["Use limit 1–50 and offset 0–100000."]}) from None
    items = Reservation.objects.filter(customer=request.user).order_by("-starts_at", "-pk")
    if status:
        items = items.filter(status=status)
    if period == "upcoming":
        items = items.filter(status=Reservation.Status.CONFIRMED, ends_at__gt=now()).order_by("starts_at", "pk")
    elif period == "past":
        items = items.filter(status=Reservation.Status.CONFIRMED, ends_at__lte=now())
    total = items.count()
    return JsonResponse({
        "reservations": [reservation_payload(item) for item in items[offset:offset + limit]],
        "count": total, "nextOffset": offset + limit if offset + limit < total and offset + limit <= 100_000 else None,
        "previousOffset": max(0, offset - limit) if offset else None,
    })


@endpoint("GET", verified=True)
def detail(request, payload, reference):
    denied = customer_error(request)
    if denied:
        return denied
    if not re.fullmatch(r"SS-[0-9A-F]{32}", reference):
        return reservation_not_found()
    reservation = Reservation.objects.filter(customer=request.user, reference=reference).first()
    return JsonResponse(reservation_payload(reservation)) if reservation else reservation_not_found()


@endpoint("POST", verified=True, fields=("reason",))
def cancel(request, payload, reference):
    denied = customer_error(request)
    if denied:
        return denied
    if not re.fullmatch(r"SS-[0-9A-F]{32}", reference):
        return reservation_not_found()
    limited = throttled(request, "reservation_cancel", str(request.user.pk), account_limit=24)
    if limited:
        return limited
    key = idempotency_key(request, required=False)
    reason = text_field(payload, "reason", maximum=200, required=False)
    return operation_response(cancel_reservation, request.user, reference, reason, key, status=200)
