import hashlib
import json
from uuid import uuid4

from django.conf import settings
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection
from django.utils import timezone

from accounts.security import can_act_as_athlete, lock_accounts
from config.mysql_transactions import mysql_transaction

from .models import (
    MembershipPlan,
    MembershipPlanVersion,
    MembershipPrice,
    Subscription,
    SubscriptionRequest,
)
from .service import can_manage_catalogue
from .validity import (
    compute_validity_window,
    current_or_scheduled_filter,
    ensure_aware_utc,
    resolve_subscription_status,
)


class SubscriptionError(Exception):
    def __init__(self, code, message, status):
        super().__init__(message)
        self.code = code
        self.status = status


committed_subscription_op = mysql_transaction(
    lambda: SubscriptionError("subscription_busy", "Membership subscription services are busy. Try again.", 503),
)


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def customer_eligible(user):
    return user is not None and can_act_as_athlete(user)


def lock_customer_for_subscription(customer_id, actor=None):
    accounts = lock_accounts(customer_id, actor.pk if actor else None)
    customer = accounts.get(customer_id)
    if customer is None:
        raise SubscriptionError("customer_not_found", "Customer account unavailable.", 404)
    if not customer_eligible(customer):
        raise SubscriptionError(
            "customer_required",
            "An active, email-verified customer account is required.",
            403,
        )
    return customer, accounts.get(actor.pk) if actor else None


def validate_provenance(provenance, *, plan, actor=None, order_reference=""):
    if provenance == Subscription.Provenance.VERIFIED_ORDER:
        if not order_reference or not order_reference.strip():
            raise SubscriptionError(
                "order_reference_required",
                "Verified order provenance requires a verified order reference.",
                400,
            )
        raise SubscriptionError("verified_payment_required", "Use the verified payment workflow.", 409)
    elif provenance == Subscription.Provenance.COMPLIMENTARY_GRANT:
        if actor is None or not can_manage_catalogue(actor):
            raise PermissionDenied("Active verified platform superadmin authority is required.")
    elif provenance == Subscription.Provenance.FIXTURE_SEED:
        if not settings.IDENTITY_LOCAL_ENABLED or not plan.is_synthetic:
            raise PermissionDenied("Fixture subscriptions are restricted to synthetic plans in local mode.")
    else:
        raise SubscriptionError("invalid_provenance", "Unsupported subscription provenance.", 400)


def check_idempotency(customer, operation, key, payload):
    if not key:
        return None, None
    identity = {
        "customer": customer,
        "operation": operation,
        "key_digest": digest(key),
    }
    payload_digest = digest(json.dumps(payload, sort_keys=True))
    existing = (
        SubscriptionRequest.objects.select_related(
            "subscription",
            "subscription__plan",
            "subscription__plan_version",
            "subscription__venue",
            "subscription__renewed_from",
        )
        .filter(**identity)
        .first()
    )
    if existing:
        if existing.subscription.customer_id != customer.pk:
            raise SubscriptionError("subscription_not_found", "Subscription unavailable.", 404)
        if existing.payload_digest != payload_digest:
            raise SubscriptionError(
                "idempotency_conflict",
                "This idempotency key was already used with different input.",
                409,
            )
    return identity | {"payload_digest": payload_digest}, existing


def validate_purchasable_version(version):
    if version.state != MembershipPlanVersion.State.PUBLISHED:
        raise SubscriptionError(
            "plan_version_unavailable",
            "Only a currently published membership plan version can be activated.",
            409,
        )
    if not version.accepts_new_purchases:
        raise SubscriptionError(
            "plan_not_purchasable",
            "This membership plan version is not currently accepting new purchases.",
            409,
        )
    if not settings.IDENTITY_LOCAL_ENABLED and version.plan.is_synthetic:
        raise SubscriptionError(
            "plan_version_unavailable",
            "Synthetic membership plans are unavailable in this environment.",
            404,
        )
    if version.venue_id is not None:
        venue = version.venue
        if not venue.is_published or (venue.is_synthetic and not settings.IDENTITY_LOCAL_ENABLED):
            raise SubscriptionError(
                "venue_unavailable",
                "The scoped venue for this membership plan is unavailable.",
                409,
            )


def build_terms_snapshot(version, price, time_zone_key):
    venue = version.venue
    return {
        "planSlug": version.plan.slug,
        "versionNumber": version.number,
        "name": version.name,
        "tier": version.tier,
        "appearance": version.appearance,
        "scope": (
            {"type": "venue", "venue": {"slug": venue.slug, "name": venue.name}}
            if venue is not None
            else {"type": "global", "venue": None}
        ),
        "interval": price.interval,
        "currency": price.currency,
        "agreedAmountMinor": price.amount_minor,
        "timeZone": time_zone_key,
        "benefits": [
            {
                "kind": benefit.kind,
                "status": benefit.status,
                "name": benefit.name,
                "description": benefit.description,
                "discountBps": benefit.discount_bps,
            }
            for benefit in version.benefits.all()
        ],
    }


def scope_subscriptions(customer, venue):
    qs = Subscription.objects.select_for_update().filter(customer=customer)
    if venue is None:
        return qs.filter(venue__isnull=True)
    return qs.filter(venue=venue)


def audit_subscription_action(actor, subscription, message):
    if actor is None:
        return
    LogEntry.objects.create(
        user=actor,
        content_type=ContentType.objects.get_for_model(subscription),
        object_id=str(subscription.pk),
        object_repr=str(subscription),
        action_flag=CHANGE,
        change_message=message,
    )


@committed_subscription_op
def activate_subscription(
    *,
    customer_id,
    plan_version_id,
    interval,
    provenance,
    starts_at=None,
    order_reference="",
    actor=None,
    idempotency_key="",
):
    if interval not in MembershipPrice.Interval.values:
        raise SubscriptionError("invalid_interval", "Choose monthly or annual billing.", 400)

    customer, actor = lock_customer_for_subscription(customer_id, actor)
    req_record, existing = check_idempotency(
        customer,
        SubscriptionRequest.Operation.ACTIVATE,
        idempotency_key,
        {
            "customerId": customer.pk,
            "planVersionId": plan_version_id,
            "interval": interval,
            "provenance": provenance,
            "orderReference": order_reference or "",
            "startsAt": ensure_aware_utc(starts_at).isoformat() if starts_at is not None else None,
        },
    )
    if existing:
        return existing.subscription, True

    version_stub = (
        MembershipPlanVersion.objects.only("plan_id")
        .filter(pk=plan_version_id)
        .first()
    )
    if version_stub is None:
        raise SubscriptionError("plan_version_not_found", "Membership plan version not found.", 404)

    MembershipPlan.objects.select_for_update().get(pk=version_stub.plan_id)
    version = (
        MembershipPlanVersion.objects.select_related("plan", "venue")
        .prefetch_related("prices", "benefits")
        .get(pk=plan_version_id)
    )
    validate_provenance(provenance, plan=version.plan, actor=actor, order_reference=order_reference)
    validate_purchasable_version(version)

    price = version.prices.filter(interval=interval).first()
    if price is None:
        raise SubscriptionError(
            "interval_unavailable",
            "The selected billing interval is unavailable for this plan version.",
            409,
        )

    now = timezone.now()
    agreed_amount = 0 if provenance == Subscription.Provenance.COMPLIMENTARY_GRANT else price.amount_minor
    subscription = _create_subscription(customer, version, price, provenance, starts_at or now, now,
                                        agreed_amount, order_reference)

    if req_record:
        SubscriptionRequest.objects.create(**req_record, subscription=subscription)

    if provenance == Subscription.Provenance.COMPLIMENTARY_GRANT:
        audit_subscription_action(actor, subscription, f"Granted complimentary subscription {subscription.reference}.")

    return subscription, False


def _create_subscription(customer, version, price, provenance, starts_at, now, agreed_amount, order_reference,
                         *, frozen_terms=None):
    if scope_subscriptions(customer, version.venue).filter(current_or_scheduled_filter(now)).exists():
        raise SubscriptionError(
            "subscription_already_active",
            "An active or scheduled subscription already exists for this scope.",
            409,
        )

    start_utc, end_utc, tz_key = compute_validity_window(starts_at, price.interval, venue=version.venue)
    initial_status = (
        Subscription.Status.SCHEDULED if start_utc > now else Subscription.Status.ACTIVE
    )
    snapshot = build_terms_snapshot(version, price, tz_key) if frozen_terms is None else {
        **frozen_terms, "scope": frozen_terms["planScope"], "timeZone": tz_key,
    }
    snapshot["agreedAmountMinor"] = agreed_amount

    subscription = Subscription(
        reference="SUB-" + uuid4().hex[:31].upper(),
        customer=customer,
        plan=version.plan,
        plan_version=version,
        venue=version.venue,
        interval=price.interval,
        currency=price.currency,
        agreed_amount_minor=agreed_amount,
        terms_snapshot=snapshot,
        starts_at=start_utc,
        ends_at=end_utc,
        status=initial_status,
        provenance=provenance,
        order_reference=(order_reference or "").strip(),
    )
    subscription.full_clean()
    subscription.save(force_insert=True)

    return subscription


def activate_subscription_in_tx(*, order_id):
    """Activate only a paid order with an exact, independently verified payment in this transaction."""
    from commerce.models import MembershipOrder, MembershipPayment

    if not connection.in_atomic_block:
        raise RuntimeError("Commercial activation requires an active transaction.")
    # The commerce service already holds the customer and order locks in that order.
    order = MembershipOrder.objects.select_related("plan_version", "plan_version__venue", "plan_version__plan",
                                                   "price", "customer").get(pk=order_id)
    valid_payment = MembershipPayment.objects.filter(order=order, status=MembershipPayment.Status.VERIFIED,
                                                       received_amount_minor=order.total_amount_minor,
                                                       reviewed_at=order.paid_at).exists()
    if order.status != MembershipOrder.Status.PAID or not valid_payment or not customer_eligible(order.customer):
        raise SubscriptionError("verified_payment_required", "A matching verified payment is required.", 409)
    order.clean()
    terms = order.terms_snapshot
    if (order.plan_version.published_at is None or order.plan_version.published_at > order.created_at
            or (order.plan_version.retired_at and order.plan_version.retired_at <= order.created_at)
            or terms.get("interval") != order.interval or terms.get("currency") != order.currency
            or terms.get("versionNumber") != order.plan_version.number or terms.get("planSlug") != order.plan.slug
            or terms.get("publishedGrossAmountMinor") != order.total_amount_minor):
        raise SubscriptionError("invalid_frozen_terms", "The purchased order terms could not be validated.", 409)
    return _create_subscription(order.customer, order.plan_version, order.price, Subscription.Provenance.VERIFIED_ORDER,
                                order.paid_at, order.paid_at, order.total_amount_minor, order.reference,
                                frozen_terms={**terms, "taxSnapshot": order.tax_snapshot})


@committed_subscription_op
def renew_subscription(
    *,
    customer_id,
    subscription_reference,
    interval=None,
    provenance,
    order_reference="",
    actor=None,
    idempotency_key="",
):
    customer, actor = lock_customer_for_subscription(customer_id, actor)
    req_record, existing = check_idempotency(
        customer,
        SubscriptionRequest.Operation.RENEW,
        idempotency_key,
        {
            "customerId": customer.pk,
            "subscriptionReference": subscription_reference,
            "interval": interval,
            "provenance": provenance,
            "orderReference": order_reference or "",
        },
    )
    if existing:
        return existing.subscription, True

    prior = (
        Subscription.objects.select_for_update()
        .filter(customer=customer, reference=subscription_reference)
        .first()
    )
    if prior is None:
        raise SubscriptionError("subscription_not_found", "Subscription unavailable.", 404)

    if hasattr(prior, "renewed_to"):
        raise SubscriptionError(
            "subscription_already_renewed",
            "This subscription already has a queued or completed renewal.",
            409,
        )

    now = timezone.now()
    effective = resolve_subscription_status(prior, at=now)
    if effective in (Subscription.Status.CANCELLED, Subscription.Status.SUSPENDED):
        raise SubscriptionError(
            "subscription_not_renewable",
            "Cancelled or suspended subscriptions cannot be renewed directly.",
            409,
        )

    MembershipPlan.objects.select_for_update().get(pk=prior.plan_id)
    current_version = (
        MembershipPlanVersion.objects.select_related("plan", "venue")
        .prefetch_related("prices", "benefits")
        .filter(plan=prior.plan, state=MembershipPlanVersion.State.PUBLISHED)
        .first()
    )
    if current_version is None:
        raise SubscriptionError(
            "plan_version_unavailable",
            "No published version of this membership plan is currently available for renewal.",
            409,
        )

    validate_provenance(provenance, plan=current_version.plan, actor=actor, order_reference=order_reference)
    validate_purchasable_version(current_version)

    chosen_interval = interval or prior.interval
    if chosen_interval not in MembershipPrice.Interval.values:
        raise SubscriptionError("invalid_interval", "Choose monthly or annual billing.", 400)

    price = current_version.prices.filter(interval=chosen_interval).first()
    if price is None:
        raise SubscriptionError(
            "interval_unavailable",
            "The selected billing interval is unavailable for the current plan version.",
            409,
        )

    other_active = (
        scope_subscriptions(customer, current_version.venue)
        .exclude(pk=prior.pk)
        .filter(current_or_scheduled_filter(now))
        .exists()
    )
    if other_active:
        raise SubscriptionError(
            "subscription_already_active",
            "Another active or scheduled subscription already exists for this scope.",
            409,
        )

    renewal_start = prior.ends_at if now < prior.ends_at else now
    start_utc, end_utc, tz_key = compute_validity_window(
        renewal_start, chosen_interval, venue=current_version.venue
    )
    initial_status = (
        Subscription.Status.SCHEDULED if start_utc > now else Subscription.Status.ACTIVE
    )
    agreed_amount = (
        0 if provenance == Subscription.Provenance.COMPLIMENTARY_GRANT else price.amount_minor
    )
    snapshot = build_terms_snapshot(current_version, price, tz_key)
    snapshot["agreedAmountMinor"] = agreed_amount

    renewed = Subscription(
        reference="SUB-" + uuid4().hex[:31].upper(),
        customer=customer,
        plan=current_version.plan,
        plan_version=current_version,
        venue=current_version.venue,
        interval=chosen_interval,
        currency=price.currency,
        agreed_amount_minor=agreed_amount,
        terms_snapshot=snapshot,
        starts_at=start_utc,
        ends_at=end_utc,
        status=initial_status,
        provenance=provenance,
        order_reference=(order_reference or "").strip(),
        renewed_from=prior,
    )
    renewed.full_clean()
    renewed.save(force_insert=True)

    if req_record:
        SubscriptionRequest.objects.create(**req_record, subscription=renewed)

    if provenance == Subscription.Provenance.COMPLIMENTARY_GRANT:
        audit_subscription_action(
            actor,
            renewed,
            f"Granted complimentary renewal {renewed.reference} from {prior.reference}.",
        )

    return renewed, False


def _lock_managed_subscription(reference, actor):
    if actor is None or not actor.is_authenticated:
        raise PermissionDenied("Active verified platform superadmin authority is required.")
    meta = Subscription.objects.only("customer_id").filter(reference=reference).first()
    if meta is None:
        raise SubscriptionError("subscription_not_found", "Subscription unavailable.", 404)
    current = lock_accounts(actor.pk, meta.customer_id).get(actor.pk)
    if current is None or not can_manage_catalogue(current):
        raise PermissionDenied("Active verified platform superadmin authority is required.")
    return Subscription.objects.select_for_update().get(pk=meta.pk), current


@committed_subscription_op
def suspend_subscription(*, subscription_reference, reason, actor):
    sub, actor = _lock_managed_subscription(subscription_reference, actor)
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise SubscriptionError("reason_required", "Enter a suspension reason.", 400)

    now = timezone.now()
    effective = resolve_subscription_status(sub, at=now)
    if effective not in (Subscription.Status.ACTIVE, Subscription.Status.SCHEDULED):
        raise SubscriptionError(
            "invalid_transition",
            "Only active or scheduled subscriptions can be suspended.",
            409,
        )

    sub.status = Subscription.Status.SUSPENDED
    sub.suspended_at = now
    sub.suspension_reason = clean_reason[:200]
    sub.save(update_fields=["status", "suspended_at", "suspension_reason", "updated_at"])
    audit_subscription_action(actor, sub, f"Suspended subscription {sub.reference}: {sub.suspension_reason}")
    return sub


@committed_subscription_op
def unsuspend_subscription(*, subscription_reference, actor):
    sub, actor = _lock_managed_subscription(subscription_reference, actor)
    if sub.status != Subscription.Status.SUSPENDED:
        raise SubscriptionError("invalid_transition", "Only a suspended subscription can be restored.", 409)

    now = timezone.now()
    if now < sub.ends_at and scope_subscriptions(sub.customer, sub.venue).filter(
        current_or_scheduled_filter(max(now, sub.starts_at)), starts_at__lt=sub.ends_at,
    ).exists():
        raise SubscriptionError("subscription_already_active", "Another subscription overlaps this validity window.", 409)
    if now >= sub.ends_at:
        sub.status = Subscription.Status.EXPIRED
    elif now < sub.starts_at:
        sub.status = Subscription.Status.SCHEDULED
    else:
        sub.status = Subscription.Status.ACTIVE

    sub.suspended_at = None
    sub.suspension_reason = ""
    sub.save(update_fields=["status", "suspended_at", "suspension_reason", "updated_at"])
    audit_subscription_action(actor, sub, f"Restored suspended subscription {sub.reference} to {sub.status}.")
    return sub


@committed_subscription_op
def cancel_subscription(*, subscription_reference, reason, actor):
    sub, actor = _lock_managed_subscription(subscription_reference, actor)
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise SubscriptionError("reason_required", "Enter a cancellation reason.", 400)

    now = timezone.now()
    effective = resolve_subscription_status(sub, at=now)
    if effective in (Subscription.Status.CANCELLED, Subscription.Status.EXPIRED):
        raise SubscriptionError(
            "invalid_transition",
            "Expired or already cancelled subscriptions cannot be cancelled.",
            409,
        )

    return _cancel_locked_subscription(sub, clean_reason, actor, now)


def terminate_refunded_subscription_in_tx(subscription, refund, actor):
    from commerce.models import AdjustmentDocument, RefundEvidence

    if not connection.in_atomic_block:
        raise RuntimeError("Refund entitlement termination requires an active transaction.")
    if not AdjustmentDocument.objects.filter(refund=refund, original_invoice__subscription=subscription,
                                             evidence__status=RefundEvidence.Status.VERIFIED).exists():
        raise SubscriptionError("refund_entitlement_conflict", "Verified refund linkage is unavailable.", 409)
    now = timezone.now()
    if now >= subscription.ends_at or resolve_subscription_status(subscription, at=now) in (
        Subscription.Status.CANCELLED, Subscription.Status.EXPIRED,
    ):
        return False
    _cancel_locked_subscription(subscription, f"Verified full membership refund {refund.reference}.", actor, now)
    return True


def _cancel_locked_subscription(sub, clean_reason, actor, now):

    sub.status = Subscription.Status.CANCELLED
    sub.cancelled_at = now
    sub.cancellation_reason = clean_reason[:200]
    sub.suspended_at = None
    sub.suspension_reason = ""
    sub.save(
        update_fields=[
            "status",
            "cancelled_at",
            "cancellation_reason",
            "suspended_at",
            "suspension_reason",
            "updated_at",
        ]
    )
    audit_subscription_action(actor, sub, f"Cancelled subscription {sub.reference}: {sub.cancellation_reason}")
    return sub
