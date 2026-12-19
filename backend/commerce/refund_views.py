import re
import time

from django.db.models import Exists, OuterRef
from django.http import JsonResponse

from accounts.security import api_error, rate_limit
from accounts.views import InvalidInput, endpoint

from .models import AdjustmentDocument, FinancialAuditEvent, MembershipPayment, ReconciliationCase, RefundCase
from .payment_views import _timestamp
from .payments import _authorized, visible_orders
from .refunds import MEMBERSHIP_REASONS, eligible_sources, open_received_case, open_refund, reconcile, refund_action
from .service import CommerceError
from .views import _handle_commerce_error, _read_idempotency_key, _str_field


ACTION_FIELDS = {
    "approve": {"eligibilityReference", "evidenceType", "confirmedEligible"},
    "reject": {"eligibilityReference"}, "withdraw": {"confirmedNoReturn", "reviewReference"}, "start": set(),
    "record": {"method", "amountMinor", "returnedAt", "returnReference", "destinationKind", "destinationReference"},
    "verify": {"evidenceReference", "reviewReference", "confirmedDestination", "confirmedReturn"},
    "resolve_evidence": {"evidenceReference", "reviewReference", "confirmedDestination", "confirmedReturn"},
    "invalidate": {"evidenceReference", "reviewReference", "confirmedNoReturn"}, "finalize": set(),
}
ALL_FIELDS = tuple(set().union(*ACTION_FIELDS.values()))


def _stamp(value):
    return value.isoformat() if value is not None else None


def _actor(request):
    return {"actor_id": request.user.pk, "session_version": request.user.session_version,
            "fresh_until": request.session.get("identity_fresh_until"), "idempotency_key": _read_idempotency_key(request)}


def _rate(request):
    retry = rate_limit(request, "commerce.refunds.write", str(request.user.pk), account_limit=40, ip_limit=140)
    if retry:
        return api_error("rate_limited", "Too many financial requests. Try again later.", 429, retry_after=retry)
    return None


def _order(request, reference, staff):
    order = visible_orders(request.user, staff=staff).filter(reference=reference).first()
    if order is None:
        raise CommerceError("order_not_found", "Order unavailable.", 404)
    return order


def _refunds(request, staff):
    return RefundCase.objects.filter(payment__order__in=visible_orders(request.user, staff=staff)).select_related("payment__order")


def _refund_item(refund, request, *, staff, detail=False):
    order = refund.payment.order
    evidence = list(refund.evidence.order_by("pk"))
    verified = next((row for row in evidence if row.status == "verified"), None)
    review = staff and _authorized(request.user, order, staff=True, review=True)
    adjustment = getattr(refund, "adjustment", None)
    own = request.user.pk == order.customer_id
    started_by = list(refund.events.filter(action="payout_started").values_list("actor_id", flat=True))
    result = {
        "reference": refund.reference, "orderReference": order.reference, "paymentReference": refund.payment.reference,
        "decision": refund.status, "reason": refund.reason, "requestedAt": _stamp(refund.requested_at),
        "decidedAt": _stamp(refund.decided_at), "approvedAmountMinor": refund.approved_amount_minor,
        "returnedAmountMinor": verified.amount_minor if verified else 0, "returnedAt": _stamp(verified.returned_at) if verified else None,
        "resolutionPending": bool(verified and not refund.finalized_at), "finalizedAt": _stamp(refund.finalized_at),
        "adjustmentReference": adjustment.reference if adjustment else None,
        "canWithdraw": own and not evidence and not started_by and refund.status in ("requested", "approved"),
        "payoutStarted": bool(started_by or evidence),
        "underReconciliation": any(hasattr(row, "exception") and row.exception.status != "resolved" for row in evidence),
    }
    if staff:
        result.update(venue=(order.originating_venue or order.plan_venue).slug if order.originating_venue_id or order.plan_venue_id else None,
                      eligibilityType=MEMBERSHIP_REASONS.get(refund.reason, "settlement_record"),
                      expectedAmountMinor=refund.payment.received_amount_minor,
                      canDecide=review and request.user.pk not in (order.customer_id, refund.requested_by_id) and refund.status == "requested",
                      canStart=not own and refund.status == "approved" and not refund.finalized_at and not started_by,
                      canRecord=bool(refund.approved_amount_minor) and not own,
                      canRelease=review and not own and request.user.pk != refund.requested_by_id and refund.status == "approved" and
                      bool(evidence or started_by) and request.user.pk not in started_by and
                      all(row.status == "invalid" and row.recorded_by_id != request.user.pk for row in evidence),
                      canFinalize=bool(review and not own and verified and verified.recorded_by_id != request.user.pk and not refund.finalized_at),
                      canAudit=bool(review))
        if detail:
            result["maskedSupport"] = refund.support_mask
            result["evidence"] = [{"reference": row.reference, "method": row.method, "amountMinor": row.amount_minor,
                                   "returnedAt": _stamp(row.returned_at), "status": row.status, "maskedReference": row.movement_mask,
                                   "maskedDestination": row.destination_mask, "destinationKind": row.destination_kind,
                                   "recordedBy": row.recorded_by.get_full_name() or f"Account {row.recorded_by_id}",
                                   "canReview": review and not own and row.status == "recorded" and row.recorded_by_id != request.user.pk,
                                   "canResolve": review and not own and row.status == "disputed" and row.reserved_movement is not None
                                   and row.amount_minor == refund.approved_amount_minor and refund.status == "approved" and not refund.finalized_at
                                   and request.user.pk != row.recorded_by_id}
                                  for row in evidence]
    return result


def _recon_item(case, request):
    return {"reference": case.reference, "orderReference": case.order.reference, "kind": case.kind, "status": case.status,
            "openedAt": _stamp(case.opened_at), "resolvedAt": _stamp(case.resolved_at), "outcome": case.outcome,
            "paymentReference": case.payment.reference if case.payment_id else None,
            "refundReference": case.evidence.refund.reference if case.evidence_id else None,
            "reason": case.payment.outcome_reason if case.payment_id else None, "maskedReference": case.evidence_mask,
            "confirmedReceivedMinor": case.payment.received_amount_minor if case.payment_id else None,
            "canReview": _authorized(request.user, case.order, staff=True, review=True)
            and request.user.pk not in (case.opened_by_id, case.order.customer_id) and case.status != "resolved"}


@endpoint("GET", "POST", fields=("paymentReference", "reason", "supportReference"), verified=True)
def customer_order_refunds(request, payload, reference):
    return _order_refunds(request, payload, reference, staff=False)


@endpoint("GET", "POST", fields=("paymentReference", "reason", "supportReference"), verified=True)
def staff_order_refunds(request, payload, reference):
    return _order_refunds(request, payload, reference, staff=True)


def _order_refunds(request, payload, reference, *, staff):
    try:
        order = _order(request, reference, staff)
        if request.method == "POST":
            limited = _rate(request)
            if limited:
                return limited
            refund = open_refund(order_reference=reference, staff=staff, **_actor(request),
                                 payment_reference=_str_field(payload, "paymentReference", required=True, max_len=35),
                                 reason=_str_field(payload, "reason", required=True, max_len=24),
                                 support_reference=_str_field(payload, "supportReference", required=True, max_len=80))
            return JsonResponse({"refund": _refund_item(refund, request, staff=staff, detail=True)}, status=201)
        cases = _refunds(request, staff).filter(payment__order=order).order_by("-requested_at", "-pk")[:50]
        return JsonResponse({"refunds": [_refund_item(row, request, staff=staff) for row in cases],
                             "eligibleSources": list(eligible_sources(order)) if order.terms_snapshot.get("isSynthetic") else []})
    except CommerceError as error:
        return _handle_commerce_error(error)


def _refund_detail(request, payload, reference, *, staff, action=None):
    try:
        refund = _refunds(request, staff).filter(reference=reference).first()
        if not refund:
            raise CommerceError("refund_not_found", "Refund unavailable.", 404)
        if action:
            if action not in ACTION_FIELDS or (not staff and action != "withdraw"):
                return api_error("action_not_found", "Action unavailable.", 404)
            if payload.keys() - ACTION_FIELDS[action] or (not staff and payload):
                raise InvalidInput({"action": ["Send only the fields for this action."]})
            limited = _rate(request)
            if limited:
                return limited
            if action == "record":
                payload["returnedAt"] = _timestamp(payload, "returnedAt", required=True)
            arguments = dict(reference=reference, staff=staff, **_actor(request))
            refund = refund_action(action=action, data=payload, **arguments)
            if action in ("verify", "resolve_evidence") and refund.evidence.filter(status="verified").exists() and not refund.finalized_at:
                try:
                    refund = refund_action(action="finalize", data={}, **arguments)
                except CommerceError:
                    # The verification committed separately. An authorized reviewer can retry finalization.
                    refund.refresh_from_db()
        return JsonResponse({"refund": _refund_item(refund, request, staff=staff, detail=True)})
    except CommerceError as error:
        return _handle_commerce_error(error)


@endpoint("POST", verified=True)
def customer_refund_withdraw(request, payload, reference):
    return _refund_detail(request, payload, reference, staff=False, action="withdraw")


@endpoint("GET", verified=True)
def staff_refund_detail(request, payload, reference):
    return _refund_detail(request, payload, reference, staff=True)


@endpoint("POST", fields=ALL_FIELDS, verified=True)
def staff_refund_action(request, payload, reference, action):
    return _refund_detail(request, payload, reference, staff=True, action=action)


def _window(request):
    raw = request.GET.get("offset", "0")
    if not re.fullmatch(r"[0-9]{1,6}", raw):
        raise InvalidInput({"offset": ["Enter a supported page offset."]})
    return int(raw)


@endpoint("GET", verified=True)
def staff_refunds(request, payload):
    try:
        qs = _refunds(request, True)
        status = request.GET.get("status")
        if status:
            if status == "resolution_pending":
                qs = qs.filter(evidence__status="verified", finalized_at__isnull=True)
            elif status in RefundCase.Status.values:
                qs = qs.filter(status=status)
            else:
                raise InvalidInput({"status": ["Choose a supported status."]})
        reference = request.GET.get("reference", "").strip().upper()
        if reference:
            from django.db.models import Q

            qs = qs.filter(Q(reference=reference) | Q(payment__order__reference=reference))
        offset = _window(request)
        rows = list(qs.order_by("-requested_at", "-pk")[offset:offset + 26])
        return JsonResponse({"refunds": [_refund_item(row, request, staff=True) for row in rows[:25]],
                             "nextOffset": offset + 25 if len(rows) > 25 else None})
    except CommerceError as error:
        return _handle_commerce_error(error)


@endpoint("GET", "POST", fields=("paymentReference",), verified=True)
def staff_reconciliations(request, payload):
    try:
        if request.method == "POST":
            limited = _rate(request)
            if limited:
                return limited
            case = open_received_case(payment_reference=_str_field(payload, "paymentReference", required=True, max_len=35), **_actor(request))
            return JsonResponse({"case": _recon_item(case, request)}, status=201)
        orders = visible_orders(request.user, staff=True)
        qs = ReconciliationCase.objects.filter(order__in=orders).select_related("order", "payment", "evidence__refund")
        status = request.GET.get("status")
        if status:
            if status not in ReconciliationCase.Status.values:
                raise InvalidInput({"status": ["Choose a supported status."]})
            qs = qs.filter(status=status)
        reference = request.GET.get("reference", "").strip().upper()
        if reference:
            from django.db.models import Q

            qs = qs.filter(Q(reference=reference) | Q(order__reference=reference) | Q(payment__reference=reference))
        offset = _window(request)
        rows = list(qs.order_by("-opened_at", "-pk")[offset:offset + 26])
        existing = ReconciliationCase.objects.filter(payment=OuterRef("pk"), kind="received_funds")
        legacy = MembershipPayment.objects.filter(order__in=orders, status="unreconciled").filter(~Exists(existing))
        return JsonResponse({"cases": [_recon_item(row, request) for row in rows[:25]],
                             "nextOffset": offset + 25 if len(rows) > 25 else None,
                             "untrackedPayments": list(legacy.order_by("-pk").values_list("reference", flat=True)[:25])})
    except CommerceError as error:
        return _handle_commerce_error(error)


@endpoint("GET", "POST", fields=("action", "proofReference", "confirmed"), verified=True)
def staff_reconciliation_detail(request, payload, reference):
    try:
        case = ReconciliationCase.objects.filter(order__in=visible_orders(request.user, staff=True), reference=reference).first()
        if not case:
            raise CommerceError("reconciliation_not_found", "Reconciliation case unavailable.", 404)
        if request.method == "POST":
            limited = _rate(request)
            if limited:
                return limited
            action = _str_field(payload, "action", required=True, max_len=24)
            if action not in ("start", "escalate", "confirm_duplicate", "confirm_duplicate_return"):
                raise InvalidInput({"action": ["Choose a supported reconciliation decision."]})
            case = reconcile(reference=reference, action=action, proof_reference=payload.get("proofReference", ""),
                             confirmed=payload.get("confirmed", False), **_actor(request))
        return JsonResponse({"case": _recon_item(case, request)})
    except CommerceError as error:
        return _handle_commerce_error(error)


@endpoint("GET", verified=True)
def order_financial_audit(request, payload, reference):
    try:
        order = _order(request, reference, True)
        if not _authorized(request.user, order, staff=True, review=True):
            raise CommerceError("order_not_found", "Order unavailable.", 404)
        fresh = request.session.get("identity_fresh_until", 0)
        if type(fresh) not in (int, float) or time.time() >= fresh:
            return api_error("fresh_authentication_required", "Confirm your password again to read the financial audit.", 403)
        from .models import FinancialCaseEvent
        from django.db.models import Q

        offset = _window(request)
        limit = offset + 26
        cases = FinancialCaseEvent.objects.filter(Q(refund__payment__order=order) | Q(reconciliation__order=order)).select_related("actor", "refund", "reconciliation")
        entries = [{"action": row.action, "at": row.recorded_at.isoformat(), "actor": row.actor.get_full_name(),
                    "reference": (row.refund or row.reconciliation).reference,
                    "detail": {key: value for key, value in row.detail.items() if not key.lower().endswith("digest")}}
                   for row in cases.order_by("-recorded_at", "-pk")[:limit]]
        entries.extend({"action": row.action, "at": row.timestamp.isoformat(), "actor": row.actor.get_full_name(),
                        "reference": row.payment.reference, "detail": {"reason": row.reason, "status": row.resulting_state}}
                       for row in FinancialAuditEvent.objects.filter(payment__order=order).select_related("actor", "payment").order_by("-timestamp", "-pk")[:limit])
        entries.sort(key=lambda entry: entry["at"], reverse=True)
        return JsonResponse({"events": entries[offset:offset + 25], "nextOffset": offset + 25 if len(entries) > offset + 25 else None})
    except CommerceError as error:
        return _handle_commerce_error(error)


def _adjustment(request, reference, staff):
    try:
        doc = AdjustmentDocument.objects.filter(reference=reference, refund__in=_refunds(request, staff), snapshot__synthetic=True).first()
        if not doc:
            raise CommerceError("adjustment_not_found", "Adjustment unavailable.", 404)
        return JsonResponse({"reference": doc.reference, "issuedAt": doc.issued_at.isoformat(), "snapshot": doc.snapshot})
    except CommerceError as error:
        return _handle_commerce_error(error)


@endpoint("GET", verified=True)
def customer_adjustment(request, payload, reference):
    return _adjustment(request, reference, False)


@endpoint("GET", verified=True)
def staff_adjustment(request, payload, reference):
    return _adjustment(request, reference, True)
