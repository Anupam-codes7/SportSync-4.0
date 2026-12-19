import unicodedata

from django.core.exceptions import ValidationError
from django.db.models import Prefetch
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from accounts.views import InvalidInput, text_field
from catalogue.models import Facility, Sport, Venue
from config.workflow_policy import synthetic_data_visible

from .models import CoachProfile, Publication, Qualification, SessionCoach, TrainingProgramme, TrainingSession


COACH_TEXT = {
    "displayName": ("display_name", 120),
    "portrait": ("portrait", 240),
    "biography": ("biography", 2000),
    "philosophy": ("philosophy", 1000),
    "focus": ("focus", 600),
}
COACH_SELF = ("biography", "philosophy", "focus")
COACH_FIELDS = (*COACH_TEXT, "experienceYears", "primarySport", "specializations", "venues", "qualifications", "status")
PROGRAMME_TEXT = {
    "name": ("name", 120),
    "description": ("description", 2000),
    "objectives": ("objectives", 1000),
    "audience": ("audience", 600),
}
PROGRAMME_FIELDS = (*PROGRAMME_TEXT, "level", "durationMinutes", "sport", "venue", "coaches", "facilities", "status")
COACH_ROLES = VenueRoleAssignment.objects.filter(role=VenueRoleAssignment.Role.COACH, revoked_at__isnull=True)


def fail(field, message):
    raise InvalidInput({field: [message]})


def integer(payload, field, minimum, maximum):
    value = payload.get(field)
    if type(value) is not int or not minimum <= value <= maximum:
        fail(field, f"Enter a whole number from {minimum} to {maximum}.")
    return value


def ids(payload, field):
    values = payload.get(field)
    if not isinstance(values, list) or len(values) > 40 or any(
        type(value) is not int or not 0 < value < 2**63 for value in values
    ) or len(set(values)) != len(values):
        fail(field, "Choose up to 40 distinct records.")
    return set(values)


def row_id(payload, field):
    return integer(payload, field, 1, 2**63 - 1)


def set_text(record, payload, fields, required):
    for key, (attribute, maximum) in fields.items():
        if key in payload or (record._state.adding and key == required):
            setattr(record, attribute, text_field(payload, key, maximum=maximum, required=key == required))


def set_status(record, payload):
    if record.status == Publication.ARCHIVED:
        fail("status", "Archived records are read-only.")
    if "status" in payload:
        status = text_field(payload, "status", maximum=12)
        if status not in Publication.values or (record._state.adding and status == Publication.ARCHIVED):
            fail("status", "Choose a valid publication status.")
        if status == Publication.ARCHIVED and payload.keys() != {"status"}:
            fail("status", "Archive the saved record to preserve its relationships.")
        record.status = status


def read_qualifications(payload):
    values = payload["qualifications"]
    if not isinstance(values, list) or len(values) > 20:
        fail("qualifications", "Enter up to 20 qualifications.")
    result = {}
    for item in values:
        if not isinstance(item, dict) or item.keys() - {"title", "issuer"}:
            fail("qualifications", "Enter a title and optional issuer for each qualification.")
        try:
            title = text_field(item, "title", maximum=120)
            issuer = text_field(item, "issuer", maximum=120, required=False)
        except InvalidInput:
            fail("qualifications", "Use 1–120 characters for each title and up to 120 for the issuer.")
        key = folded(title), folded(issuer)
        if key in result:
            fail("qualifications", "Enter each qualification once.")
        result[key] = title, issuer
    return list(result.values())


def folded(value):
    return "".join(char for char in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(char))


def save_coach(coach, payload, venue_ids):
    set_status(coach, payload)
    if coach.status == Publication.ARCHIVED:
        if coach.programmes.exclude(status=Publication.ARCHIVED).exists():
            fail("status", "Archive or reassign the coach’s current programmes first.")
        coach.save(update_fields=["status", "updated_at"])
        return
    if coach.status == Publication.DRAFT and payload.keys() == {"status"}:
        if coach.programmes.filter(status=Publication.PUBLISHED).exists():
            fail("status", "Unpublish or reassign the coach’s published programmes first.")
        coach.save(update_fields=["status", "updated_at"])
        return

    set_text(coach, payload, COACH_TEXT, "displayName")
    if "portrait" in payload:
        try:
            CoachProfile._meta.get_field("portrait").clean(coach.portrait, coach)
        except ValidationError as error:
            raise InvalidInput({"portrait": error.messages}) from None
    if coach._state.adding or "experienceYears" in payload:
        coach.experience_years = integer(payload, "experienceYears", 0, 80)
    if coach._state.adding or "primarySport" in payload:
        coach.primary_sport_id = row_id(payload, "primarySport")
        if not Sport.objects.filter(pk=coach.primary_sport_id).exists():
            fail("primarySport", "Choose an existing sport.")
    specializations = Sport.objects.none() if coach._state.adding else coach.specializations.all()
    if "specializations" in payload:
        selected = ids(payload, "specializations")
        specializations = Sport.objects.filter(pk__in=selected)
        if len(specializations) != len(selected):
            fail("specializations", "Choose existing sports.")
    sport_ids = {sport.pk for sport in specializations}
    if coach.primary_sport_id in sport_ids:
        fail("specializations", "Choose additional sports other than the primary sport.")
    venues = list(Venue.objects.filter(pk__in=venue_ids).prefetch_related("sports"))
    if not venues or len(venues) != len(venue_ids):
        fail("venues", "Assign at least one existing venue.")
    role_venues = set(COACH_ROLES.filter(user_id=coach.user_id).values_list("venue_id", flat=True))
    # Keep historical assignments visible to administrators after a role revocation.
    existing = set() if coach._state.adding else {venue.pk for venue in coach.venues.all()}
    if venue_ids - existing - role_venues:
        fail("venues", "This account needs an existing coach role at each newly assigned venue.")
    all_sports = {coach.primary_sport_id, *sport_ids}
    supported = {sport.pk for venue in venues for sport in venue.sports.all()}
    if not all_sports <= supported or any(not all_sports.intersection(sport.pk for sport in venue.sports.all()) for venue in venues):
        fail("specializations", "Each sport needs an assigned venue and each venue must support a profile sport.")

    if not coach._state.adding:
        active_programmes = coach.programmes.exclude(status=Publication.ARCHIVED)
        if active_programmes.exclude(venue_id__in=venue_ids, sport_id__in=all_sports).exists():
            fail("venues", "Reassign programmes that use the removed venues or sports first.")
        if coach.status != Publication.PUBLISHED and active_programmes.filter(status=Publication.PUBLISHED).exists():
            fail("status", "Unpublish or reassign the coach’s published programmes first.")
    if coach.status == Publication.PUBLISHED:
        for field in ("portrait", "biography", "focus", "philosophy"):
            if not getattr(coach, field):
                fail(field, "Complete this field before publishing.")
        if not coach.user.is_active or not coach.user.email_verified_at or not coach.primary_sport.is_published:
            fail("status", "Publication requires an active verified account and a public primary sport.")
        if not any(venue.is_published and venue.pk in role_venues
                   and any(sport.pk == coach.primary_sport_id for sport in venue.sports.all()) for venue in venues):
            fail("venues", "Publication requires a public primary-sport venue with an active coach role.")

    qualifications = read_qualifications(payload) if "qualifications" in payload else None
    coach.save()
    if "specializations" in payload:
        coach.specializations.set(sport_ids)
    if "venues" in payload:
        coach.venues.set(venue_ids)
    if qualifications is not None:
        wanted = set(qualifications)
        current = {(item.title, item.issuer): item.pk for item in coach.qualifications.all()}
        coach.qualifications.filter(pk__in=[pk for item, pk in current.items() if item not in wanted]).delete()
        for title, issuer in qualifications:
            if (title, issuer) not in current:
                Qualification.objects.create(coach=coach, title=title, issuer=issuer)


def coach_records():
    return CoachProfile.objects.select_related("user", "primary_sport").prefetch_related(
        "specializations", "venues__sports", "qualifications",
        Prefetch("user__venue_roles", queryset=COACH_ROLES, to_attr="coaching_roles"),
    )


def programme_records():
    return TrainingProgramme.objects.select_related("sport", "venue").prefetch_related(
        Prefetch("coaches", queryset=coach_records()), "facilities__sports", "venue__sports",
    )


def supported_coach(coach, venue_id, sport_id):
    return (
        any(venue.pk == venue_id for venue in coach.venues.all())
        and any(role.venue_id == venue_id for role in coach.user.coaching_roles)
        and (coach.primary_sport_id == sport_id or any(sport.pk == sport_id for sport in coach.specializations.all()))
        and coach.user.is_active and coach.user.email_verified_at is not None
        and coach.status != Publication.ARCHIVED
    )


def public_coach_venues(coach):
    if (coach.status != Publication.PUBLISHED or not coach.primary_sport.is_published
            or (coach.is_synthetic and not synthetic_data_visible())
            or not coach.user.is_active or not coach.user.email_verified_at):
        return []
    role_ids = {role.venue_id for role in coach.user.coaching_roles}
    public_venues = [venue for venue in coach.venues.all() if venue.is_published and venue.pk in role_ids
                     and (synthetic_data_visible() or not venue.is_synthetic)]
    if not any(any(sport.pk == coach.primary_sport_id for sport in venue.sports.all()) for venue in public_venues):
        return []
    public_sports = {coach.primary_sport_id, *(sport.pk for sport in coach.specializations.all() if sport.is_published)}
    return [venue for venue in public_venues if any(sport.pk in public_sports for sport in venue.sports.all())]


def public_programme(programme):
    return (
        programme.status == Publication.PUBLISHED and programme.venue.is_published and programme.sport.is_published
        and (synthetic_data_visible() or not (programme.is_synthetic or programme.venue.is_synthetic))
        and any(sport.pk == programme.sport_id for sport in programme.venue.sports.all())
        and bool(programme.coaches.all())
        and all(supported_coach(coach, programme.venue_id, programme.sport_id)
                and any(venue.pk == programme.venue_id for venue in public_coach_venues(coach))
                for coach in programme.coaches.all())
        and all(facility.is_active and facility.is_published and facility.venue_id == programme.venue_id
                and any(sport.pk == programme.sport_id for sport in facility.sports.all())
                for facility in programme.facilities.all())
    )


def save_programme(programme, payload):
    current_sport = programme.sport_id
    set_status(programme, payload)
    scheduled = TrainingSession.objects.filter(batch__programme=programme.pk, status=TrainingSession.Status.SCHEDULED,
                                                ends_at__gt=timezone.now())
    if programme.status != Publication.PUBLISHED and scheduled.exists():
        fail("status", "Cancel or finish this programme’s scheduled sessions before withdrawing it.")
    if not programme._state.adding and programme.status != Publication.PUBLISHED and payload.keys() == {"status"}:
        programme.save(update_fields=["status", "updated_at"])
        return
    set_text(programme, payload, PROGRAMME_TEXT, "name")
    if programme._state.adding or "level" in payload:
        programme.level = text_field(payload, "level", maximum=16)
        if programme.level not in TrainingProgramme.Level.values:
            fail("level", "Choose a supported skill level.")
    if "durationMinutes" in payload:
        programme.duration_minutes = None if payload["durationMinutes"] is None else integer(payload, "durationMinutes", 1, 525600)
    if programme._state.adding or "sport" in payload:
        programme.sport_id = row_id(payload, "sport")
    if not programme._state.adding and programme.sport_id != current_sport and programme.batches.exists():
        fail("sport", "A programme with training batches keeps its sport.")
    sport = programme.venue.sports.filter(pk=programme.sport_id).first()
    if sport is None:
        fail("sport", "Choose a sport supported by this venue.")
    before = set() if programme._state.adding else set(programme.coaches.values_list("pk", flat=True))
    selected = ids(payload, "coaches") if "coaches" in payload else before
    list(CoachProfile.objects.select_for_update().filter(pk__in=selected | before).order_by("pk").values_list("pk", flat=True))
    coaches = list(coach_records().filter(pk__in=selected))
    if len(coaches) != len(selected) or any(not supported_coach(coach, programme.venue_id, sport.pk) for coach in coaches):
        fail("coaches", "Choose active coaches assigned to this venue and sport.")
    if scheduled.filter(pk__in=SessionCoach.objects.exclude(coach_id__in=selected).values("session_id")).exists():
        fail("coaches", "Reassign future sessions before removing a scheduled coach.")
    current = set() if programme._state.adding else set(programme.facilities.values_list("pk", flat=True))
    facility_ids = ids(payload, "facilities") if "facilities" in payload else current
    facilities = Facility.objects.filter(pk__in=facility_ids, venue=programme.venue, sports=sport, is_active=True)
    if len(facilities) != len(facility_ids):
        fail("facilities", "Choose active facilities that support the sport at this venue.")
    if facility_ids and scheduled.exclude(facility_id__in=facility_ids).exists():
        fail("facilities", "Reassign future sessions before removing a scheduled facility.")
    if programme.status == Publication.PUBLISHED:
        for field in ("description", "objectives", "audience"):
            if not getattr(programme, field):
                fail(field, "Complete this field before publishing.")
        if not programme.venue.is_published or not sport.is_published or any(not facility.is_published for facility in facilities):
            fail("status", "Publication requires a public venue, sport and any selected facilities.")
        if not coaches or any(not any(venue.pk == programme.venue_id for venue in public_coach_venues(coach)) for coach in coaches):
            fail("coaches", "Assign at least one coach and publish all selected profiles for this venue first.")
    programme.save()
    if "coaches" in payload:
        programme.coaches.set(selected)
    if "facilities" in payload:
        programme.facilities.set(facility_ids)
