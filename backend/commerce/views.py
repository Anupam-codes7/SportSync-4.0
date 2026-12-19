import re
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from accounts.security import active_roles, api_error, rate_limit
from accounts.views import InvalidInput, endpoint
from catalogue.models import Venue
from memberships.subscription_service import customer_eligible

from .models import LEAD_STAFF_ROLES, MembershipLead, MembershipOrder
from .service import (
    CommerceError,
    cancel_order,
    create_customer_order,
    create_lead,
    create_staff_assisted_order,
    update_lead,
)

ORDER_REF_RE = re.compile(r"\AORD-[0-9A-F]{30}\Z")
LEAD_REF_RE = re.compile(r"\ALEAD-[0-9A-F]{30}\Z")
IDEMPOTENCY_KEY_RE = re.compile(r"\A[A-Za-z0-9._:-]{8,128}\Z")


def _local_iso(dt, tz_name):
    if dt is None:
        return None
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo(settings.TIME_ZONE)
    return dt.astimezone(tz).isoformat()


def order_payload(order, *, at=None):
    moment = at or timezone.now()
    effective = order.effective_status(at=moment)
    tz_name = (
        order.originating_venue.time_zone
        if order.originating_venue_id
        else (order.plan_venue.time_zone if order.plan_venue_id else settings.TIME_ZONE)
    )
    cancelled = effective == MembershipOrder.Status.CANCELLED
    return {
        "reference": order.reference,
        "status": effective,
        "provenance": order.provenance,
        "customer": {
            "id": order.customer_id,
            "email": order.customer.email,
        },
        "initiatedBy": {
            "id": order.created_by_id,
            "email": order.created_by.email,
        },
        "plan": {
            "slug": order.plan.slug,
            "version": order.plan_version.number,
            "name": (order.terms_snapshot or {}).get("name", order.plan_version.name),
            "tier": (order.terms_snapshot or {}).get("tier", order.plan_version.tier),
        },
        "planScope": (
            {"type": "venue", "venue": {"slug": order.plan_venue.slug, "name": order.plan_venue.name}}
            if order.plan_venue_id
            else {"type": "global", "venue": None}
        ),
        "originatingVenue": (
            {"slug": order.originating_venue.slug, "name": order.originating_venue.name}
            if order.originating_venue_id
            else None
        ),
        "leadReference": order.lead.reference if order.lead_id else None,
        "interval": order.interval,
        "currency": order.currency,
        "grossAmountMinor": order.gross_amount_minor,
        "baseAmountMinor": order.base_amount_minor,
        "taxAmountMinor": order.tax_amount_minor,
        "totalAmountMinor": order.total_amount_minor,
        "taxSnapshot": order.tax_snapshot,
        "termsSnapshot": order.terms_snapshot,
        "timeZone": tz_name,
        "createdAt": order.created_at.isoformat(),
        "localCreatedAt": _local_iso(order.created_at, tz_name),
        "expiresAt": order.expires_at.isoformat(),
        "paidAt": order.paid_at.isoformat() if order.paid_at else None,
        "localExpiresAt": _local_iso(order.expires_at, tz_name),
        "cancelledAt": order.cancelled_at.isoformat() if cancelled and order.cancelled_at else None,
        "cancellationReason": order.cancellation_reason if cancelled else "",
    }


def lead_payload(lead):
    tz_name = lead.venue.time_zone if lead.venue_id else settings.TIME_ZONE
    return {
        "reference": lead.reference,
        "venue": {"slug": lead.venue.slug, "name": lead.venue.name},
        "status": lead.status,
        "customer": (
            {"id": lead.customer_id, "email": lead.customer.email}
            if lead.customer_id
            else None
        ),
        "prospect": {
            "name": lead.prospect_name,
            "email": lead.prospect_email,
            "phone": lead.prospect_phone,
        },
        "interestedPlanSlug": lead.interested_plan.slug if lead.interested_plan_id else None,
        "preferredInterval": lead.preferred_interval or None,
        "assignedTo": (
            {"id": lead.assigned_to_id, "email": lead.assigned_to.email}
            if lead.assigned_to_id
            else None
        ),
        "followUpAt": lead.follow_up_at.isoformat() if lead.follow_up_at else None,
        "localFollowUpAt": _local_iso(lead.follow_up_at, tz_name),
        "notes": lead.notes,
        "createdAt": lead.created_at.isoformat(),
        "updatedAt": lead.updated_at.isoformat(),
    }


def _read_idempotency_key(request):
    key = (request.headers.get("Idempotency-Key") or "").strip()
    if key and not IDEMPOTENCY_KEY_RE.match(key):
        raise InvalidInput({"Idempotency-Key": ["Use 8 to 128 URL-safe characters."]})
    return key


def _handle_commerce_error(error):
    return api_error(error.code, str(error), error.status, fields=error.fields)


def _str_field(payload, name, *, required=False, max_len=200):
    val = payload.get(name, "")
    if val is None:
        val = ""
    if not isinstance(val, str):
        raise InvalidInput({name: ["Enter text."]})
    cleaned = val.strip()
    if required and not cleaned:
        raise InvalidInput({name: ["This field is required."]})
    if len(cleaned) > max_len:
        raise InvalidInput({name: [f"Maximum {max_len} characters."]})
    return cleaned


def _int_field(payload, name, *, required=False):
    if name not in payload or payload[name] is None:
        if required:
            raise InvalidInput({name: ["This field is required."]})
        return None
    val = payload[name]
    if type(val) is not int or val < 1:
        raise InvalidInput({name: ["Enter a positive integer."]})
    return val


@endpoint("GET", "POST", fields=("planSlug", "interval", "venueSlug", "planVersion"), verified=True)
def customer_orders(request, payload):
    if not customer_eligible(request.user):
        return api_error("customer_required", "A verified customer account is required.", 403)

    if request.method == "GET":
        qs = (
            MembershipOrder.objects.filter(customer=request.user)
            .select_related(
                "customer",
                "created_by",
                "plan",
                "plan_version",
                "plan_venue",
                "originating_venue",
                "lead",
            )
            .order_by("-created_at", "-id")[:50]
        )
        now = timezone.now()
        items = [order_payload(o, at=now) for o in qs]
        return JsonResponse({"orders": items, "count": len(items)})

    retry_after = rate_limit(request, "commerce.order.create", str(request.user.pk), account_limit=12, ip_limit=40)
    if retry_after:
        return api_error("rate_limited", "Too many order attempts. Try again later.", 429, retry_after=retry_after)

    idem_key = _read_idempotency_key(request)
    plan_slug = _str_field(payload, "planSlug", required=True, max_len=50).lower()
    interval = _str_field(payload, "interval", required=True, max_len=12).lower()
    venue_slug = _str_field(payload, "venueSlug", required=False, max_len=50).lower()
    version_num = _int_field(payload, "planVersion", required=False)

    try:
        order, replayed = create_customer_order(
            customer_id=request.user.pk,
            plan_slug=plan_slug,
            interval=interval,
            venue_slug=venue_slug,
            plan_version_number=version_num,
            idempotency_key=idem_key,
        )
    except CommerceError as error:
        return _handle_commerce_error(error)

    response = JsonResponse({"order": order_payload(order)}, status=200 if replayed else 201)
    if replayed:
        response["Idempotent-Replay"] = "true"
    return response


@endpoint("GET", verified=True)
def customer_order_detail(request, payload, reference):
    if not customer_eligible(request.user):
        return api_error("customer_required", "A verified customer account is required.", 403)
    if not ORDER_REF_RE.match(reference):
        return api_error("order_not_found", "Order unavailable.", 404)

    order = (
        MembershipOrder.objects.filter(reference=reference, customer=request.user)
        .select_related(
            "customer",
            "created_by",
            "plan",
            "plan_version",
            "plan_venue",
            "originating_venue",
            "lead",
        )
        .first()
    )
    if order is None:
        return api_error("order_not_found", "Order unavailable.", 404)
    return JsonResponse({"order": order_payload(order)})


@endpoint("POST", fields=("reason",), verified=True)
def customer_order_cancel(request, payload, reference):
    if not customer_eligible(request.user):
        return api_error("customer_required", "A verified customer account is required.", 403)
    if not ORDER_REF_RE.match(reference):
        return api_error("order_not_found", "Order unavailable.", 404)

    retry_after = rate_limit(request, "commerce.order.cancel", str(request.user.pk), account_limit=20, ip_limit=60)
    if retry_after:
        return api_error("rate_limited", "Too many cancellation requests. Try again later.", 429, retry_after=retry_after)

    idem_key = _read_idempotency_key(request)
    reason = _str_field(payload, "reason", required=False, max_len=200)

    try:
        order, replayed = cancel_order(
            order_reference=reference,
            actor_id=request.user.pk,
            reason=reason,
            idempotency_key=idem_key,
        )
    except CommerceError as error:
        return _handle_commerce_error(error)

    response = JsonResponse({"order": order_payload(order)}, status=200)
    if replayed:
        response["Idempotent-Replay"] = "true"
    return response


def _authorized_staff_venues(user, allowed_roles):
    if not (user.is_authenticated and user.is_active and user.email_verified_at is not None):
        return None
    if user.is_superuser and user.is_staff:
        return Venue.objects.all()
    venue_ids = active_roles(user).filter(role__in=allowed_roles).values_list("venue_id", flat=True)
    return Venue.objects.filter(pk__in=venue_ids)


@endpoint(
    "GET",
    "POST",
    fields=(
        "venueSlug",
        "customerId",
        "prospectName",
        "prospectEmail",
        "prospectPhone",
        "interestedPlanSlug",
        "preferredInterval",
        "assignedToId",
        "followUpAt",
        "notes",
    ),
    verified=True,
)
def sales_leads(request, payload):
    allowed_venues = _authorized_staff_venues(request.user, LEAD_STAFF_ROLES)
    if allowed_venues is None or (not request.user.is_superuser and not allowed_venues.exists()):
        return api_error("staff_required", "Authorized venue staff access is required.", 403)

    if request.method == "GET":
        venue_slug = (request.GET.get("venue") or "").strip().lower()
        qs = MembershipLead.objects.filter(venue__in=allowed_venues).select_related(
            "venue", "customer", "assigned_to", "interested_plan"
        )
        if venue_slug:
            venue = allowed_venues.filter(slug=venue_slug).first()
            if venue is None:
                return api_error("venue_not_found", "Venue unavailable.", 404)
            qs = qs.filter(venue=venue)
        leads = [lead_payload(item) for item in qs.order_by("-updated_at", "-id")[:50]]
        return JsonResponse({"leads": leads, "count": len(leads)})

    retry_after = rate_limit(request, "commerce.lead.create", str(request.user.pk), account_limit=30, ip_limit=90)
    if retry_after:
        return api_error("rate_limited", "Too many lead requests. Try again later.", 429, retry_after=retry_after)

    venue_slug = _str_field(payload, "venueSlug", required=True, max_len=50).lower()
    customer_id = _int_field(payload, "customerId", required=False)
    prospect_name = _str_field(payload, "prospectName", required=False, max_len=160)
    prospect_email = _str_field(payload, "prospectEmail", required=False, max_len=254)
    prospect_phone = _str_field(payload, "prospectPhone", required=False, max_len=32)
    interested_plan_slug = _str_field(payload, "interestedPlanSlug", required=False, max_len=50).lower()
    preferred_interval = _str_field(payload, "preferredInterval", required=False, max_len=12).lower()
    assigned_to_id = _int_field(payload, "assignedToId", required=False)
    notes = _str_field(payload, "notes", required=False, max_len=2000)

    follow_up_raw = _str_field(payload, "followUpAt", required=False, max_len=40)
    follow_up_at = None
    if follow_up_raw:
        parsed = parse_datetime(follow_up_raw)
        if parsed is None or timezone.is_naive(parsed):
            raise InvalidInput({"followUpAt": ["Use an ISO-8601 timestamp with timezone."]})
        follow_up_at = parsed

    try:
        lead = create_lead(
            actor_id=request.user.pk,
            venue_slug=venue_slug,
            customer_id=customer_id,
            prospect_name=prospect_name,
            prospect_email=prospect_email,
            prospect_phone=prospect_phone,
            interested_plan_slug=interested_plan_slug,
            preferred_interval=preferred_interval,
            assigned_to_id=assigned_to_id,
            follow_up_at=follow_up_at,
            notes=notes,
        )
    except CommerceError as error:
        return _handle_commerce_error(error)

    return JsonResponse({"lead": lead_payload(lead)}, status=201)


@endpoint("GET", "PATCH", fields=("status", "assignedToId", "followUpAt", "notes"), verified=True)
def sales_lead_detail(request, payload, reference):
    allowed_venues = _authorized_staff_venues(request.user, LEAD_STAFF_ROLES)
    if allowed_venues is None or (not request.user.is_superuser and not allowed_venues.exists()):
        return api_error("staff_required", "Authorized venue staff access is required.", 403)
    if not LEAD_REF_RE.match(reference):
        return api_error("lead_not_found", "Membership lead unavailable.", 404)

    if request.method == "GET":
        lead = MembershipLead.objects.filter(reference=reference, venue__in=allowed_venues).first()
        return JsonResponse({"lead": lead_payload(lead)}) if lead else api_error("lead_not_found", "Membership lead unavailable.", 404)

    status = _str_field(payload, "status", required=False, max_len=20) if "status" in payload else None
    notes = _str_field(payload, "notes", required=False, max_len=2000) if "notes" in payload else None

    assigned_to_id = "__unset__"
    if "assignedToId" in payload:
        assigned_to_id = None if payload["assignedToId"] is None else _int_field(payload, "assignedToId", required=True)

    follow_up_at = "__unset__"
    if "followUpAt" in payload:
        if payload["followUpAt"] is None or payload["followUpAt"] == "":
            follow_up_at = None
        else:
            raw = _str_field(payload, "followUpAt", required=True, max_len=40)
            parsed = parse_datetime(raw)
            if parsed is None or timezone.is_naive(parsed):
                raise InvalidInput({"followUpAt": ["Use an ISO-8601 timestamp with timezone."]})
            follow_up_at = parsed

    try:
        lead = update_lead(
            lead_reference=reference,
            actor_id=request.user.pk,
            status=status,
            assigned_to_id=assigned_to_id,
            follow_up_at=follow_up_at,
            notes=notes,
        )
    except CommerceError as error:
        return _handle_commerce_error(error)

    return JsonResponse({"lead": lead_payload(lead)})


@endpoint("POST", fields=("email", "venueSlug"), verified=True)
def sales_customer_lookup(request, payload):
    allowed = _authorized_staff_venues(request.user, LEAD_STAFF_ROLES)
    venue = allowed.filter(slug=_str_field(payload, "venueSlug", required=True, max_len=50)).first() if allowed is not None else None
    if venue is None:
        return api_error("venue_not_found", "Venue unavailable.", 404)
    retry = rate_limit(request, "commerce.customer.lookup", str(request.user.pk), account_limit=24, ip_limit=80)
    if retry:
        return api_error("rate_limited", "Try again later.", 429, retry_after=retry)
    User = get_user_model()
    email = User.objects.normalize_email(_str_field(payload, "email", required=True, max_len=254))
    try:
        validate_email(email)
    except ValidationError:
        raise InvalidInput({"email": ["Enter a valid email address."]}) from None
    matches = User.objects.filter(email=email, is_active=True, email_verified_at__isnull=False)
    if not (request.user.is_staff and request.user.is_superuser):
        matches = matches.filter(
            Q(membership_leads__venue=venue) | Q(membership_orders__originating_venue=venue)
            | Q(membership_orders__originating_venue__isnull=True, membership_orders__plan_venue=venue)
            | Q(reservations__facility__venue=venue)
        ).distinct()
    customer = matches.first()
    if not customer_eligible(customer):
        return api_error("customer_not_found", "No eligible customer was found for this venue.", 404)
    return JsonResponse({"customer": {"id": customer.pk, "email": customer.email, "name": customer.get_full_name()}})


@endpoint("GET", verified=True)
def sales_order_detail(request, payload, reference):
    from .payments import visible_orders

    if not ORDER_REF_RE.fullmatch(reference):
        return api_error("order_not_found", "Order unavailable.", 404)
    try:
        order = visible_orders(request.user, staff=True).filter(reference=reference).first()
    except CommerceError as error:
        return _handle_commerce_error(error)
    return JsonResponse({"order": order_payload(order)}) if order else api_error("order_not_found", "Order unavailable.", 404)


@endpoint(
    "GET",
    "POST",
    fields=("customerId", "venueSlug", "planSlug", "interval", "planVersion", "leadReference"),
    verified=True,
)
def sales_orders(request, payload):
    allowed_venues = _authorized_staff_venues(request.user, LEAD_STAFF_ROLES)
    if allowed_venues is None or (not request.user.is_superuser and not allowed_venues.exists()):
        return api_error("staff_required", "Authorized venue staff access is required.", 403)

    if request.method == "GET":
        from .payments import visible_orders

        venue_slug = (request.GET.get("venue") or "").strip().lower()
        try:
            qs = visible_orders(request.user, staff=True)
        except CommerceError as error:
            return _handle_commerce_error(error)
        qs = qs.select_related(
            "customer",
            "created_by",
            "plan",
            "plan_version",
            "plan_venue",
            "originating_venue",
            "lead",
        )
        if venue_slug:
            venue = allowed_venues.filter(slug=venue_slug).first()
            if venue is None:
                return api_error("venue_not_found", "Venue unavailable.", 404)
            qs = qs.filter(Q(originating_venue=venue) | Q(originating_venue__isnull=True, plan_venue=venue))
        now = timezone.now()
        orders = [order_payload(item, at=now) for item in qs.order_by("-created_at", "-id")[:50]]
        return JsonResponse({"orders": orders, "count": len(orders)})

    retry_after = rate_limit(request, "commerce.sales_order.create", str(request.user.pk), account_limit=20, ip_limit=60)
    if retry_after:
        return api_error("rate_limited", "Too many order requests. Try again later.", 429, retry_after=retry_after)

    idem_key = _read_idempotency_key(request)
    customer_id = _int_field(payload, "customerId", required=True)
    venue_slug = _str_field(payload, "venueSlug", required=True, max_len=50).lower()
    plan_slug = _str_field(payload, "planSlug", required=True, max_len=50).lower()
    interval = _str_field(payload, "interval", required=True, max_len=12).lower()
    version_num = _int_field(payload, "planVersion", required=False)
    lead_reference = _str_field(payload, "leadReference", required=False, max_len=35).upper()

    try:
        order, replayed = create_staff_assisted_order(
            actor_id=request.user.pk,
            customer_id=customer_id,
            venue_slug=venue_slug,
            plan_slug=plan_slug,
            interval=interval,
            plan_version_number=version_num,
            lead_reference=lead_reference,
            idempotency_key=idem_key,
        )
    except CommerceError as error:
        return _handle_commerce_error(error)

    response = JsonResponse({"order": order_payload(order)}, status=200 if replayed else 201)
    if replayed:
        response["Idempotent-Replay"] = "true"
    return response


@endpoint("POST", fields=("reason",), verified=True)
def sales_order_cancel(request, payload, reference):
    allowed_venues = _authorized_staff_venues(request.user, LEAD_STAFF_ROLES)
    if allowed_venues is None or (not request.user.is_superuser and not allowed_venues.exists()):
        return api_error("staff_required", "Authorized venue staff access is required.", 403)
    if not ORDER_REF_RE.match(reference):
        return api_error("order_not_found", "Order unavailable.", 404)

    idem_key = _read_idempotency_key(request)
    reason = _str_field(payload, "reason", required=True, max_len=200)

    try:
        order, replayed = cancel_order(
            order_reference=reference,
            actor_id=request.user.pk,
            reason=reason,
            idempotency_key=idem_key,
        )
    except CommerceError as error:
        return _handle_commerce_error(error)

    response = JsonResponse({"order": order_payload(order)}, status=200)
    if replayed:
        response["Idempotent-Replay"] = "true"
    return response
