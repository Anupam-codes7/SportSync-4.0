import hashlib
import json
from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from accounts.security import active_roles, is_privileged, lock_accounts, venue_is_allowed
from catalogue.models import Venue
from config.mysql_transactions import mysql_transaction
from memberships.models import MembershipPlan, MembershipPlanVersion, MembershipPrice
from memberships.service import can_manage_catalogue
from memberships.subscription_service import customer_eligible

from .models import LEAD_STAFF_ROLES, MembershipLead, MembershipOrder, OrderRequest
from .tax import TaxConfigurationError, calculate_inclusive_tax, resolve_and_lock_tax_profile

ORDER_CREATOR_ROLES = (VenueRoleAssignment.Role.SALES, VenueRoleAssignment.Role.ADMIN)
LEAD_ASSIGNER_ROLES = (VenueRoleAssignment.Role.ADMIN,)


class CommerceError(Exception):
    def __init__(self, code, message, status=400, *, fields=None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.fields = fields


committed_commerce_op = mysql_transaction(lambda: CommerceError("commerce_busy", "Commerce services are busy. Try again.", 503))


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def audit_commerce_action(actor, instance, message):
    if actor is None:
        return
    LogEntry.objects.create(
        user=actor,
        content_type=ContentType.objects.get_for_model(instance),
        object_id=str(instance.pk),
        object_repr=str(instance),
        action_flag=CHANGE,
        change_message=message,
    )


def order_expiry_delta():
    return timedelta(hours=24)


def _eligible_customer(customer):
    if customer is None:
        raise CommerceError("customer_not_found", "Customer account unavailable.", 404)
    if not customer_eligible(customer):
        raise CommerceError(
            "customer_required",
            "An active, email-verified customer account is required.",
            403,
        )
    return customer


def _lock_eligible_customer(customer_id):
    return _eligible_customer(lock_accounts(customer_id).get(customer_id))


def _resolve_plan_offer(plan_slug, interval, *, originating_venue=None, plan_version_number=None):
    if interval not in (MembershipPrice.Interval.MONTHLY, MembershipPrice.Interval.ANNUAL):
        raise CommerceError(
            "invalid_interval",
            "Choose a valid billing interval (monthly or annual).",
            400,
            fields={"interval": ["Choose monthly or annual."]},
        )

    plan = MembershipPlan.objects.select_for_update().filter(slug=plan_slug).first()
    if plan is None:
        raise CommerceError("plan_not_found", "Membership plan unavailable.", 404)

    if not settings.IDENTITY_LOCAL_ENABLED and plan.is_synthetic:
        raise CommerceError("plan_not_found", "Membership plan unavailable.", 404)

    version_qs = MembershipPlanVersion.objects.select_related("plan", "venue").filter(
        plan=plan,
        state=MembershipPlanVersion.State.PUBLISHED,
    )
    if plan_version_number is not None:
        version_qs = version_qs.filter(number=plan_version_number)
    version = version_qs.first()
    if version is None:
        raise CommerceError(
            "plan_version_unavailable",
            "This membership plan version is no longer available for purchase.",
            409,
        )
    if not version.accepts_new_purchases:
        raise CommerceError(
            "plan_not_purchasable",
            "This membership plan is not currently accepting new purchases.",
            409,
        )

    if version.venue_id is not None:
        scoped_venue = version.venue
        if not scoped_venue.is_published or (scoped_venue.is_synthetic and not settings.IDENTITY_LOCAL_ENABLED):
            raise CommerceError("venue_unavailable", "The scoped venue for this plan is unavailable.", 409)
        if originating_venue is not None and originating_venue.pk != scoped_venue.pk:
            raise CommerceError(
                "venue_scope_mismatch",
                "This membership plan is scoped to a different venue.",
                409,
            )
    elif originating_venue is not None:
        if not originating_venue.is_published or (originating_venue.is_synthetic and not settings.IDENTITY_LOCAL_ENABLED):
            raise CommerceError("venue_unavailable", "Selected venue is unavailable.", 409)

    price = MembershipPrice.objects.filter(
        version=version,
        interval=interval,
        currency="INR",
    ).first()
    if price is None:
        raise CommerceError(
            "price_unavailable",
            "Selected billing interval is not available on this plan version.",
            409,
        )
    return plan, version, price


def _build_order_terms_snapshot(version, price, originating_venue):
    benefits = [
        {
            "kind": b.kind,
            "status": b.status,
            "name": b.name,
            "description": b.description,
            "discountBps": b.discount_bps,
        }
        for b in version.benefits.all().order_by("display_order", "kind")
    ]
    return {
        "planSlug": version.plan.slug,
        "versionNumber": version.number,
        "name": version.name,
        "tier": version.tier,
        "appearance": version.appearance,
        "isSynthetic": bool(version.plan.is_synthetic),
        "planScope": (
            {"type": "venue", "venue": {"slug": version.venue.slug, "name": version.venue.name}}
            if version.venue_id
            else {"type": "global", "venue": None}
        ),
        "originatingVenue": (
            {"slug": originating_venue.slug, "name": originating_venue.name}
            if originating_venue is not None
            else None
        ),
        "interval": price.interval,
        "currency": price.currency,
        "publishedGrossAmountMinor": price.amount_minor,
        "benefits": benefits,
    }


def _check_order_idempotency(customer, actor, operation, key, canonical_payload):
    if not key:
        return None, None
    identity = {
        "customer": customer,
        "actor": actor,
        "operation": operation,
        "key_digest": digest(key),
    }
    payload_digest = digest(json.dumps(canonical_payload, sort_keys=True))
    existing = (
        OrderRequest.objects.select_related(
            "order",
            "order__customer",
            "order__plan",
            "order__plan_version",
            "order__price",
            "order__tax_profile",
            "order__plan_venue",
            "order__originating_venue",
            "order__lead",
            "order__created_by",
            "order__cancelled_by",
        )
        .filter(**identity)
        .first()
    )
    if existing:
        if existing.customer_id != customer.pk or existing.actor_id != actor.pk:
            raise CommerceError("order_not_found", "Order unavailable.", 404)
        if existing.payload_digest != payload_digest:
            raise CommerceError(
                "idempotency_conflict",
                "This idempotency key was already used with different request details.",
                409,
            )
    return identity | {"payload_digest": payload_digest}, existing


def _create_order_locked(
    *,
    customer,
    actor,
    provenance,
    plan_slug,
    interval,
    originating_venue=None,
    plan_version_number=None,
    lead_reference="",
    idempotency_key="",
):
    canonical_payload = {
        "customerId": customer.pk,
        "actorId": actor.pk,
        "provenance": provenance,
        "planSlug": plan_slug,
        "planVersionNumber": plan_version_number,
        "interval": interval,
        "originatingVenueSlug": originating_venue.slug if originating_venue else None,
        "leadReference": lead_reference or None,
    }
    req_data, existing_req = _check_order_idempotency(
        customer, actor, OrderRequest.Operation.CREATE, idempotency_key, canonical_payload
    )
    if existing_req is not None:
        return existing_req.order, True

    plan, version, price = _resolve_plan_offer(
        plan_slug,
        interval,
        originating_venue=originating_venue,
        plan_version_number=plan_version_number,
    )
    effective_tax_venue = originating_venue or version.venue
    try:
        tax_profile = resolve_and_lock_tax_profile(effective_tax_venue)
        base_minor, tax_minor, total_minor, tax_snapshot = calculate_inclusive_tax(
            price.amount_minor,
            tax_profile,
            plan_is_synthetic=plan.is_synthetic,
        )
    except TaxConfigurationError as error:
        raise CommerceError(error.code, str(error), error.status) from None

    lead = None
    if lead_reference:
        lead = (
            MembershipLead.objects.select_for_update()
            .filter(reference=lead_reference)
            .first()
        )
        if lead is None or originating_venue is None or lead.venue_id != originating_venue.pk:
            raise CommerceError("lead_not_found", "Membership lead unavailable for this venue.", 404)
        if lead.status in (MembershipLead.Status.CONVERTED, MembershipLead.Status.CLOSED_LOST):
            raise CommerceError(
                "lead_not_eligible",
                "This lead is already closed or converted and cannot initiate a new order.",
                409,
            )
        if lead.customer_id is not None and lead.customer_id != customer.pk:
            raise CommerceError(
                "lead_customer_mismatch",
                "This lead belongs to a different customer account.",
                409,
            )

    now = timezone.now()
    expires_at = now + order_expiry_delta()
    terms_snapshot = _build_order_terms_snapshot(version, price, originating_venue)

    order = MembershipOrder(
        reference="ORD-" + uuid4().hex[:30].upper(),
        customer=customer,
        plan_venue=version.venue,
        originating_venue=originating_venue,
        plan=plan,
        plan_version=version,
        price=price,
        tax_profile=tax_profile,
        lead=lead,
        created_by=actor,
        provenance=provenance,
        status=MembershipOrder.Status.PENDING_PAYMENT,
        interval=price.interval,
        currency=price.currency,
        gross_amount_minor=price.amount_minor,
        base_amount_minor=base_minor,
        tax_amount_minor=tax_minor,
        total_amount_minor=total_minor,
        terms_snapshot=terms_snapshot,
        tax_snapshot=tax_snapshot,
        expires_at=expires_at,
        created_at=now,
    )
    order.save()

    if lead is not None:
        update_fields = ["status", "updated_at"]
        lead.status = MembershipLead.Status.ORDER_INITIATED
        if lead.customer_id is None:
            lead.customer = customer
            update_fields.append("customer")
        models.Model.save(lead, update_fields=update_fields)
        audit_commerce_action(actor, lead, f"Initiated pending order {order.reference} from lead.")

    if req_data is not None:
        OrderRequest.objects.create(order=order, **req_data)

    return order, False


@committed_commerce_op
def create_customer_order(
    *,
    customer_id,
    plan_slug,
    interval,
    venue_slug="",
    plan_version_number=None,
    idempotency_key="",
):
    customer = _lock_eligible_customer(customer_id)
    originating_venue = None
    if venue_slug:
        originating_venue = Venue.objects.filter(slug=venue_slug).first()
        if originating_venue is None:
            raise CommerceError("venue_not_found", "Venue unavailable.", 404)

    return _create_order_locked(
        customer=customer,
        actor=customer,
        provenance=MembershipOrder.Provenance.CUSTOMER_CHECKOUT,
        plan_slug=plan_slug,
        interval=interval,
        originating_venue=originating_venue,
        plan_version_number=plan_version_number,
        idempotency_key=idempotency_key,
    )


def _authorize_staff_venue(actor, venue_slug, allowed_roles):
    if not (actor and actor.is_authenticated and actor.is_active and actor.email_verified_at is not None):
        raise CommerceError("authentication_required", "Verified staff authentication is required.", 403)
    venue = Venue.objects.filter(slug=venue_slug).first()
    if venue is None:
        raise CommerceError("venue_not_found", "Venue unavailable.", 404)
    if not venue_is_allowed(actor, venue, allowed_roles):
        raise CommerceError("venue_not_found", "Venue unavailable.", 404)
    return venue


@committed_commerce_op
def create_staff_assisted_order(
    *,
    actor_id,
    customer_id,
    venue_slug,
    plan_slug,
    interval,
    plan_version_number=None,
    lead_reference="",
    idempotency_key="",
):
    accounts = lock_accounts(actor_id, customer_id)
    actor = accounts.get(actor_id)
    if actor is None or not (actor.is_authenticated and actor.is_active and actor.email_verified_at is not None):
        raise CommerceError("authentication_required", "Verified staff authentication is required.", 403)

    venue = Venue.objects.filter(slug=venue_slug).first()
    if venue is None:
        raise CommerceError("venue_not_found", "Venue unavailable.", 404)

    # Receptionists cannot create commercial orders.
    if not actor.is_superuser:
        if active_roles(actor).filter(venue=venue, role=VenueRoleAssignment.Role.RECEPTION).exists() and not active_roles(
            actor
        ).filter(venue=venue, role__in=ORDER_CREATOR_ROLES).exists():
            raise CommerceError(
                "staff_order_forbidden",
                "Receptionists cannot create commercial orders.",
                403,
            )
        if not venue_is_allowed(actor, venue, ORDER_CREATOR_ROLES):
            raise CommerceError("venue_not_found", "Venue unavailable.", 404)

    customer = _eligible_customer(accounts.get(customer_id))
    order, replayed = _create_order_locked(
        customer=customer,
        actor=actor,
        provenance=MembershipOrder.Provenance.STAFF_ASSISTED,
        plan_slug=plan_slug,
        interval=interval,
        originating_venue=venue,
        plan_version_number=plan_version_number,
        lead_reference=lead_reference,
        idempotency_key=idempotency_key,
    )
    if not replayed:
        audit_commerce_action(actor, order, f"Created staff-assisted pending order at {venue.slug}.")
    return order, replayed


def _revert_lead_if_unencumbered(lead_id, *, now):
    if not lead_id:
        return
    lead = MembershipLead.objects.select_for_update().filter(pk=lead_id).first()
    if lead is None or lead.status != MembershipLead.Status.ORDER_INITIATED:
        return
    has_other_active_pending = MembershipOrder.objects.filter(
        lead=lead,
        status=MembershipOrder.Status.PENDING_PAYMENT,
        expires_at__gt=now,
    ).exists()
    if not has_other_active_pending:
        lead.status = MembershipLead.Status.QUALIFIED
        models.Model.save(lead, update_fields=["status", "updated_at"])


@committed_commerce_op
def cancel_order(*, order_reference, actor_id, reason="", idempotency_key=""):
    order_meta = MembershipOrder.objects.only("customer_id").filter(reference=order_reference).first()
    if order_meta is None:
        raise CommerceError("order_not_found", "Order unavailable.", 404)
    accounts = lock_accounts(actor_id, order_meta.customer_id)
    actor = accounts.get(actor_id)
    if actor is None or not (actor.is_authenticated and actor.is_active and actor.email_verified_at is not None):
        raise CommerceError("authentication_required", "Verified authentication is required.", 403)

    customer = accounts[order_meta.customer_id]
    order = MembershipOrder.objects.select_for_update().get(pk=order_meta.pk)

    is_owner = customer_eligible(actor) and order.customer_id == actor.pk
    is_superadmin = bool(actor.is_superuser and actor.is_staff)
    venue = order.originating_venue or order.plan_venue
    is_venue_order_staff = bool(venue and venue_is_allowed(actor, venue, ORDER_CREATOR_ROLES))

    if not (is_owner or is_superadmin or is_venue_order_staff):
        raise CommerceError("order_not_found", "Order unavailable.", 404)

    clean_reason = (reason or "").strip()
    if not is_owner and not clean_reason:
        raise CommerceError(
            "cancellation_reason_required",
            "Staff and administrators must provide a cancellation reason.",
            400,
            fields={"reason": ["Enter a cancellation reason."]},
        )

    canonical_payload = {
        "orderReference": order.reference,
        "actorId": actor.pk,
        "reason": clean_reason,
    }
    req_data, existing_req = _check_order_idempotency(
        customer, actor, OrderRequest.Operation.CANCEL, idempotency_key, canonical_payload
    )
    if existing_req is not None:
        return existing_req.order, True

    now = timezone.now()
    effective = order.effective_status(at=now)
    if effective == MembershipOrder.Status.CANCELLED:
        if req_data is not None:
            OrderRequest.objects.create(order=order, **req_data)
        return order, True

    if effective == MembershipOrder.Status.EXPIRED:
        raise CommerceError(
            "order_expired",
            "Expired orders cannot be cancelled or revived.",
            409,
        )
    if effective != MembershipOrder.Status.PENDING_PAYMENT:
        raise CommerceError("order_not_pending", "Only pending orders can be cancelled.", 409)

    order.status = MembershipOrder.Status.CANCELLED
    order.cancelled_at = now
    order.cancelled_by = actor
    order.cancellation_reason = clean_reason[:200]
    models.Model.save(
        order,
        update_fields=["status", "cancelled_at", "cancelled_by", "cancellation_reason", "updated_at"],
    )

    _revert_lead_if_unencumbered(order.lead_id, now=now)

    if req_data is not None:
        OrderRequest.objects.create(order=order, **req_data)

    if not is_owner:
        audit_commerce_action(actor, order, f"Cancelled pending order: {order.cancellation_reason}")

    return order, False


def expire_locked_order(order, moment):
    if order.status != MembershipOrder.Status.PENDING_PAYMENT or moment < order.expires_at:
        return False
    order.status = MembershipOrder.Status.EXPIRED
    models.Model.save(order, update_fields=["status", "updated_at"])
    _revert_lead_if_unencumbered(order.lead_id, now=moment)
    return True


@committed_commerce_op
def _expire_one(order_id, customer_id, moment):
    lock_accounts(customer_id)
    order = MembershipOrder.objects.select_for_update().get(pk=order_id)
    return expire_locked_order(order, moment)


def expire_overdue_orders(*, at=None):
    moment = at or timezone.now()
    overdue = list(MembershipOrder.objects.filter(status=MembershipOrder.Status.PENDING_PAYMENT, expires_at__lte=moment)
                   .values_list("pk", "customer_id"))
    return sum(_expire_one(order_id, customer_id, moment) for order_id, customer_id in overdue)


def _validate_assignee(actor, venue, assigned_to_id):
    if assigned_to_id is None:
        return None
    assignee = get_user_model().objects.filter(pk=assigned_to_id).first()
    if assignee is None or not assignee.is_active or assignee.email_verified_at is None:
        raise CommerceError("invalid_assignee", "Assigned staff member is unavailable.", 400)

    has_venue_role = VenueRoleAssignment.objects.filter(
        user=assignee,
        venue=venue,
        role__in=LEAD_STAFF_ROLES,
        revoked_at__isnull=True,
    ).exists()
    if not has_venue_role:
        raise CommerceError(
            "invalid_assignee",
            "Assigned staff member must hold an active role at this venue.",
            400,
        )

    can_assign_others = can_manage_catalogue(actor) or venue_is_allowed(actor, venue, LEAD_ASSIGNER_ROLES)
    if not can_assign_others and assignee.pk != actor.pk:
        raise CommerceError(
            "assignment_forbidden",
            "Only venue administrators can assign leads to other staff members.",
            403,
        )
    return assignee


@committed_commerce_op
def create_lead(
    *,
    actor_id,
    venue_slug,
    customer_id=None,
    prospect_name="",
    prospect_email="",
    prospect_phone="",
    interested_plan_slug="",
    preferred_interval="",
    assigned_to_id=None,
    follow_up_at=None,
    notes="",
):
    actor = lock_accounts(actor_id, customer_id, assigned_to_id).get(actor_id)
    venue = _authorize_staff_venue(actor, venue_slug, LEAD_STAFF_ROLES)

    customer = None
    if customer_id is not None:
        customer = get_user_model().objects.filter(pk=customer_id).first()
        if customer is None or not customer_eligible(customer):
            raise CommerceError("customer_not_found", "Registered customer account unavailable.", 404)

    interested_plan = None
    if interested_plan_slug:
        interested_plan = MembershipPlan.objects.filter(slug=interested_plan_slug).first()
        if interested_plan is None:
            raise CommerceError("plan_not_found", "Interested membership plan unavailable.", 404)

    assignee = _validate_assignee(actor, venue, assigned_to_id)

    lead = MembershipLead(
        reference="LEAD-" + uuid4().hex[:30].upper(),
        venue=venue,
        customer=customer,
        prospect_name=(prospect_name or "").strip(),
        prospect_email=(prospect_email or "").strip().lower(),
        prospect_phone=(prospect_phone or "").strip(),
        interested_plan=interested_plan,
        preferred_interval=preferred_interval or "",
        status=MembershipLead.Status.NEW,
        assigned_to=assignee,
        created_by=actor,
        follow_up_at=follow_up_at,
        notes=(notes or "").strip()[:2000],
    )
    lead.full_clean()
    lead.save(force_insert=True)
    audit_commerce_action(actor, lead, f"Created membership lead at {venue.slug}.")
    return lead


@committed_commerce_op
def update_lead(
    *,
    lead_reference,
    actor_id,
    status=None,
    assigned_to_id="__unset__",
    follow_up_at="__unset__",
    notes=None,
):
    actor = lock_accounts(actor_id, assigned_to_id if assigned_to_id != "__unset__" else None).get(actor_id)
    if actor is None or not (actor.is_authenticated and actor.is_active and actor.email_verified_at is not None):
        raise CommerceError("authentication_required", "Verified staff authentication is required.", 403)

    lead = (
        MembershipLead.objects.select_for_update()
        .filter(reference=lead_reference)
        .first()
    )
    if lead is None or not venue_is_allowed(actor, lead.venue, LEAD_STAFF_ROLES):
        raise CommerceError("lead_not_found", "Membership lead unavailable.", 404)

    if lead.status == MembershipLead.Status.CONVERTED:
        raise CommerceError("lead_converted", "Converted leads are retained as financial history.", 409)

    if status is not None:
        if status == MembershipLead.Status.CONVERTED:
            raise CommerceError(
                "conversion_requires_verified_payment",
                "Leads convert only upon verified payment.",
                409,
            )
        if status not in (
            MembershipLead.Status.NEW,
            MembershipLead.Status.CONTACTED,
            MembershipLead.Status.QUALIFIED,
            MembershipLead.Status.ORDER_INITIATED,
            MembershipLead.Status.CLOSED_LOST,
        ):
            raise CommerceError("invalid_status", "Unsupported lead status.", 400)
        lead.status = status

    if assigned_to_id != "__unset__":
        lead.assigned_to = _validate_assignee(actor, lead.venue, assigned_to_id)

    if follow_up_at != "__unset__":
        lead.follow_up_at = follow_up_at

    if notes is not None:
        lead.notes = notes.strip()[:2000]

    lead.full_clean()
    lead.save()
    audit_commerce_action(actor, lead, f"Updated membership lead ({lead.status}).")
    return lead
