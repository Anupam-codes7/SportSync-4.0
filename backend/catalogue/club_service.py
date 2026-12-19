import time
from datetime import datetime, time as local_time, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import serializers

from accounts.models import User, VenueRoleAssignment
from accounts.security import club_admin_roles, lock_accounts
from config.mysql_transactions import mysql_transaction
from reservations.service import ensure_inventory_preserves_reservations

from .club_forms import ApplicationForm, resolve_sports
from .models import ClubAction, ClubApplication, Facility, FacilityBlock, OperatingPeriod, ScheduleException, Venue


Status = ClubApplication.Status
Role = VenueRoleAssignment.Role
EDITABLE = {Status.DRAFT, Status.CHANGES}
REVIEWABLE = {Status.SUBMITTED, Status.REVIEW}
PROFILE_FIELDS = ("email", "phone", "address", "state", "pin", "country")
STAFF_ROLES = (Role.RECEPTION, Role.COACH, Role.SALES)


class ClubError(Exception):
    def __init__(self, message, status=400):
        self.message = message
        self.status = status


def admin_only(user):
    if not (user.is_staff and user.is_superuser and user.email_verified_at):
        raise ClubError("Platform administration is required.", 403)


def fresh_proof(request):
    if request.session.get("identity_fresh_until", 0) <= time.time():
        raise ClubError("Confirm your password before changing access or approval.", 403)


def audit(application, actor, action, previous=None, note=""):
    ClubAction.objects.create(application=application, actor=actor, action=action,
                              previous_status=previous or application.status, resulting_status=application.status, note=note)


def version_check(application, version):
    if type(version) is not int or version != application.version:
        raise ClubError("This application has changed. Reload before trying again.", 409)


def application_data(application, *, detail=False):
    venue_slug = application.venue.slug if application.venue_id else None
    data = {"reference": str(application.reference), "status": application.status, "version": application.version,
            "venue": venue_slug, "name": application.draft.get("name", ""), "updatedAt": application.updated_at.isoformat()}
    if detail:
        data["draft"] = application.draft
        data["images"] = {row.slot: image_data(row) for row in application.images.defer("webp")}
        data["history"] = [{"action": row.action, "status": row.resulting_status, "note": row.note,
                            "at": row.recorded_at.isoformat()}
                           for row in application.actions.order_by("-pk")[:50]]
    return data


def image_data(image):
    return {"url": f"/api/v1/clubs/media/{image.reference}/", "alt": image.alt}


def slug_base(value):
    return slugify(value)[:33].strip("-") or "club"


def apply_profile(venue, data):
    venue.name = data["name"]
    venue.description = data["description"]
    venue.time_zone = data["timeZone"]
    venue.city = data["city"]
    venue.locality = data["locality"]
    venue.club_details = {key: data[key] for key in PROFILE_FIELDS}


def apply_facility(facility, data, allowed_sports):
    if not set(data["sports"]).issubset(allowed_sports):
        raise serializers.ValidationError({"sports": "The facility sports must belong to this club."})
    facility.name = data["name"]
    facility.description = data["description"]
    facility.facility_type = data["type"]
    facility.playing_environment = data["setting"]
    facility.participant_capacity = data["capacity"]
    facility.slot_minutes = data["slotMinutes"]
    facility.is_published = facility.is_active = data["published"]
    facility.save()
    facility.sports.set([allowed_sports[slug] for slug in data["sports"]])
    facility.operating_periods.all().delete()
    OperatingPeriod.objects.bulk_create([
        OperatingPeriod(facility=facility, weekday=row["weekday"], opens_minute=row["opens"], closes_minute=row["closes"])
        for row in data["hours"]
    ])
    return facility


def reviewed_draft(application, *, submitting=False):
    form = ApplicationForm(data=application.draft)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    allowed = {sport.slug: sport for sport in resolve_sports(data["sports"])}
    for facility in data["facilities"]:
        if not set(facility["sports"]).issubset(allowed):
            raise serializers.ValidationError({"facilities": "Each facility needs sports supported by the club."})
    if submitting:
        today = timezone.localdate(timezone=ZoneInfo(data["timeZone"]))
        if any(row["date"] < today for facility in data["facilities"] for row in facility["exceptions"]):
            raise serializers.ValidationError({"facilities": "Choose current or future schedule exception dates."})
    if not any(facility["published"] for facility in data["facilities"]):
        raise serializers.ValidationError({"facilities": "Publish at least one ready facility for review."})
    return data, allowed


def apply_schedule_exception(facility, values, zone):
    day, kind = values["date"], values["kind"]
    if kind == "maintenance":
        FacilityBlock.objects.get_or_create(
            facility=facility, kind=FacilityBlock.Kind.MAINTENANCE,
            starts_at=datetime.combine(day, local_time.min, zone),
            ends_at=datetime.combine(day + timedelta(days=1), local_time.min, zone),
        )
        return
    ScheduleException.objects.update_or_create(facility=facility, date=day, defaults={
        "opens_minute": values["opens"] if kind == "special_hours" else None,
        "closes_minute": values["closes"] if kind == "special_hours" else None,
    })


def establish_venue(application, owner, reviewer):
    data, sports = reviewed_draft(application)
    venue = Venue(slug=f"{slug_base(data['name'])}-{application.reference.hex[:12]}", marketplace_owner=owner,
                  is_published=True)
    apply_profile(venue, data)
    venue.save()
    venue.sports.set(sports.values())
    zone = ZoneInfo(venue.time_zone)
    for index, values in enumerate(data["facilities"], 1):
        facility = apply_facility(Facility(venue=venue, slug=f"{slug_base(values['name'])}-{index}"), values, sports)
        for exception in values["exceptions"]:
            apply_schedule_exception(facility, exception, zone)
        if key := values.get("clientKey"):
            image = application.images.filter(slot="draft-" + key).defer("webp").first()
            if image:
                image.slot = "facility-" + facility.slug
                image.save(update_fields=["slot"])
                facility.image = image_data(image)["url"]
                facility.image_alt = image.alt
                facility.save(update_fields=["image", "image_alt"])
    VenueRoleAssignment.objects.create(user=owner, venue=venue, role=Role.ADMIN, granted_by=reviewer)
    return venue


@transaction.atomic
def review_application(reference, actor, action, version, note):
    admin_only(actor)
    identities = ClubApplication.objects.filter(reference=reference).values("applicant_id", "pk").first()
    if identities is None:
        raise ClubError("Application unavailable.", 404)
    users = lock_accounts(actor.pk, identities["applicant_id"])
    admin_only(users[actor.pk])
    owner = users[identities["applicant_id"]]
    if owner.pk == actor.pk:
        raise ClubError("A different platform administrator must review this application.", 403)
    app = ClubApplication.objects.select_for_update().get(pk=identities["pk"])
    version_check(app, version)
    previous = app.status
    transitions = {
        "review": ({Status.SUBMITTED}, Status.REVIEW),
        "changes": (REVIEWABLE, Status.CHANGES),
        "reject": (REVIEWABLE, Status.REJECTED),
        "approve": (REVIEWABLE, Status.APPROVED),
        "suspend": ({Status.APPROVED}, Status.SUSPENDED),
        "reinstate": ({Status.SUSPENDED}, Status.APPROVED),
    }
    if action not in transitions or previous not in transitions[action][0]:
        raise ClubError("This review action is unavailable for the current status.", 409)
    if action in {"changes", "reject", "suspend"} and not note:
        raise ClubError("Enter a reason for this decision.")
    if action in {"approve", "reinstate"} and not (owner.is_active and owner.email_verified_at and owner.has_usable_password()
                                                  and not (owner.is_staff or owner.is_superuser)):
        raise ClubError("Approval requires an active verified applicant with a password and no platform privileges.", 409)
    if action == "approve":
        app.venue = establish_venue(app, owner, actor)
    if action in {"suspend", "reinstate"}:
        venue = Venue.objects.select_for_update().get(pk=app.venue_id)
        list(Facility.objects.select_for_update().filter(venue=venue).order_by("pk").values_list("pk", flat=True))
        venue.is_published = action == "reinstate"
        venue.save(update_fields=["is_published"])
    app.status = transitions[action][1]
    app.version += 1
    app.save()
    audit(app, actor, action, previous, note)
    return app


def owned_venue(user, slug, *, lock=False):
    rows = Venue.objects.filter(slug=slug, pk__in=club_admin_roles(user).values("venue_id"))
    venue = (rows.select_for_update() if lock else rows).first()
    if venue is None:
        raise ClubError("Club workspace unavailable.", 404)
    return venue


@mysql_transaction(lambda: ClubError("Reservations are busy. Try again.", 503))
def cancel_owner_reservation(actor, slug, reference, reason):
    from reservations.models import Reservation
    from reservations.service import record_cancellation

    venue = owned_venue(actor, slug)
    scoped = Reservation.objects.filter(reference=reference, facility__venue=venue)
    row = scoped.values("customer_id", "facility_id").first()
    if row is None:
        raise ClubError("Reservation unavailable.", 404)
    current = lock_accounts(actor.pk, row["customer_id"]).get(actor.pk)
    if current is None or not current.is_active or not current.email_verified_at or (
        current.get_session_auth_hash() != actor.get_session_auth_hash()
    ):
        raise ClubError("Sign in again to continue.", 403)
    venue = owned_venue(current, slug, lock=True)
    Facility.objects.select_for_update().get(pk=row["facility_id"], venue=venue)
    # A locking read sees the result of any customer cancellation that won the lock.
    reservation = Reservation.objects.select_for_update().get(reference=reference, facility_id=row["facility_id"])
    if reservation.status == Reservation.Status.CANCELLED:
        return
    now = timezone.now()
    if now >= reservation.starts_at or now > reservation.cancel_until:
        raise ClubError("The cancellation cutoff has passed.", 409)
    record_cancellation(reservation, current, reason, now)
    audit(venue.club_application, current, "reservation_cancelled", note=reference)


@transaction.atomic
def save_profile(user, slug, values):
    venue = owned_venue(user, slug, lock=True)
    inventory = list(Facility.objects.select_for_update().filter(venue=venue).order_by("pk"))
    allowed = resolve_sports(values["sports"])
    allowed_ids = {sport.pk for sport in allowed}
    if any(set(facility.sports.values_list("pk", flat=True)) - allowed_ids for facility in inventory):
        raise ClubError("Update the affected facilities before removing a supported sport.", 409)
    apply_profile(venue, values)
    venue.save()
    venue.sports.set(allowed)
    for facility in inventory:
        facility.venue = venue
        ensure_inventory_preserves_reservations(facility)
    audit(venue.club_application, user, "profile")
    return venue


@transaction.atomic
def save_facility(user, slug, facility_slug, values):
    venue = owned_venue(user, slug, lock=True)
    if facility_slug:
        facility = Facility.objects.select_for_update().filter(venue=venue, slug=facility_slug).first()
        if facility is None:
            raise ClubError("Facility unavailable.", 404)
    else:
        facility = Facility(venue=venue, slug=f"{slug_base(values['name'])}-{uuid4().hex[:10]}")
    allowed = dict(venue.sports.filter(is_published=True).values_list("slug", "pk"))
    apply_facility(facility, values, allowed)
    ensure_inventory_preserves_reservations(facility)
    audit(venue.club_application, user, "facility", note=facility.slug)
    return facility


@transaction.atomic
def change_staff(actor, slug, email, role, change):
    target = User.objects.filter(email=email, is_active=True, email_verified_at__isnull=False).first()
    if target is None or target.email != email or target.pk == actor.pk or target.is_staff or target.is_superuser:
        raise ClubError("Select an existing verified staff account.", 404)
    accounts = lock_accounts(actor.pk, target.pk)
    target = accounts.get(target.pk)
    if (len(accounts) != 2 or target is None or not target.is_active or not target.email_verified_at
            or target.email != email or target.is_staff or target.is_superuser):
        raise ClubError("Staff account unavailable.", 409)
    venue = owned_venue(accounts[actor.pk], slug, lock=True)
    grants = VenueRoleAssignment.objects.filter(user=target, venue=venue, role=role)
    if role not in STAFF_ROLES:
        raise ClubError("This role requires platform authorization.", 403)
    if change == "grant":
        if not target.has_usable_password():
            raise ClubError("The staff account must set a password before receiving operational access.", 409)
        grant, created = VenueRoleAssignment.objects.get_or_create(
            user=target, venue=venue, role=role, defaults={"granted_by": actor},
        )
        if not created and grant.revoked_at:
            grant.revoked_at = grant.revoked_by = None
            grant.granted_by = actor
            grant.granted_at = timezone.now()
            grant.save(update_fields=["revoked_at", "revoked_by", "granted_by", "granted_at"])
    else:
        grants.filter(revoked_at__isnull=True).update(revoked_at=timezone.now(), revoked_by=actor)
    audit(venue.club_application, actor, f"staff_{change}", note=f"{role} for account {target.pk}")
