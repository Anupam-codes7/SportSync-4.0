import json
import logging

from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Sum
from django.utils import timezone

from config.mysql_transactions import TRANSIENT_LOCK_ERRORS
from memberships.models import AthletePass, Subscription
from memberships.subscription_service import terminate_refunded_subscription_in_tx

from .models import (
    AdjustmentDocument, FinancialCaseEvent, MembershipInvoice, MembershipOrder, MembershipPayment,
    ReconciliationCase, RefundCase, RefundEvidence,
)
from .payments import KEY_PATTERN, _amount, _financial_lock, _financial_reference, _lock_order, _moment, _reference, _write_financial
from .service import CommerceError, committed_commerce_op, digest


logger = logging.getLogger(__name__)
MEMBERSHIP_REASONS = {RefundCase.Reason.PURCHASE: "order_correction", RefundCase.Reason.SERVICE: "service_delivery"}
ADJUSTMENT_NOTICE = "DEMONSTRATION DOCUMENT — NOT A STATUTORY CREDIT NOTE"
RETURN_NOTICE = "DEMONSTRATION DOCUMENT — SYNTHETIC RETURN ACKNOWLEDGMENT"


def _conflict(code, message):
    return CommerceError(code, message, 409)


def _history(case, actor, action, detail=None, *, key=None, payload=None):
    subject = {"refund": case} if isinstance(case, RefundCase) else {"reconciliation": case}
    _write_financial(FinancialCaseEvent(**subject, actor=actor, action=action, detail=detail or {}, key_digest=key,
                                        payload_digest=payload or ""))


def _idempotency(actor, action, key, payload):
    if not isinstance(key, str) or not KEY_PATTERN.fullmatch(key):
        raise CommerceError("idempotency_key_required", "Send an Idempotency-Key with 8 to 128 URL-safe characters.")
    hashed = digest(key)
    canonical = digest(json.dumps(payload, sort_keys=True, default=str))
    event = FinancialCaseEvent.objects.filter(actor=actor, action=action, key_digest=hashed).first()
    if event and event.payload_digest != canonical:
        raise _conflict("idempotency_conflict", "This key was already used with different details.")
    return event, {"key": hashed, "payload": canonical}


def _reconciliation(order, actor, *, kind, key, payment=None, evidence=None, mask=""):
    existing = ReconciliationCase.objects.filter(dedupe_digest=key).first()
    if existing:
        return existing
    case = ReconciliationCase(reference=_reference("REC-"), order=order, opened_by=actor, kind=kind,
                              dedupe_digest=key, payment=payment, evidence=evidence, evidence_mask=mask)
    _write_financial(case)
    _history(case, actor, "case_opened", {"kind": case.kind})
    return case


def capture_duplicate_claim(order, actor, reference_digest, mask):
    return _reconciliation(order, actor, kind=ReconciliationCase.Kind.DUPLICATE, mask=mask,
                           key=digest(f"duplicate:{order.pk}:{reference_digest}"))


def capture_received_funds(payment, actor):
    return _reconciliation(payment.order, actor, kind=ReconciliationCase.Kind.FUNDS, payment=payment,
                           mask=payment.evidence_mask, key=digest(f"received:{payment.pk}"))


def _return_exception(evidence, actor):
    payment = evidence.refund.payment
    return _reconciliation(payment.order, actor, kind=ReconciliationCase.Kind.RETURN, payment=payment,
                           evidence=evidence, mask=evidence.movement_mask, key=digest(f"return:{evidence.pk}"))


def eligible_amount(payment, reason):
    """Return the policy ceiling from immutable, independently confirmed source facts."""
    order = payment.order
    if reason in MEMBERSHIP_REASONS:
        if (payment.status == MembershipPayment.Status.VERIFIED and order.status == MembershipOrder.Status.PAID
                and payment.received_amount_minor == order.total_amount_minor
                and MembershipInvoice.objects.filter(payment=payment, order=order).exists()):
            return payment.received_amount_minor
        return 0
    if (payment.status != MembershipPayment.Status.UNRECONCILED or not payment.evidence_digest
            or not payment.received_amount_minor):
        return 0
    received = payment.received_amount_minor
    matches = {
        RefundCase.Reason.DUPLICATE: payment.outcome_reason == "order_already_paid" and MembershipPayment.objects.filter(
            order=order, status=MembershipPayment.Status.VERIFIED,
        ).exclude(pk=payment.pk).exists(),
        RefundCase.Reason.ACTIVATION: payment.outcome_reason == "activation_rolled_back",
        RefundCase.Reason.OVER: payment.outcome_reason == "amount_mismatch" and received > order.total_amount_minor,
        RefundCase.Reason.UNDER: payment.outcome_reason == "amount_mismatch" and received < order.total_amount_minor,
        RefundCase.Reason.LATE: order.effective_status() == MembershipOrder.Status.EXPIRED and payment.received_at >= order.expires_at,
        RefundCase.Reason.TERMINAL: payment.outcome_reason in {"order_cancelled", "order_expired"},
    }
    return received if matches.get(reason) else 0


def eligible_sources(order):
    for payment in order.payments.filter(status__in=["verified", "unreconciled"]):
        if payment.refunds.filter(active_source=payment.pk).exists() or payment.refunds.filter(evidence__status="verified").exists():
            continue
        reasons = [reason for reason in RefundCase.Reason.values if eligible_amount(payment, reason)]
        if reasons:
            yield {"paymentReference": payment.reference, "reasons": reasons}


def _locked_order(order_id, actor_id, session_version, fresh_until, *, staff, reviewer=False):
    meta = MembershipOrder.objects.only("customer_id").get(pk=order_id)
    return _lock_order(meta, actor_id, session_version, fresh_until, staff=staff, review=reviewer, require_fresh=staff)


def _lock_refund(reference, *, actor_id, session_version, fresh_until, staff, reviewer):
    meta = RefundCase.objects.filter(reference=reference).values("pk", "payment_id", "payment__order_id").first()
    if not meta:
        raise CommerceError("refund_not_found", "Refund unavailable.", 404)
    order, actor, _ = _locked_order(meta["payment__order_id"], actor_id, session_version, fresh_until, staff=staff, reviewer=reviewer)
    payment = MembershipPayment.objects.select_for_update().get(pk=meta["payment_id"], order=order)
    refund = RefundCase.objects.select_for_update().get(pk=meta["pk"], payment=payment)
    refund.payment = payment
    payment.order = order
    return refund, order, actor


@committed_commerce_op
def open_refund(*, order_reference, payment_reference, reason, support_reference, actor_id, session_version,
                fresh_until, staff, idempotency_key):
    meta = MembershipPayment.objects.filter(reference=payment_reference, order__reference=order_reference).values("pk", "order_id").first()
    if not meta:
        raise CommerceError("payment_not_found", "Source payment unavailable.", 404)
    order, actor, _ = _locked_order(meta["order_id"], actor_id, session_version, fresh_until, staff=staff)
    payment = MembershipPayment.objects.select_for_update().get(pk=meta["pk"], order=order)
    support, mask = _financial_reference(support_reference, category="refund-support")
    replay, idem = _idempotency(actor, "refund_requested", idempotency_key, [payment_reference, reason, support])
    if replay:
        return replay.refund
    if not eligible_amount(payment, reason):
        raise _conflict("refund_ineligible", "The original payment does not support this reason.")
    if payment.refunds.filter(active_source=payment.pk).exists() or payment.refunds.filter(evidence__status="verified").exists():
        raise _conflict("refund_already_open", "This payment already has an open or returned refund.")
    refund = RefundCase(reference=_reference("RFN-"), payment=payment, requested_by=actor, reason=reason,
                        support_digest=support, support_mask=mask)
    _write_financial(refund)
    _history(refund, actor, "refund_requested", {"reason": reason, "status": refund.status}, **idem)
    if payment.status == MembershipPayment.Status.UNRECONCILED:
        capture_received_funds(payment, actor)
    return refund


def _independent(actor, *identities):
    if actor.pk in identities:
        raise CommerceError("independent_reviewer_required", "A separate authorized reviewer is required.", 403)


def _amounts(payment, exclude=None):
    verified = RefundEvidence.objects.filter(refund__payment=payment, status="verified").aggregate(total=Sum("amount_minor"))["total"] or 0
    reservations = (RefundCase.objects.filter(payment=payment, status="approved").exclude(evidence__status="verified")
                    .exclude(pk=exclude).aggregate(total=Sum("approved_amount_minor"))["total"] or 0)
    return verified, reservations


def _has_dispute(payment, excluding_evidence=None):
    qs = ReconciliationCase.objects.filter(payment=payment, kind=ReconciliationCase.Kind.RETURN).exclude(status="resolved")
    return qs.exclude(evidence_id=excluding_evidence).exists() if excluding_evidence is not None else qs.exists()


def _decide(refund, order, actor, action, data):
    _independent(actor, refund.requested_by_id, order.customer_id)
    if refund.status != RefundCase.Status.REQUESTED:
        raise _conflict("refund_already_decided", "The refund request already has a decision.")
    evidence, mask = _financial_reference(data.get("eligibilityReference"), category="refund-eligibility")
    amount = eligible_amount(refund.payment, refund.reason)
    expected = MEMBERSHIP_REASONS.get(refund.reason, "settlement_record")
    approved = action == "approve"
    if approved and (not amount or data.get("evidenceType") != expected or data.get("confirmedEligible") is not True):
        raise _conflict("refund_ineligible", "Confirm the required case-specific eligibility evidence.")
    if approved:
        verified, reserved = _amounts(refund.payment)
        if _has_dispute(refund.payment) or verified + reserved + amount > amount:
            raise _conflict("refund_amount_reserved", "The source amount is reserved, returned, or disputed.")
    refund.decided_by = actor
    refund.decided_at = timezone.now()
    refund.status = RefundCase.Status.APPROVED if approved else RefundCase.Status.REJECTED
    refund.approved_amount_minor = amount if approved else 0
    _write_financial(refund, fields=("decided_by", "decided_at", "status", "approved_amount_minor"))
    _history(refund, actor, "eligibility_decided", {"confirmed": approved, "evidenceDigest": evidence, "maskedReference": mask,
                                                    "evidenceType": expected, "policyVersion": "3L-local-v1"})
    return {"amountMinor": refund.approved_amount_minor, "status": refund.status, "reserved": approved}


def _withdraw(refund, order, actor, staff, data):
    if refund.status not in (RefundCase.Status.REQUESTED, RefundCase.Status.APPROVED):
        raise _conflict("withdrawal_unavailable", "This case cannot be withdrawn.")
    attempts = list(refund.evidence.select_for_update().order_by("pk"))
    started_by = list(refund.events.filter(action="payout_started").values_list("actor_id", flat=True))
    proof = {}
    if attempts or started_by:
        if not staff or any(attempt.status != RefundEvidence.Status.INVALID for attempt in attempts) or data.get("confirmedNoReturn") is not True:
            raise _conflict("withdrawal_unavailable", "An independent review must confirm that no return occurred.")
        _independent(actor, order.customer_id, refund.requested_by_id, *started_by, *(attempt.recorded_by_id for attempt in attempts))
        reference, mask = _financial_reference(data.get("reviewReference"), category="refund-release")
        proof = {"proofDigest": reference, "maskedReview": mask, "confirmedNoReturn": True}
    elif staff:
        _independent(actor, order.customer_id, refund.requested_by_id)
    refund.status = RefundCase.Status.WITHDRAWN
    _write_financial(refund, fields=("status",))
    return {"releasedMinor": refund.approved_amount_minor, "status": refund.status, **proof}


def _record(refund, actor, data):
    if not refund.approved_amount_minor:
        raise _conflict("refund_not_approved", "An approved case is required to record return evidence.")
    method, destination = data.get("method"), data.get("destinationKind")
    if method not in MembershipPayment.Method.values or destination not in ("original_payer", "independently_authorized"):
        raise CommerceError("invalid_return_details", "Choose a return method and supported destination basis.")
    now = timezone.now()
    returned_at = _moment(data.get("returnedAt"))
    if returned_at > now:
        raise CommerceError("invalid_payment_time", "The return timestamp cannot be in the future.")
    movement, mask = _financial_reference(data.get("returnReference"), category="external")
    destination_digest, destination_mask = _financial_reference(data.get("destinationReference"), category="return-destination")
    amount = _amount(data.get("amountMinor"))
    collision = MembershipPayment.objects.filter(reserved_reference=movement).exists()
    evidence = RefundEvidence(reference=_reference("RFE-"), refund=refund, recorded_by=actor, method=method,
                              returned_at=returned_at, recorded_at=now, amount_minor=amount, movement_digest=movement,
                              movement_mask=mask, reserved_movement=None if collision else movement, destination_kind=destination,
                              destination_digest=destination_digest, destination_mask=destination_mask)
    try:
        with transaction.atomic():
            _write_financial(evidence)
    except IntegrityError:
        if not RefundEvidence.objects.filter(reserved_movement=movement).exists():
            raise
        evidence.reserved_movement = None
        _write_financial(evidence)
    if (not evidence.reserved_movement or amount != refund.approved_amount_minor or refund.status != "approved"
            or refund.finalized_at or returned_at < refund.decided_at):
        _return_exception(evidence, actor)
    return {"evidenceReference": evidence.reference, "amountMinor": amount, "status": evidence.status}


def _start_payout(refund, order, actor):
    _independent(actor, order.customer_id)
    if refund.status != "approved" or refund.finalized_at or _has_dispute(refund.payment):
        raise _conflict("return_work_unavailable", "Payout work requires an approved, undisputed reservation.")
    if refund.events.filter(action="payout_started").exists():
        raise _conflict("return_work_started", "Payout work is already marked as started.")
    return {"status": "payout_started"}


def _resolve(case, actor, outcome):
    case.status, case.outcome, case.resolved_at = "resolved", outcome, timezone.now()
    _write_financial(case, fields=("status", "outcome", "resolved_at"))
    _history(case, actor, "case_resolved", {"outcome": outcome})


def _review_evidence(refund, order, actor, action, data):
    evidence = refund.evidence.select_for_update().filter(reference=data.get("evidenceReference")).first()
    if not evidence:
        raise CommerceError("evidence_not_found", "Return evidence unavailable.", 404)
    _independent(actor, order.customer_id, evidence.recorded_by_id)
    expected = RefundEvidence.Status.DISPUTED if action == "resolve_evidence" else RefundEvidence.Status.RECORDED
    if evidence.status != expected:
        raise _conflict("evidence_already_reviewed", "This evidence already has a review decision.")
    proof, mask = _financial_reference(data.get("reviewReference"), category="return-review")
    now = timezone.now()
    verified, reserved = _amounts(refund.payment, refund.pk)
    ceiling = eligible_amount(refund.payment, refund.reason)
    prior_attempt = refund.evidence.exclude(pk=evidence.pk).exclude(status="invalid").exists()
    proof_used = RefundEvidence.objects.filter(confirmation_digest=proof).exclude(pk=evidence.pk).exists()
    if action == "invalidate":
        if data.get("confirmedNoReturn") is not True:
            raise CommerceError("confirmation_required", "Confirm that this attempt represents no returned funds.")
        outcome = RefundEvidence.Status.INVALID
    else:
        if data.get("confirmedReturn") is not True:
            raise CommerceError("confirmation_required", "Confirm that external evidence shows returned funds.")
        destination_ok = data.get("confirmedDestination") is True
        valid = (destination_ok and not proof_used and not prior_attempt and evidence.reserved_movement
                 and evidence.returned_at >= refund.decided_at and refund.status == RefundCase.Status.APPROVED
                 and refund.finalized_at is None and evidence.amount_minor == refund.approved_amount_minor
                 and verified + reserved + evidence.amount_minor <= ceiling
                 and not _has_dispute(refund.payment, excluding_evidence=evidence.pk))
        if action == "resolve_evidence" and not valid:
            raise _conflict("return_dispute_unresolved", "The evidence still conflicts with the approved return; keep it in reconciliation.")
        outcome = RefundEvidence.Status.VERIFIED if valid else RefundEvidence.Status.DISPUTED
        evidence.confirmation_digest = proof if not proof_used else evidence.confirmation_digest
    evidence.reviewed_by, evidence.reviewed_at, evidence.status = actor, now, outcome
    try:
        with transaction.atomic():
            _write_financial(evidence, fields=("reviewed_by", "reviewed_at", "status", "confirmation_digest"))
    except IntegrityError:
        if not evidence.confirmation_digest or not RefundEvidence.objects.filter(confirmation_digest=proof).exists():
            raise
        evidence.status, evidence.confirmation_digest = RefundEvidence.Status.DISPUTED, None
        _write_financial(evidence, fields=("reviewed_by", "reviewed_at", "status", "confirmation_digest"))
    if evidence.status == "disputed":
        _return_exception(evidence, actor)
    elif evidence.status == "invalid" or action == "resolve_evidence":
        case = ReconciliationCase.objects.select_for_update().filter(evidence=evidence).exclude(status="resolved").first()
        if case:
            _resolve(case, actor, "invalid_no_return" if evidence.status == "invalid" else "verified_evidence")
    return {"evidenceReference": evidence.reference, "status": evidence.status, "maskedReview": mask,
            "confirmedReturn": action != "invalidate", "amountMinor": evidence.amount_minor}


def _issue_adjustment(refund, evidence):
    invoice = MembershipInvoice.objects.filter(payment=refund.payment).first() if refund.reason in MEMBERSHIP_REASONS else None
    if refund.reason in MEMBERSHIP_REASONS and (not invoice or invoice.snapshot["grossAmountMinor"] != evidence.amount_minor):
        raise _conflict("adjustment_source_conflict", "The immutable source invoice could not be reconciled.")
    snapshot = {
        "notice": ADJUSTMENT_NOTICE if invoice else RETURN_NOTICE, "synthetic": True, "currency": "INR",
        "type": "invoice_adjustment" if invoice else "return_acknowledgment", "amountMinor": evidence.amount_minor,
        "orderReference": refund.payment.order.reference, "paymentReference": refund.payment.reference,
        "refundReference": refund.reference, "returnReference": evidence.reference,
        "originalInvoiceReference": invoice.reference if invoice else None, "verifiedAt": evidence.reviewed_at.isoformat(),
        "maskedExternalReference": evidence.movement_mask, "method": evidence.method,
    }
    if invoice:
        snapshot["invoiceSnapshot"] = invoice.snapshot
    document = AdjustmentDocument(reference=_reference("ADJ-"), refund=refund, evidence=evidence, original_invoice=invoice,
                                  snapshot=snapshot, issued_at=timezone.now())
    _write_financial(document)
    return document


def _finalize(refund, order, actor):
    evidence = refund.evidence.select_for_update().filter(status="verified").first()
    if not evidence:
        raise _conflict("verified_return_required", "An independently verified return is required.")
    _independent(actor, order.customer_id, evidence.recorded_by_id)
    if refund.finalized_at:
        return {"status": "finalized", "adjustmentReference": refund.adjustment.reference}
    document = _issue_adjustment(refund, evidence)
    if document.original_invoice_id:
        subscription = Subscription.objects.select_for_update().get(pk=document.original_invoice.subscription_id, customer_id=order.customer_id)
        list(AthletePass.objects.select_for_update().filter(subscription=subscription).order_by("pk").values_list("pk", flat=True))
        ended = terminate_refunded_subscription_in_tx(subscription, refund, actor)
        _history(refund, actor, "entitlement_reviewed", {"subscriptionReference": subscription.reference, "terminated": ended})
    else:
        case = ReconciliationCase.objects.select_for_update().filter(payment=refund.payment, kind="received_funds").exclude(status="resolved").first()
        if case:
            _resolve(case, actor, "verified_return")
    refund.finalized_at = timezone.now()
    _write_financial(refund, fields=("finalized_at",))
    _history(refund, actor, "adjustment_issued", {"reference": document.reference})
    return {"status": "finalized", "adjustmentReference": document.reference}


REFUND_ACTIONS = {
    "approve": "refund_approved", "reject": "refund_rejected", "withdraw": "refund_withdrawn",
    "start": "payout_started", "record": "return_recorded", "verify": "return_reviewed", "invalidate": "return_invalidated",
    "resolve_evidence": "return_dispute_reviewed", "finalize": "finalization_attempt",
}


def refund_action(*, action, data, **arguments):
    if action == "record":
        reference, _ = _financial_reference(data.get("returnReference"), category="external")
        with _financial_lock("reference", reference):
            return _refund_action(action=action, data=data, **arguments)
    return _refund_action(action=action, data=data, **arguments)


@committed_commerce_op
def _refund_action(*, reference, action, data, idempotency_key, actor_id, session_version, fresh_until, staff):
    if not staff and action != "withdraw":
        raise CommerceError("financial_role_required", "An authorized staff role is required.", 403)
    name = REFUND_ACTIONS[action]
    reviewer = action not in ("record", "start") and (action != "withdraw" or staff)
    refund, order, actor = _lock_refund(reference, actor_id=actor_id, session_version=session_version, fresh_until=fresh_until,
                                       staff=staff, reviewer=reviewer)
    replay, idem = _idempotency(actor, name, idempotency_key, [reference, data])
    if replay:
        return refund
    if action in ("approve", "reject"):
        detail = _decide(refund, order, actor, action, data)
    elif action == "withdraw":
        detail = _withdraw(refund, order, actor, staff, data)
    elif action == "start":
        detail = _start_payout(refund, order, actor)
    elif action == "record":
        detail = _record(refund, actor, data)
    elif action in ("verify", "invalidate", "resolve_evidence"):
        detail = _review_evidence(refund, order, actor, action, data)
    else:
        try:
            with transaction.atomic():
                detail = _finalize(refund, order, actor)
        except CommerceError:
            raise
        except Exception as error:
            if isinstance(error, OperationalError) and error.args and error.args[0] in TRANSIENT_LOCK_ERRORS:
                raise
            logger.warning("Refund finalization rolled back (%s).", type(error).__name__)
            detail = {"status": "resolution_pending"}
            refund.refresh_from_db()
    _history(refund, actor, name, detail, **idem)
    return refund


@committed_commerce_op
def open_received_case(*, payment_reference, actor_id, session_version, fresh_until, idempotency_key):
    meta = MembershipPayment.objects.filter(reference=payment_reference).values("pk", "order_id").first()
    if not meta:
        raise CommerceError("payment_not_found", "Payment unavailable.", 404)
    order, actor, _ = _locked_order(meta["order_id"], actor_id, session_version, fresh_until, staff=True)
    payment = MembershipPayment.objects.select_for_update().get(pk=meta["pk"], order=order)
    if payment.status != MembershipPayment.Status.UNRECONCILED:
        raise _conflict("unallocated_funds_required", "Only unreconciled received funds can open this case.")
    replay, idem = _idempotency(actor, "received_case_registered", idempotency_key, [payment_reference])
    if replay:
        return replay.reconciliation
    case = capture_received_funds(payment, actor)
    _history(case, actor, "received_case_registered", **idem)
    return case


@committed_commerce_op
def reconcile(*, reference, actor_id, session_version, fresh_until, idempotency_key, action, proof_reference="", confirmed=False):
    meta = ReconciliationCase.objects.filter(reference=reference).values("pk", "order_id", "payment_id").first()
    if not meta:
        raise CommerceError("reconciliation_not_found", "Reconciliation case unavailable.", 404)
    order, actor, _ = _locked_order(meta["order_id"], actor_id, session_version, fresh_until, staff=True, reviewer=True)
    if meta["payment_id"]:
        MembershipPayment.objects.select_for_update().get(pk=meta["payment_id"], order=order)
    case = ReconciliationCase.objects.select_for_update().get(pk=meta["pk"], order=order)
    _independent(actor, case.opened_by_id, order.customer_id)
    operation = "reconciliation_" + action
    replay, idem = _idempotency(actor, operation, idempotency_key, [reference, proof_reference, confirmed])
    if replay:
        return case
    if case.status == "resolved":
        raise _conflict("reconciliation_already_resolved", "This case already has a resolution.")
    if action in ("confirm_duplicate", "confirm_duplicate_return"):
        if confirmed is not True:
            raise _conflict("reconciliation_evidence_required", "Confirm the same underlying movement from independent evidence.")
        proof, mask = _financial_reference(proof_reference, category="duplicate-reconciliation")
        if action == "confirm_duplicate_return":
            evidence = RefundEvidence.objects.select_for_update().filter(pk=case.evidence_id).first()
            if not evidence or evidence.status != "disputed" or not RefundEvidence.objects.filter(
                reserved_movement=evidence.movement_digest, status="verified", amount_minor=evidence.amount_minor,
                refund__payment__order__customer_id=order.customer_id,
            ).exclude(pk=evidence.pk).exists():
                raise _conflict("reconciliation_evidence_required", "No matching verified return is available for this customer.")
            _resolve(case, actor, "duplicate_return")
        elif case.kind == ReconciliationCase.Kind.DUPLICATE:
            _resolve(case, actor, "duplicate_claim")
        else:
            raise _conflict("reconciliation_evidence_required", "Only duplicate claims can use this resolution.")
        detail = {"proofDigest": proof, "maskedReference": mask}
    else:
        case.status = ReconciliationCase.Status.REVIEW
        case.outcome = "escalated" if action == "escalate" else ""
        _write_financial(case, fields=("status", "outcome"))
        detail = {"status": case.status, "outcome": case.outcome}
    _history(case, actor, operation, detail, **idem)
    return case
