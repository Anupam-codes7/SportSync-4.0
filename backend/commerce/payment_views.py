import re

from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from accounts.security import api_error, rate_limit
from accounts.views import InvalidInput, endpoint

from .models import MembershipPayment, PaymentReceipt
from .payments import record_payment, reject_payment, verify_payment, visible_orders
from .service import CommerceError
from .views import ORDER_REF_RE, _handle_commerce_error, _int_field, _read_idempotency_key, _str_field


PAY_REF_RE = re.compile(r"PAY-[0-9A-F]{30}")
RECORD_FIELDS = ("method", "amountMinor", "externalReference", "claimedPaidAt")


def _payload(payment, *, staff=False):
    result = {
        "reference": payment.reference, "orderReference": payment.order.reference, "method": payment.method,
        "status": payment.status, "currency": payment.currency, "amountMinor": payment.amount_minor,
        "createdAt": payment.created_at.isoformat(), "maskedExternalReference": payment.external_mask or None,
        "claimedPaidAt": payment.claimed_paid_at.isoformat() if payment.claimed_paid_at else None,
        "reviewedAt": payment.reviewed_at.isoformat() if payment.reviewed_at else None,
        "receivedAmountMinor": payment.received_amount_minor,
        "receivedAt": payment.received_at.isoformat() if payment.received_at else None,
        "outcomeReason": payment.outcome_reason or None,
    }
    if staff:
        result["maskedEvidenceReference"] = payment.evidence_mask or None
        result["recordedBy"] = {"id": payment.recorded_by_id, "name": payment.recorded_by.get_full_name()}
        result["venueSlug"] = (payment.order.originating_venue or payment.order.plan_venue).slug if (
            payment.order.originating_venue_id or payment.order.plan_venue_id
        ) else None
    return result


def _timestamp(payload, key, *, required=False):
    raw = _str_field(payload, key, required=required, max_len=50)
    if not raw:
        return None
    try:
        moment = parse_datetime(raw)
    except (ValueError, OverflowError):
        moment = None
    if moment is None or timezone.is_naive(moment):
        raise InvalidInput({key: ["Enter an ISO 8601 datetime with an explicit offset."]})
    return moment


def _mutation(request, action, callback, *, staff=False):
    retry = rate_limit(request, "financial_" + action, str(request.user.pk), account_limit=24, ip_limit=120)
    if retry:
        return api_error("rate_limited", "Try again later.", 429, retry_after=retry)
    try:
        payment, replayed = callback({
            "actor_id": request.user.pk, "session_version": request.user.session_version,
            "fresh_until": request.session.get("identity_fresh_until"), "idempotency_key": _read_idempotency_key(request),
        })
    except CommerceError as error:
        return _handle_commerce_error(error)
    response = JsonResponse({"payment": _payload(payment, staff=staff)},
                            status=201 if action == "record" and not replayed else 200)
    if replayed:
        response["Idempotent-Replay"] = "true"
    return response


def _list(request, *, staff, reference=None):
    retry = rate_limit(request, "financial_read", str(request.user.pk), account_limit=120, ip_limit=300)
    if retry:
        return api_error("rate_limited", "Try again later.", 429, retry_after=retry)
    try:
        orders = visible_orders(request.user, staff=staff)
    except CommerceError as error:
        return _handle_commerce_error(error)
    if reference is not None:
        orders = orders.filter(reference=reference)
        if not orders.exists():
            return api_error("order_not_found", "Order unavailable.", 404)
    qs = MembershipPayment.objects.select_related("order", "recorded_by", "order__originating_venue", "order__plan_venue").filter(order__in=orders)
    if staff and request.GET.get("reference"):
        term = request.GET["reference"].strip().upper()
        if PAY_REF_RE.fullmatch(term):
            qs = qs.filter(reference=term)
        elif ORDER_REF_RE.fullmatch(term):
            qs = qs.filter(order__reference=term)
        else:
            return JsonResponse({"payments": [], "nextOffset": None})
    requested = request.GET.get("status") if staff else None
    if requested:
        if requested not in MembershipPayment.Status.values:
            raise InvalidInput({"status": ["Choose a valid payment status."]})
        qs = qs.filter(status=requested)
    limit, offset = request.GET.get("limit", "25"), request.GET.get("offset", "0")
    if not re.fullmatch(r"[0-9]{1,2}", limit) or not 1 <= int(limit) <= 50:
        raise InvalidInput({"limit": ["Enter an integer from 1 to 50."]})
    if not re.fullmatch(r"[0-9]{1,6}", offset):
        raise InvalidInput({"offset": ["Enter an integer from 0 to 999999."]})
    start, size = int(offset), int(limit)
    rows = qs.order_by("-created_at", "-pk")[start:start + size + 1]
    payments = list(rows)
    return JsonResponse({"payments": [_payload(payment, staff=staff) for payment in payments[:size]],
                         "nextOffset": start + size if len(payments) > size else None})


def _record(request, payload, reference, *, staff):
    if not ORDER_REF_RE.fullmatch(reference):
        return api_error("order_not_found", "Order unavailable.", 404)
    return _mutation(request, "record", lambda proof: record_payment(
        order_reference=reference, staff=staff, method=_str_field(payload, "method", required=True, max_len=24),
        amount_minor=_int_field(payload, "amountMinor", required=True),
        external_reference=_str_field(payload, "externalReference", max_len=80),
        claimed_paid_at=_timestamp(payload, "claimedPaidAt"), **proof,
    ), staff=staff)


@endpoint("GET", "POST", fields=RECORD_FIELDS, verified=True)
def customer_payments(request, payload, reference):
    if request.method == "GET":
        return _list(request, staff=False, reference=reference)
    return _record(request, payload, reference, staff=False)


@endpoint("GET", verified=True)
def staff_payments(request, payload):
    return _list(request, staff=True)


@endpoint("GET", "POST", fields=RECORD_FIELDS, verified=True)
def staff_record_payment(request, payload, reference):
    if request.method == "GET":
        return _list(request, staff=True, reference=reference)
    return _record(request, payload, reference, staff=True)


@endpoint("POST", fields=("receivedAmountMinor", "receivedAt", "evidenceReference"), verified=True)
def staff_verify_payment(request, payload, reference):
    if not PAY_REF_RE.fullmatch(reference):
        return api_error("payment_not_found", "Payment unavailable.", 404)
    return _mutation(request, "verify", lambda proof: verify_payment(
        payment_reference=reference, received_amount_minor=_int_field(payload, "receivedAmountMinor", required=True),
        received_at=_timestamp(payload, "receivedAt", required=True),
        evidence_reference=_str_field(payload, "evidenceReference", max_len=80, required=True), **proof,
    ), staff=True)


@endpoint("POST", fields=("reason", "confirmedInvalid"), verified=True)
def staff_reject_payment(request, payload, reference):
    if not PAY_REF_RE.fullmatch(reference):
        return api_error("payment_not_found", "Payment unavailable.", 404)
    return _mutation(request, "reject", lambda proof: reject_payment(
        payment_reference=reference, reason=_str_field(payload, "reason", max_len=40, required=True),
        confirmed_invalid=payload.get("confirmedInvalid"), **proof,
    ), staff=True)


def _documents(request, reference, *, staff):
    retry = rate_limit(request, "financial_documents", str(request.user.pk), account_limit=90, ip_limit=240)
    if retry:
        return api_error("rate_limited", "Try again later.", 429, retry_after=retry)
    try:
        orders = visible_orders(request.user, staff=staff).filter(reference=reference)
    except CommerceError as error:
        return _handle_commerce_error(error)
    receipt = PaymentReceipt.objects.select_related("invoice").filter(invoice__order__in=orders).first()
    if receipt is None:
        return api_error("receipt_not_found", "Financial documents are unavailable.", 404)
    return JsonResponse({"invoice": {"reference": receipt.invoice.reference, "issuedAt": receipt.invoice.issued_at.isoformat()},
                         "receipt": {"reference": receipt.reference, "issuedAt": receipt.issued_at.isoformat()},
                         "snapshot": receipt.invoice.snapshot})


@endpoint("GET", verified=True)
def customer_receipt(request, payload, reference):
    return _documents(request, reference, staff=False)


@endpoint("GET", verified=True)
def staff_receipt(request, payload, reference):
    return _documents(request, reference, staff=True)
