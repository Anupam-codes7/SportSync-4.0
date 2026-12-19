from functools import wraps

from django.db import IntegrityError
from django.http import JsonResponse

from accounts.models import VenueRoleAssignment
from accounts.security import active_roles, api_error, lock_accounts
from accounts.views import endpoint
from catalogue.models import Facility, Sport, Venue
from config.mysql_transactions import mysql_transaction

from .models import CoachProfile, Publication, TrainingProgramme
from .records import (
    COACH_FIELDS, COACH_ROLES, COACH_SELF, PROGRAMME_FIELDS, coach_records, fail, folded, ids,
    programme_records, public_coach_venues, public_programme, row_id, save_coach, save_programme,
)


def option(record, private=False):
    return {**({"id": record.pk} if private else {}), "slug": record.slug, "name": record.name}


def coach_link(coach, private=False):
    return {**({"id": coach.pk} if private else {}), "reference": str(coach.reference), "displayName": coach.display_name}


def coach_data(coach, *, private=False, scope=None, editable=False):
    venues = coach.venues.all() if private else public_coach_venues(coach)
    offered = set() if private else {sport.pk for venue in venues for sport in venue.sports.all() if sport.is_published}
    return {
        **coach_link(coach, private), "portrait": coach.portrait, "biography": coach.biography,
        "experienceYears": coach.experience_years, "philosophy": coach.philosophy, "focus": coach.focus,
        "primarySport": option(coach.primary_sport, private), "isSynthetic": coach.is_synthetic,
        "specializations": [option(sport, private) for sport in coach.specializations.all() if private or sport.pk in offered],
        "venues": [option(venue, private) for venue in venues if scope is None or venue.pk in scope],
        "qualifications": [{"title": item.title, "issuer": item.issuer} for item in coach.qualifications.all()],
        **({
            "status": coach.status, "editable": editable, "updatedAt": coach.updated_at,
            "eligibleVenueIds": [role.venue_id for role in coach.user.coaching_roles
                                 if scope is None or role.venue_id in scope],
        } if private else {}),
    }


def programme_data(programme, *, private=False):
    return {
        **({"id": programme.pk, "status": programme.status, "updatedAt": programme.updated_at} if private else {}),
        "reference": str(programme.reference), "name": programme.name, "sport": option(programme.sport, private),
        "venue": option(programme.venue, private), "description": programme.description, "objectives": programme.objectives,
        "audience": programme.audience, "level": programme.level, "durationMinutes": programme.duration_minutes,
        "coaches": [coach_link(coach, private) for coach in programme.coaches.all()],
        "facilities": [option(facility, private) for facility in programme.facilities.all()],
        "isSynthetic": programme.is_synthetic,
    }


def missing():
    return api_error("not_found", "This coaching record is unavailable.", 404)


def forbidden():
    return api_error("coaching_permission_required", "You do not have permission for this coaching action.", 403)


def query(request, key):
    return request.GET.get(key, "").strip()[:120]


def options(records):
    return sorted({row["slug"]: row for row in records}.values(), key=lambda row: row["name"])


@endpoint("GET")
def coaches(request, payload, reference=None):
    records = coach_records().filter(status=Publication.PUBLISHED)
    if reference:
        coach = records.filter(reference=reference).first()
        if coach is None or not public_coach_venues(coach):
            return missing()
        assignments = programme_records().filter(coaches=coach, status=Publication.PUBLISHED)
        return JsonResponse({"coach": coach_data(coach), "programmes": [programme_data(row) for row in assignments if public_programme(row)]})

    visible = [(coach, coach_data(coach)) for coach in records if public_coach_venues(coach)]
    name, sport, venue = (query(request, key) for key in ("q", "sport", "venue"))
    results = []
    for coach, row in visible:
        if folded(name) not in folded(row["displayName"]):
            continue
        sport_slugs = {item["slug"] for item in [row["primarySport"], *row["specializations"]]}
        if sport and sport not in sport_slugs:
            continue
        if venue and not any(item.slug == venue and (
            not sport or any(venue_sport.slug == sport for venue_sport in item.sports.all())
        ) for item in public_coach_venues(coach)):
            continue
        results.append(row)
    return JsonResponse({
        "results": results,
        "sports": options(item for _, row in visible for item in [row["primarySport"], *row["specializations"]]),
        "venues": options(item for _, row in visible for item in row["venues"]),
    })


@endpoint("GET")
def programmes(request, payload, reference=None):
    records = programme_records().filter(status=Publication.PUBLISHED)
    if reference:
        record = records.filter(reference=reference).first()
        return JsonResponse({"programme": programme_data(record)}) if record and public_programme(record) else missing()

    rows = [programme_data(record) for record in records if public_programme(record)]
    name, sport, venue, coach, level = (query(request, key) for key in ("q", "sport", "venue", "coach", "level"))
    return JsonResponse({
        "results": [row for row in rows if folded(name) in folded(row["name"] + " " + row["description"])
                    and (not sport or row["sport"]["slug"] == sport) and (not venue or row["venue"]["slug"] == venue)
                    and (not coach or any(item["reference"] == coach for item in row["coaches"]))
                    and (not level or row["level"] == level)],
        "sports": options(row["sport"] for row in rows), "venues": options(row["venue"] for row in rows),
        "coaches": sorted({item["reference"]: item for row in rows for item in row["coaches"]}.values(),
                          key=lambda item: item["displayName"]),
    })


class CoachingBusy(Exception):
    pass


def write_transaction(view):
    run = mysql_transaction(CoachingBusy, durable=False)(view)

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.method == "GET":
            return view(request, *args, **kwargs)
        try:
            return run(request, *args, **kwargs)
        except CoachingBusy:
            return api_error("coaching_busy", "The record is being updated. Try saving again.", 409)
        except IntegrityError:
            return api_error("coaching_conflict", "The change conflicts with a saved record. Check for duplicates and reload.", 409)

    return wrapped


def admin_scope(user):
    if not user.is_active or not user.email_verified_at:
        return set()
    if user.is_superuser:
        return None
    return set(active_roles(user).filter(role=VenueRoleAssignment.Role.ADMIN).values_list("venue_id", flat=True))


def in_scope(records, field, scope):
    return records if scope is None else records.filter(**{field + "__in": scope})


def all_venues(coach):
    return {venue.pk for venue in coach.venues.all()}


@endpoint("GET", verified=True)
def staff_options(request, payload):
    scope = admin_scope(request.user)
    if scope == set():
        return forbidden()
    venues = in_scope(Venue.objects.prefetch_related("sports").order_by("name"), "pk", scope)
    facilities = in_scope(Facility.objects.filter(is_active=True).prefetch_related("sports").order_by("name"), "venue_id", scope)
    roles = in_scope(COACH_ROLES.filter(user__is_active=True, user__email_verified_at__isnull=False,
                                      user__coach_profile__isnull=True)
                     .select_related("user").order_by("user_id"), "venue_id", scope)
    candidates = {}
    for role in roles:
        entry = candidates.setdefault(role.user_id, {
            "id": role.user_id, "name": role.user.get_full_name() or f"Staff account {role.user_id}", "venues": [],
        })
        entry["venues"].append(role.venue_id)
    return JsonResponse({
        "sports": [option(sport, True) for sport in Sport.objects.order_by("name")],
        "venues": [{**option(venue, True), "sports": [sport.pk for sport in venue.sports.all()]} for venue in venues],
        "facilities": [{**option(facility, True), "venue": facility.venue_id,
                        "sports": [sport.pk for sport in facility.sports.all()]} for facility in facilities],
        "candidates": list(candidates.values()),
    })


def coach_editor(coach, scope):
    return coach.status != Publication.ARCHIVED and (scope is None or all_venues(coach) <= scope)


@endpoint("GET", "POST", "PATCH", fields=(*COACH_FIELDS, "accountId"), verified=True)
@write_transaction
def staff_coaches(request, payload, reference=None):
    account_id = row_id(payload, "accountId") if request.method == "POST" and reference is None else None
    if request.method != "GET":
        coach_user = (CoachProfile.objects.filter(reference=reference).values_list("user_id", flat=True).first()
                      if reference else account_id)
        accounts = lock_accounts(*({request.user.pk, coach_user} - {None}))
        actor = accounts[request.user.pk]
    else:
        actor = request.user
        accounts = {}
    scope = admin_scope(actor)
    if scope == set():
        return forbidden()
    records = in_scope(coach_records(), "venues", scope).distinct()
    if request.method == "GET" and reference is None:
        name, venue, status = (query(request, key) for key in ("q", "venue", "status"))
        if venue:
            venues = in_scope(Venue.objects.filter(slug=venue), "pk", scope)
            records = records.filter(venues__in=venues)
        if status:
            records = records.filter(status=status)
        return JsonResponse({"results": [
            coach_data(coach, private=True, scope=scope, editable=coach_editor(coach, scope))
            for coach in records if folded(name) in folded(coach.display_name)
        ]})
    if request.method == "POST" and reference is None:
        user = accounts.get(account_id)
        role_venues = in_scope(COACH_ROLES.filter(user_id=account_id), "venue_id", scope)
        if not user or not user.is_active or not user.email_verified_at or not role_venues.exists():
            return missing()
        # A shared identity without a profile can be initialized only by an administrator of all its venues.
        if scope is not None and COACH_ROLES.filter(user=user).exclude(venue_id__in=scope).exists():
            return forbidden()
        if CoachProfile.objects.filter(user=user).exists():
            fail("accountId", "This account already has a coach profile.")
        venue_ids = ids(payload, "venues")
        if scope is not None and not venue_ids <= scope:
            return forbidden()
        coach = CoachProfile(user=user)
        save_coach(coach, payload, venue_ids)
        return JsonResponse({"reference": str(coach.reference)}, status=201)
    if reference is None or request.method == "POST":
        return missing()
    coach = records.filter(reference=reference).first()
    if coach is None:
        return missing()
    if request.method == "GET":
        assigned = in_scope(programme_records().filter(coaches=coach), "venue_id", scope)
        return JsonResponse({
            "coach": coach_data(coach, private=True, scope=scope, editable=coach_editor(coach, scope)),
            "programmes": [programme_data(item, private=True) for item in assigned],
        })
    if "accountId" in payload:
        fail("accountId", "An existing profile keeps its staff account.")
    current_venues = all_venues(coach)
    if scope is not None and current_venues - scope and payload.keys() != {"venues"}:
        return forbidden()
    venue_ids = ids(payload, "venues") if "venues" in payload else current_venues
    if scope is not None and "venues" in payload:
        if not venue_ids <= scope:
            return forbidden()
        venue_ids |= current_venues - scope
    # The account lock serializes profile writes and role changes. The profile lock coordinates programmes.
    CoachProfile.objects.select_for_update().get(pk=coach.pk)
    save_coach(coach, payload, venue_ids)
    return JsonResponse({"reference": str(coach.reference), "inScope": scope is None or bool(venue_ids & scope)})


@endpoint("GET", "POST", "PATCH", fields=PROGRAMME_FIELDS, verified=True)
@write_transaction
def staff_programmes(request, payload, reference=None):
    actor = lock_accounts(request.user.pk)[request.user.pk] if request.method != "GET" else request.user
    scope = admin_scope(actor)
    if scope == set():
        return forbidden()
    records = in_scope(programme_records(), "venue_id", scope)
    if request.method == "GET" and reference is None:
        name, venue, status = (query(request, key) for key in ("q", "venue", "status"))
        if venue:
            records = records.filter(venue__slug=venue)
        if status:
            records = records.filter(status=status)
        return JsonResponse({"results": [programme_data(item, private=True) for item in records if folded(name) in folded(item.name)]})
    if request.method == "POST" and reference is None:
        programme = TrainingProgramme()
    elif reference is not None and request.method != "POST":
        lookup = records if request.method == "GET" else in_scope(TrainingProgramme.objects.select_for_update(), "venue_id", scope)
        programme = lookup.filter(reference=reference).first()
        if programme is None:
            return missing()
    else:
        return missing()
    if request.method == "GET":
        return JsonResponse({"programme": programme_data(programme, private=True)})
    if programme._state.adding or "venue" in payload:
        venue_id = row_id(payload, "venue")
        venue = in_scope(Venue.objects.all(), "pk", scope).filter(pk=venue_id).first()
        if venue is None:
            return missing()
        if not programme._state.adding and programme.venue_id != venue.pk and programme.batches.exists():
            fail("venue", "A programme with training batches keeps its venue.")
        programme.venue = venue
    save_programme(programme, payload)
    return JsonResponse({"reference": str(programme.reference)}, status=201 if request.method == "POST" else 200)


@endpoint("GET", "PATCH", fields=COACH_SELF, verified=True)
@write_transaction
def me(request, payload):
    actor = lock_accounts(request.user.pk)[request.user.pk] if request.method == "PATCH" else request.user
    if not actor.is_active or not actor.email_verified_at:
        return forbidden()
    scope = set(active_roles(actor).filter(role=VenueRoleAssignment.Role.COACH).values_list("venue_id", flat=True))
    if not scope:
        return forbidden()
    coach = coach_records().filter(user=actor, venues__in=scope).first()
    if coach is None:
        return missing()
    editable = coach.status != Publication.ARCHIVED
    if request.method == "PATCH":
        CoachProfile.objects.select_for_update().get(pk=coach.pk)
        save_coach(coach, payload, all_venues(coach))
    assigned = programme_records().filter(coaches=coach, venue_id__in=scope)
    return JsonResponse({"coach": coach_data(coach, private=True, scope=scope, editable=editable),
                         "programmes": [programme_data(item, private=True) for item in assigned]})
