import time
from datetime import UTC, date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from config.workflow_policy import synthetic_data_visible
from django.db.models import Count, Q
from django.http import JsonResponse
from django.urls import path
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from accounts.security import active_roles, api_error
from accounts.views import InvalidInput, endpoint, text_field
from catalogue.availability import wall_instants
from catalogue.models import Facility, Sport
from reservations.service import customer_eligible
from reservations.views import idempotency_key

from .models import Event, Registration
from .service import (
    E, R, Role, EventError, cancel_registration, check_in, manage_event, queued, register,
    registration_open, save_draft,
)


def api(view):
    def wrapped(request, payload, **kwargs):
        try:
            return view(request, payload, **kwargs)
        except EventError as error:
            return api_error(error.code, str(error), error.status, retry_after=1 if error.status == 503 else None)
    return wrapped


def bad(field, message):
    raise InvalidInput({field: [message]})


def integer(data, field, maximum=65535):
    value = data.get(field)
    if isinstance(value, str) and len(value) <= 10 and value.isascii() and value.isdecimal():
        value = int(value)
    if type(value) is not int or not 1 <= value <= maximum:
        bad(field, f"Choose a whole number from 1 to {maximum}.")
    return value


def term(request, field):
    return request.GET.get(field, "").strip()[:120]


def offset(request):
    raw = term(request, "offset")
    return integer({"offset": raw}, "offset", 100000) if raw else 0


def event_rows():
    return Event.objects.select_related("facility__venue", "sport")


def safe_rows():
    rows = event_rows().filter(published_at__isnull=False, facility__venue__is_published=True, sport__is_published=True,
                              facility__is_active=True, facility__is_published=True)
    return rows if synthetic_data_visible() else rows.filter(is_synthetic=False, facility__venue__is_synthetic=False)


def event_data(event, count=None):
    if count is None:
        count = event.registrations.filter(status=R.CONFIRMED).count()
    now = timezone.now()
    left = max(0, event.capacity - count)
    status = ("full" if left == 0 else "open") if registration_open(event, now) else (
        "upcoming" if event.status == E.SCHEDULED and now < event.opens_at else "closed")
    return {
        "reference": str(event.reference), "title": event.title, "description": event.description,
        "category": event.category, "categoryLabel": event.get_category_display(), "organizer": event.organizer,
        "eligibility": event.eligibility, "sport": {"slug": event.sport.slug, "name": event.sport.name},
        "venue": {"slug": event.facility.venue.slug, "name": event.facility.venue.name},
        "facility": {"id": event.facility_id, "name": event.facility.name}, "sportId": event.sport_id,
        "startsAt": event.starts_at, "endsAt": event.ends_at, "opensAt": event.opens_at, "closesAt": event.closes_at,
        "timeZone": event.time_zone, "capacity": event.capacity, "available": left, "registrationStatus": status,
        "status": event.status, "featured": event.featured, "synthetic": event.is_synthetic, "revision": event.revision,
    }


def registration_rows():
    return Registration.objects.select_related("customer", "event__facility__venue", "event__sport")


def registration_data(row, *, event=True, staff=False):
    now = timezone.now()
    result = {"reference": str(row.reference), "status": row.status, "checkedInAt": row.checked_in_at,
              "promotedAt": row.promoted_at, "canCancel": row.event.status == E.SCHEDULED and not row.checked_in_at
              and (row.status == R.WAITLISTED or (row.status == R.CONFIRMED and now < row.event.starts_at))}
    if row.status == R.WAITLISTED:
        result["position"] = (1 + queued(row.event_id).filter(Q(queued_at__lt=row.queued_at)
                              | Q(queued_at=row.queued_at, pk__lt=row.pk)).count()) if now < row.event.closes_at else None
        if not result["position"]:
            result["status"] = "waitlist closed"
    if event:
        result["event"] = event_data(row.event, getattr(row, "confirmed_count", None))
    if staff:
        result["customer"] = row.customer.get_full_name() or row.customer.email
    return result


def missing():
    raise EventError("event_missing", "Event unavailable.", 404)


def listed(rows):
    return rows.annotate(confirmed_count=Count("registrations", filter=Q(registrations__status=R.CONFIRMED)))


@endpoint("GET")
@api
def catalogue(request, payload, reference=None):
    rows = safe_rows()
    if reference:
        event = rows.filter(reference=reference).exclude(status=E.ARCHIVED).first()
        if not event:
            missing()
        return JsonResponse({"event": event_data(event)}, headers={"Cache-Control": "no-store"})
    rows = rows.filter(status=E.SCHEDULED, starts_at__gt=timezone.now())
    filters = {"sport__slug": "sport", "facility__venue__slug": "venue", "category": "category"}
    options = rows.order_by()
    for field, key in filters.items():
        if value := term(request, key):
            rows = rows.filter(**{field: value})
    if value := term(request, "q"):
        rows = rows.filter(Q(title__icontains=value) | Q(description__icontains=value))
    if value := term(request, "date"):
        try:
            day = date.fromisoformat(value)
        except ValueError:
            bad("date", "Choose a calendar date.")
        rows = rows.filter(starts_at__date__range=(day.fromordinal(max(1, day.toordinal()-1)),
                                                 day.fromordinal(min(date.max.toordinal(), day.toordinal()+1))))
        refs = [item.pk for item in rows if item.starts_at.astimezone(ZoneInfo(item.time_zone)).date() == day]
        rows = rows.filter(pk__in=refs)
    skip = offset(request)
    items = list(listed(rows).order_by("-featured", "starts_at", "pk")[skip:skip+25])
    return JsonResponse({
        "results": [event_data(row, row.confirmed_count) for row in items[:24]],
        "next": skip + 24 if len(items) > 24 else None,
        "categories": list(Event.Category.choices),
        "sports": list(options.values_list("sport__slug", "sport__name").distinct()),
        "venues": list(options.values_list("facility__venue__slug", "facility__venue__name").distinct()),
    }, headers={"Cache-Control": "no-store"})


@endpoint("GET", verified=True)
@api
def mine(request, payload):
    if not customer_eligible(request.user):
        raise EventError("customer_required", "A verified customer account is required.", 403)
    rows = registration_rows().filter(customer=request.user)
    if value := term(request, "event"):
        event = safe_rows().filter(reference=uuid_value(value)).first()
        if not event:
            missing()
        rows = rows.filter(event=event)
    skip = offset(request)
    rows = list(rows.annotate(confirmed_count=Count("event__registrations", filter=Q(event__registrations__status=R.CONFIRMED)))
                .order_by("-event__starts_at", "-pk")[skip:skip+25])
    return JsonResponse({"results": [registration_data(row) for row in rows[:24]], "next": skip + 24 if len(rows) > 24 else None})


def uuid_value(value):
    from uuid import UUID
    try:
        return UUID(value)
    except (ValueError, TypeError, AttributeError):
        bad("reference", "Choose a valid reference.")


@endpoint("POST", fields=("waitlist",), verified=True)
@api
def admission(request, payload, reference):
    event = safe_rows().filter(reference=reference).first()
    if not event:
        missing()
    waitlist = payload.get("waitlist", False)
    if type(waitlist) is not bool:
        bad("waitlist", "Choose whether to join the waitlist.")
    row, created = register(request.user, event.pk, waitlist, idempotency_key(request, required=True))
    return JsonResponse({"registration": registration_data(row)}, status=201 if created else 200)


@endpoint("PATCH", verified=True)
@api
def withdraw(request, payload, reference):
    row = registration_rows().filter(reference=reference, customer=request.user).first()
    if not row:
        missing()
    return JsonResponse({"registration": registration_data(cancel_registration(request.user, row))})


def scoped(user, rows, field):
    if not user.is_active:
        return rows.none()
    if user.is_superuser:
        return rows
    return rows.filter(**{field + "__in": active_roles(user).filter(role__in=[Role.ADMIN, Role.RECEPTION]).values("venue_id")})


def staff_event(user, reference):
    event = scoped(user, event_rows(), "facility__venue_id").filter(reference=reference).first()
    if event is None:
        missing()
    return event


DRAFT_FIELDS = ("title", "description", "category", "organizer", "eligibility", "facility", "sport", "capacity",
                "startsAt", "endsAt", "opensAt", "closesAt", "featured", "revision", "preview")


def draft_values(payload):
    facility = Facility.objects.select_related("venue").filter(pk=integer(payload, "facility", 2147483647)).first()
    if not facility:
        bad("facility", "Select a venue facility.")
    sport = Sport.objects.filter(pk=integer(payload, "sport", 2147483647)).first()
    if not sport:
        bad("sport", "Select a sport.")
    featured = payload.get("featured", False)
    if type(featured) is not bool:
        bad("featured", "Choose whether the event is featured.")
    category = text_field(payload, "category", maximum=16)
    if category not in Event.Category.values:
        bad("category", "Select a supported category.")
    def instant(field):
        raw = text_field(payload, field, maximum=35)
        try:
            value = parse_datetime(raw)
            if value and value.utcoffset() is not None:
                return value.astimezone(UTC)
            if value:
                choices = wall_instants(value, ZoneInfo(facility.venue.time_zone))
                if len(choices) == 1:
                    return choices.pop()
        except (ValueError, OverflowError, ZoneInfoNotFoundError):
            pass
        bad(field, "Choose an unambiguous venue-local date and time.")
    return {"facility_id": facility.pk, "sport_id": sport.pk, "category": category, "featured": featured,
            "title": text_field(payload, "title", maximum=120), "description": text_field(payload, "description", maximum=1600),
            "organizer": text_field(payload, "organizer", maximum=120),
            "eligibility": text_field(payload, "eligibility", maximum=400, required=False),
            "capacity": integer(payload, "capacity"), "starts_at": instant("startsAt"), "ends_at": instant("endsAt"),
            "opens_at": instant("opensAt"), "closes_at": instant("closesAt")}


@endpoint("GET", "POST", fields=DRAFT_FIELDS, verified=True)
@api
def workspace(request, payload):
    user = request.user
    if not user.is_superuser and not active_roles(user).filter(role__in=[Role.ADMIN, Role.RECEPTION]).exists():
        raise EventError("event_forbidden", "Your account does not have an event workspace.", 403)
    if request.method == "POST":
        return draft_response(user, payload)
    rows = scoped(user, event_rows(), "facility__venue_id")
    if value := term(request, "venue"):
        rows = rows.filter(facility__venue__slug=value)
    if value := term(request, "status"):
        rows = rows.filter(status=value)
    if value := term(request, "q"):
        rows = rows.filter(title__icontains=value)
    skip = offset(request)
    items = list(listed(rows).order_by("-starts_at", "-pk")[skip:skip+31])
    facilities = Facility.objects.select_related("venue").filter(is_active=True, is_published=True)
    if not user.is_superuser:
        facilities = facilities.filter(venue_id__in=active_roles(user).filter(role=Role.ADMIN).values("venue_id"))
    return JsonResponse({"results": [event_data(row, row.confirmed_count) for row in items[:30]],
                         "next": skip+30 if len(items)>30 else None,
                         "categories": list(Event.Category.choices), "sports": list(Sport.objects.values("id", "name")),
                         "facilities": [{"id": row.pk, "name": row.name, "venue": row.venue.name,
                                         "timeZone": row.venue.time_zone} for row in facilities.order_by("venue__name", "name")]})


def draft_response(user, payload, event=None):
    values = draft_values(payload)
    preview = payload.get("preview") is True
    result = save_draft(user, values, event_id=event.pk if event else None,
                        revision=integer(payload, "revision", 2147483647) if event else None, preview=preview)
    if preview:
        return JsonResponse({"available": not result, "issue": result})
    return JsonResponse({"event": event_data(result)}, status=200 if event else 201)


@endpoint("GET", "PATCH", fields=DRAFT_FIELDS, verified=True)
@api
def staff_detail(request, payload, reference):
    event = staff_event(request.user, reference)
    if request.method == "PATCH":
        return draft_response(request.user, payload, event)
    admin = request.user.is_superuser or active_roles(request.user).filter(venue_id=event.facility.venue_id, role=Role.ADMIN).exists()
    rows = registration_rows().filter(event=event)
    if value := term(request, "email"):
        rows = rows.filter(customer__email__iexact=value)
    if value := term(request, "status"):
        rows = rows.filter(status=value)
    skip = offset(request)
    roster = list(rows.order_by("queued_at", "pk")[skip:skip+31])
    audit = [{"kind": row.kind, "revision": row.revision, "reason": row.reason, "previous": row.previous,
              "current": row.current, "recorded_at": row.recorded_at, "snapshot": row.snapshot,
              "actor": row.actor.get_full_name() or f"Account {row.actor_id}"}
             for row in event.audit.select_related("actor").order_by("-pk")[:40]] if admin else []
    return JsonResponse({"event": event_data(event), "admin": admin, "audit": audit,
                         "roster": [registration_data(row, event=False, staff=True) for row in roster[:30]],
                         "next": skip+30 if len(roster)>30 else None})


@endpoint("POST", fields=("action", "revision", "capacity", "reason"), verified=True)
@api
def lifecycle(request, payload, reference):
    event = staff_event(request.user, reference)
    action = text_field(payload, "action", maximum=16)
    if action == "cancel":
        from .service import require_permission

        require_permission(request.user, event.facility.venue)
        proof = request.session.get("identity_fresh_until")
        if type(proof) not in (float, int) or proof <= time.time():
            raise EventError("fresh_authentication_required", "Confirm your password before cancelling an event.", 403)
    result = manage_event(request.user, event.pk, action, integer(payload, "revision", 2147483647),
                          capacity=integer(payload, "capacity") if action == "capacity" else None,
                          reason=text_field(payload, "reason", maximum=400, required=False))
    return JsonResponse({"event": event_data(result)})


@endpoint("POST", fields=("reason",), verified=True)
@api
def roster_action(request, payload, reference, registration, action):
    event = staff_event(request.user, reference)
    row = registration_rows().filter(reference=registration, event=event).first()
    if not row:
        missing()
    if action == "check-in":
        result = check_in(request.user, row)
    else:
        result = cancel_registration(request.user, row, text_field(payload, "reason", maximum=400), staff=True)
    return JsonResponse({"registration": registration_data(result, event=False, staff=True)})


urlpatterns = [
    path("", catalogue), path("<uuid:reference>/", catalogue),
    path("me/", mine), path("me/register/<uuid:reference>/", admission), path("me/<uuid:reference>/cancel/", withdraw),
    path("staff/", workspace), path("staff/<uuid:reference>/", staff_detail),
    path("staff/<uuid:reference>/lifecycle/", lifecycle),
    *[path(f"staff/<uuid:reference>/roster/<uuid:registration>/{action}/", roster_action, {"action": action})
      for action in ("check-in", "cancel")],
]
