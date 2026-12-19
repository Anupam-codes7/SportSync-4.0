import json
import logging
import re
import time
from contextlib import contextmanager
from datetime import datetime
from uuid import uuid4

from django.conf import settings
from django.db import IntegrityError, OperationalError, connection, models, transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from accounts.security import active_roles, lock_accounts
from config.mysql_transactions import TRANSIENT_LOCK_ERRORS
from memberships.models import MAX_PRICE_MINOR
from memberships.pass_service import issue_athlete_pass_in_tx
from memberships.subscription_service import activate_subscription_in_tx, customer_eligible

from .models import (
    LEAD_STAFF_ROLES, FinancialAuditEvent, MembershipInvoice, MembershipLead, MembershipOrder,
    MembershipPayment, PaymentReceipt, PaymentRequest, RefundEvidence,
)
from .service import CommerceError, committed_commerce_op, digest, expire_locked_order


P = MembershipPayment
PAYMENT_REVIEW_ROLES = (VenueRoleAssignment.Role.ADMIN,)
CLAIM_METHODS = (P.Method.UPI, P.Method.BANK)
INVALID_CLAIM_REASONS = {"no_funds_received", "incorrect_reference", "duplicate_claim", "incorrect_claim"}
DEMO_NOTICE = "DEMONSTRATION DOCUMENT — NOT A STATUTORY TAX INVOICE"
TAX_DISCLOSURE = "Inclusive of all applicable taxes (including GST)"
REFERENCE_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{4,78}[A-Za-z0-9]")
KEY_PATTERN = re.compile(r"[A-Za-z0-9._:-]{8,128}")
logger = logging.getLogger(__name__)


def _financial_reference(value, *, category):
    if not isinstance(value, str) or not value.isascii() or not REFERENCE_PATTERN.fullmatch(value.strip()):
        raise CommerceError("invalid_reference", "Enter a valid transaction or reconciliation reference.")
    normalized = re.sub(r"[ ._-]", "", value.strip()).upper()
    if len(normalized) < 6 or len(normalized) > 64:
        raise CommerceError("invalid_reference", "Use 6 to 64 reference characters excluding separators.")
    return digest(f"sportsync:{category}:{normalized}"), "••••" + normalized[-4:]


def _amount(value):
    if type(value) is not int or not 1 <= value <= MAX_PRICE_MINOR:
        raise CommerceError("invalid_amount", "Enter a positive integer amount in INR paise.")
    return value


def _moment(value):
    if not isinstance(value, datetime) or timezone.is_naive(value):
        raise CommerceError("invalid_payment_time", "Use a timestamp with an explicit time zone.")
    return value


def _reference(prefix):
    return prefix + uuid4().hex[:30].upper()


def _write_financial(record, *, fields=None):
    if not connection.in_atomic_block:
        raise RuntimeError("Financial writes require an active transaction.")
    models.Model.save_base(record, using=connection.alias, force_insert=fields is None,
                           update_fields=frozenset(fields) if fields else None)


def _audit(payment, actor, action, previous, reason, now):
    _write_financial(FinancialAuditEvent(payment=payment, actor=actor, action=action, previous_state=previous,
                                         resulting_state=payment.status, reason=reason, timestamp=now))


def _is_staff(actor):
    return actor.is_active and actor.email_verified_at is not None and (
        actor.is_superuser and actor.is_staff or active_roles(actor).filter(role__in=LEAD_STAFF_ROLES).exists()
    )


def _authorized(actor, order, *, staff, review=False):
    if not staff:
        return actor.pk == order.customer_id and customer_eligible(actor)
    if not _is_staff(actor):
        return False
    if actor.is_superuser and actor.is_staff:
        return True
    venue_id = order.originating_venue_id or order.plan_venue_id
    roles = PAYMENT_REVIEW_ROLES if review else LEAD_STAFF_ROLES
    return bool(venue_id and active_roles(actor).filter(venue_id=venue_id, role__in=roles).exists())


def visible_orders(actor, *, staff=False):
    qs = MembershipOrder.objects.all()
    if not staff:
        return qs.filter(customer=actor) if customer_eligible(actor) else qs.none()
    if not _is_staff(actor):
        raise CommerceError("financial_role_required", "An authorized financial staff role is required.", 403)
    if actor.is_superuser and actor.is_staff:
        return qs
    venues = active_roles(actor).filter(role__in=LEAD_STAFF_ROLES).values("venue_id")
    return qs.filter(Q(originating_venue_id__in=venues) | Q(originating_venue__isnull=True, plan_venue_id__in=venues))


def _lock_order(meta, actor_id, session_version, fresh_until, *, staff, review=False, require_fresh=True):
    accounts = lock_accounts(meta.customer_id, actor_id)
    actor = accounts.get(actor_id)
    order = MembershipOrder.objects.select_for_update().get(pk=meta.pk)
    if actor is None or not _authorized(actor, order, staff=staff, review=review):
        raise CommerceError("order_not_found", "Order or payment unavailable.", 404)
    if session_version != actor.session_version or require_fresh and (
        type(fresh_until) not in (int, float) or not time.time() < fresh_until
    ):
        raise CommerceError("fresh_authentication_required", "Confirm your password again to continue.", 403)
    if not (settings.IDENTITY_LOCAL_ENABLED and order.terms_snapshot.get("isSynthetic") is True
            and order.tax_snapshot.get("isSynthetic") is True
            and order.tax_snapshot.get("treatment") in {"taxable", "exempt", "zero_rated", "unregistered"}):
        raise CommerceError("financial_release_closed", "Only synthetic local reconciliation is enabled.", 409)
    return order, actor, accounts[meta.customer_id]


def _request(actor, operation, key, canonical):
    if not isinstance(key, str) or not KEY_PATTERN.fullmatch(key):
        raise CommerceError("idempotency_key_required", "Send an Idempotency-Key with 8 to 128 URL-safe characters.")
    identity = {"actor": actor, "operation": operation, "key_digest": digest(key)}
    payload_digest = digest(json.dumps(canonical, sort_keys=True))
    record = PaymentRequest.objects.filter(**identity).select_related("payment").first()
    if record and record.payload_digest != payload_digest:
        raise CommerceError("idempotency_conflict", "This key was already used with different details.", 409)
    return identity | {"payload_digest": payload_digest}, record


def _bind_request(request, payment):
    _write_financial(PaymentRequest(payment=payment, **request))


def record_payment(**arguments):
    if arguments.get("method") == P.Method.CASH:
        payment, replay = _record_payment(**arguments)
    else:
        reference, _ = _financial_reference(arguments.get("external_reference", ""), category="external")
        with _financial_lock("reference", reference):
            payment, replay = _record_payment(**arguments)
    if payment is None:
        raise CommerceError("transaction_reference_reserved", "This transaction reference is already reserved. The conflict was recorded for review.", 409)
    return payment, replay


@committed_commerce_op
def _record_payment(*, order_reference, actor_id, session_version, fresh_until, staff, method, amount_minor,
                   idempotency_key, external_reference="", claimed_paid_at=None):
    meta = MembershipOrder.objects.only("customer_id").filter(reference=order_reference).first()
    if meta is None:
        raise CommerceError("order_not_found", "Order unavailable.", 404)
    order, actor, _ = _lock_order(meta, actor_id, session_version, fresh_until, staff=staff)
    if method not in (P.Method.values if staff else CLAIM_METHODS):
        raise CommerceError("invalid_payment_method", "Choose an approved offline payment method.")
    _amount(amount_minor)
    ext_digest, ext_mask = "", ""
    if method == P.Method.CASH:
        if external_reference:
            raise CommerceError("invalid_reference", "Cash uses a reconciliation evidence reference at review.")
    else:
        ext_digest, ext_mask = _financial_reference(external_reference, category="external")
    now = timezone.now()
    claim_time = None
    if claimed_paid_at is not None:
        claim_time = _moment(claimed_paid_at)
        if claim_time > now:
            raise CommerceError("invalid_payment_time", "The claimed payment time cannot be in the future.")
    data, replay = _request(actor, "record", idempotency_key, [order.reference, method, amount_minor, ext_digest,
                                                              claim_time.timestamp() if claim_time else None])
    if replay:
        return replay.payment, True
    if not staff and order.effective_status(at=now) != MembershipOrder.Status.PENDING_PAYMENT:
        raise CommerceError("order_not_pending", "Only pending orders accept customer claims.", 409)
    if ext_digest and RefundEvidence.objects.filter(reserved_movement=ext_digest).exists():
        from .refunds import capture_duplicate_claim

        capture_duplicate_claim(order, actor, ext_digest, ext_mask)
        return None, False
    payment = P(reference=_reference("PAY-"), order=order, recorded_by=actor, method=method, amount_minor=amount_minor,
                external_digest=ext_digest, external_mask=ext_mask, claimed_paid_at=claim_time, created_at=now)
    try:
        with transaction.atomic():
            _write_financial(payment)
    except IntegrityError:
        if ext_digest and P.objects.filter(reserved_reference=ext_digest).exists():
            from .refunds import capture_duplicate_claim

            capture_duplicate_claim(order, actor, ext_digest, ext_mask)
            return None, False
        raise
    _audit(payment, actor, "payment_recorded", "", "unverified_submission", now)
    _bind_request(data, payment)
    return payment, False


def _lock_review(payment_reference, actor_id, session_version, fresh_until, operation, key, canonical):
    meta = P.objects.filter(reference=payment_reference).values("pk", "order_id").first()
    if meta is None:
        raise CommerceError("payment_not_found", "Payment unavailable.", 404)
    order_meta = MembershipOrder.objects.only("customer_id").get(pk=meta["order_id"])
    order, actor, customer = _lock_order(order_meta, actor_id, session_version, fresh_until, staff=True, review=True)
    payment = P.objects.select_for_update().get(pk=meta["pk"])
    if actor.pk in (payment.recorded_by_id, order.customer_id):
        raise CommerceError("independent_reviewer_required", "A separate authorized reviewer is required.", 403)
    request, replay = _request(actor, operation, key, [payment_reference, *canonical])
    if not replay and payment.status != P.Status.SUBMITTED:
        raise CommerceError("payment_already_reviewed", "This payment has already been reviewed.", 409)
    return order, payment, actor, customer, request, replay


def _apply_review(payment, actor, status, reason, now, *, received_amount=None, received_at=None, evidence=None):
    previous = payment.status
    payment.status = status
    payment.reviewed_by = actor
    payment.reviewed_at = now
    payment.outcome_reason = reason
    if evidence:
        payment.received_amount_minor = received_amount
        payment.received_at = received_at
        payment.evidence_digest, payment.evidence_mask = evidence
    try:
        with transaction.atomic():
            _write_financial(payment, fields=("status", "reviewed_by", "reviewed_at", "outcome_reason",
                                              "received_amount_minor", "received_at", "evidence_digest", "evidence_mask"))
    except IntegrityError:
        if evidence and P.objects.filter(evidence_digest=evidence[0]).exclude(pk=payment.pk).exists():
            raise CommerceError("evidence_reference_reserved", "This reconciliation evidence is already reserved.", 409) from None
        raise
    action = {P.Status.VERIFIED: "payment_verified", P.Status.REJECTED: "payment_rejected",
              P.Status.UNRECONCILED: "funds_unreconciled"}[status]
    _audit(payment, actor, action, previous, reason, now)


@contextmanager
def _financial_lock(scope, identity):
    # The advisory lock precedes row locks and has a bounded wait.
    name = "sportsync:" + digest(f"{scope}:{identity}")[:48]
    with connection.cursor() as cursor:
        cursor.execute("SELECT GET_LOCK(%s, 2)", [name])
        acquired = cursor.fetchone()[0]
    if acquired != 1:
        raise CommerceError("commerce_busy", "Commerce services are busy. Try again.", 503)
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SELECT RELEASE_LOCK(%s)", [name])


def _serialize_review(payment_reference):
    if not re.fullmatch(r"PAY-[0-9A-F]{30}", payment_reference):
        raise CommerceError("payment_not_found", "Payment unavailable.", 404)
    return _financial_lock("review", payment_reference)


def reject_payment(*, payment_reference, **kwargs):
    with _serialize_review(payment_reference):
        return _reject(payment_reference=payment_reference, **kwargs)


@committed_commerce_op
def _reject(*, payment_reference, actor_id, session_version, fresh_until, idempotency_key, reason, confirmed_invalid):
    if confirmed_invalid is not True or reason not in INVALID_CLAIM_REASONS:
        raise CommerceError("invalid_rejection", "Confirm that the claim is invalid and no funds were received for it.")
    _, payment, actor, _, request, replay = _lock_review(payment_reference, actor_id, session_version, fresh_until,
                                                        "reject", idempotency_key, [reason])
    if replay:
        return replay.payment, True
    _apply_review(payment, actor, P.Status.REJECTED, reason, timezone.now())
    _bind_request(request, payment)
    return payment, False


def _issue_documents(order, payment, subscription, customer, now):
    tax = order.tax_snapshot
    snapshot = {
        "notice": DEMO_NOTICE, "taxDisclosure": TAX_DISCLOSURE, "synthetic": True,
        "orderReference": order.reference, "paymentReference": payment.reference,
        "subscriptionReference": subscription.reference,
        "customer": {"name": customer.get_full_name().strip(), "email": customer.email},
        "issuer": {"name": "SportSync demonstration", "taxProfileReference": tax["profileReference"]},
        "venue": order.terms_snapshot.get("originatingVenue") or (order.terms_snapshot.get("planScope") or {}).get("venue"),
        "plan": {"slug": order.terms_snapshot["planSlug"], "version": order.terms_snapshot["versionNumber"],
                 "name": order.terms_snapshot["name"]},
        "interval": order.interval, "currency": order.currency, "grossAmountMinor": order.gross_amount_minor,
        "baseAmountMinor": order.base_amount_minor, "taxAmountMinor": order.tax_amount_minor,
        "taxTreatment": tax["treatment"], "taxComponents": tax["components"], "totalPaidMinor": payment.received_amount_minor,
        "method": payment.method, "maskedExternalReference": payment.external_mask or None,
        "verifiedAt": now.isoformat(), "receivedAt": payment.received_at.isoformat(),
    }
    invoice = MembershipInvoice(reference=_reference("INV-"), order=order, payment=payment, subscription=subscription,
                                issued_at=now, snapshot=snapshot)
    _write_financial(invoice)
    _write_financial(PaymentReceipt(reference=_reference("RCP-"), invoice=invoice, issued_at=now))


class _ActivationFailed(Exception):
    pass


def _tax_reconciles(order):
    snapshot = order.tax_snapshot
    components = snapshot.get("components")
    if not isinstance(components, list) or any(not isinstance(item, dict) or
                                               type(item.get("amountMinor")) is not int or item["amountMinor"] < 0
                                               for item in components):
        return False
    total, base, tax = order.total_amount_minor, order.base_amount_minor, order.tax_amount_minor
    return (
        snapshot.get("profileReference") == order.tax_profile.reference
        and total == order.gross_amount_minor == snapshot.get("grossAmountMinor") == snapshot.get("totalAmountMinor")
        and base == snapshot.get("baseAmountMinor") and tax == snapshot.get("taxAmountMinor")
        and base + tax == total and sum(item["amountMinor"] for item in components) == tax
    )


@committed_commerce_op
def _verify(*, payment_reference, actor_id, session_version, fresh_until, idempotency_key,
            received_amount_minor, received_at, evidence, after_rollback=False):
    order, payment, actor, customer, request, replay = _lock_review(
        payment_reference, actor_id, session_version, fresh_until, "verify", idempotency_key,
        [received_amount_minor, received_at.timestamp(), evidence[0]],
    )
    if replay:
        return replay.payment, True
    lead = MembershipLead.objects.select_for_update().get(pk=order.lead_id) if order.lead_id else None
    now = timezone.now()
    if received_at > now:
        raise CommerceError("invalid_payment_time", "The reconciled receipt time cannot be in the future.")
    status = order.effective_status(at=now)
    if status == MembershipOrder.Status.EXPIRED:
        expire_locked_order(order, now)
    reason = {
        MembershipOrder.Status.EXPIRED: "order_expired", MembershipOrder.Status.CANCELLED: "order_cancelled",
        MembershipOrder.Status.PAID: "order_already_paid",
    }.get(status)
    if reason is None:
        if received_amount_minor != order.total_amount_minor:
            reason = "amount_mismatch"
        elif received_at < order.created_at:
            reason = "funds_predate_order"
        elif not customer_eligible(customer):
            reason = "customer_ineligible"
        elif not _tax_reconciles(order):
            reason = "invalid_frozen_tax"
        elif lead and (lead.customer_id != customer.pk or lead.venue_id != order.originating_venue_id):
            reason = "lead_scope_conflict"
        elif after_rollback:
            reason = "activation_rolled_back"

    review_data = {"received_amount": received_amount_minor, "received_at": received_at, "evidence": evidence}
    if reason:
        _apply_review(payment, actor, P.Status.UNRECONCILED, reason, now, **review_data)
        from .refunds import capture_received_funds

        capture_received_funds(payment, actor)
    else:
        try:
            _apply_review(payment, actor, P.Status.VERIFIED, "exact_payment_reconciled", now, **review_data)
            order.status, order.paid_at = MembershipOrder.Status.PAID, now
            models.Model.save(order, update_fields=["status", "paid_at", "updated_at"])
            subscription = activate_subscription_in_tx(order_id=order.pk)
            if lead and lead.status != MembershipLead.Status.CONVERTED:
                lead.status = MembershipLead.Status.CONVERTED
                models.Model.save(lead, update_fields=["status", "updated_at"])
            issue_athlete_pass_in_tx(subscription=subscription, now=now)
            _issue_documents(order, payment, subscription, customer, now)
            _bind_request(request, payment)
        except CommerceError:
            raise
        except OperationalError as error:
            if error.args and error.args[0] in TRANSIENT_LOCK_ERRORS:
                raise
            logger.warning("Payment activation rolled back (%s).", type(error).__name__)
            raise _ActivationFailed from error
        except Exception as error:
            logger.warning("Payment activation rolled back (%s).", type(error).__name__)
            raise _ActivationFailed from error
    if reason:
        _bind_request(request, payment)
    return payment, False


def verify_payment(*, payment_reference, received_amount_minor, received_at, evidence_reference, **kwargs):
    _amount(received_amount_minor)
    received_at = _moment(received_at)
    evidence = _financial_reference(evidence_reference, category="reconciliation")
    arguments = dict(payment_reference=payment_reference, received_amount_minor=received_amount_minor,
                     received_at=received_at, evidence=evidence, **kwargs)
    with _serialize_review(payment_reference):
        try:
            return _verify(**arguments)
        except _ActivationFailed:
            # The durable activation unit has rolled back. Acquire fresh row locks and revalidate authority.
            return _verify(**arguments, after_rollback=True)
