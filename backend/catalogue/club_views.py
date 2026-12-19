from io import BytesIO
from zoneinfo import ZoneInfo

from django.db import transaction
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.urls import path
from django.utils.cache import add_never_cache_headers
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.models import User
from config.workflow_policy import synthetic_data_visible, workflows_enabled
from reservations.models import Reservation
from reservations.service import InventoryConflict, ensure_inventory_preserves_reservations

from .club_forms import ClosureForm, ClubProfileForm, FacilityForm, validate_draft_shape
from .club_service import (
    EDITABLE, PROFILE_FIELDS, STAFF_ROLES, ClubError, Status, admin_only, application_data, apply_schedule_exception,
    audit, cancel_owner_reservation, change_staff, fresh_proof, image_data,
    owned_venue, review_application, reviewed_draft, save_facility, save_profile, version_check,
)
from .facility_views import facilities, facility_payload, paginated, published_sports, venue_payload, venues
from .models import ClubApplication, ClubImage, Facility


def verified(request):
    if not request.user.email_verified_at:
        raise PermissionDenied("Verify your email to continue.")


def error_response(error):
    return Response({"message": error.message, "code": "club_request"}, status=error.status)


def guarded(methods):
    def decorate(view):
        @api_view(methods)
        def wrapped(request, **keys):
            verified(request)
            try:
                return view(request, **keys)
            except ClubError as error:
                return error_response(error)
            except InventoryConflict as error:
                return Response({"message": str(error), "code": "inventory_conflict"}, status=409)
        return wrapped
    return decorate


def limits(data, keys):
    if not isinstance(data, dict) or data.keys() - set(keys):
        raise serializers.ValidationError("Send only supported fields.")


@guarded(["GET", "POST"])
def applications(request):
    rows = ClubApplication.objects.filter(applicant=request.user)
    if request.method == "GET":
        return Response({"applications": [application_data(row) for row in rows.select_related("venue").order_by("-updated_at")[:50]]})
    limits(request.data, ())
    with transaction.atomic():
        User.objects.select_for_update().get(pk=request.user.pk)
        if rows.filter(status__in=[Status.DRAFT, Status.CHANGES]).count() >= 12:
            raise ClubError("Resume an existing draft before opening another.", 409)
        app = rows.create(applicant=request.user)
        audit(app, request.user, "started")
        return Response(application_data(app, detail=True), status=201)


@guarded(["GET", "PATCH", "POST"])
def application(request, reference):
    rows = ClubApplication.objects.filter(reference=reference, applicant=request.user)
    if request.method == "GET":
        app = rows.select_related("venue").first()
        if app is None:
            raise ClubError("Application unavailable.", 404)
        return Response(application_data(app, detail=True))
    with transaction.atomic():
        app = rows.select_for_update().first()
        if app is None:
            raise ClubError("Application unavailable.", 404)
        if app.status not in EDITABLE:
            raise ClubError("Only a draft or a requested revision can be edited.", 409)
        limits(request.data, ("version", "draft") if request.method == "PATCH" else ("version",))
        version_check(app, request.data.get("version"))
        if request.method == "PATCH":
            draft = request.data.get("draft")
            validate_draft_shape(draft)
            app.draft = draft
        else:
            if not request.user.has_usable_password():
                raise ClubError("Set an account password in Account Security before submitting.", 409)
            reviewed_draft(app, submitting=True)
            previous = app.status
            app.status = Status.SUBMITTED
            audit(app, request.user, "submitted", previous)
        app.version += 1
        app.save()
        return Response(application_data(app, detail=True))


@guarded(["GET"])
def reviews(request):
    admin_only(request.user)
    rows = ClubApplication.objects.exclude(status=Status.DRAFT).select_related("venue").order_by("-updated_at")
    return paginated(request, "applications", rows, application_data)


@guarded(["GET", "POST"])
def review(request, reference):
    admin_only(request.user)
    if request.method == "GET":
        app = ClubApplication.objects.exclude(status=Status.DRAFT).select_related("venue").filter(reference=reference).first()
        if app is None:
            raise ClubError("Application unavailable.", 404)
        return Response(application_data(app, detail=True))
    limits(request.data, ("action", "version", "note"))
    fresh_proof(request)
    note = serializers.CharField(max_length=500, allow_blank=True).run_validation(request.data.get("note", ""))
    action = serializers.CharField(max_length=12).run_validation(request.data.get("action", ""))
    app = review_application(reference, request.user, action, request.data.get("version"), note)
    return Response(application_data(app, detail=True))


def club_summary(venue, images):
    return {**venue_payload(venue), **{key: venue.club_details.get(key, "") for key in PROFILE_FIELDS},
            "city": venue.city, "locality": venue.locality,
            "images": {row.slot: image_data(row) for row in images if row.slot in {"cover", "logo"}}}


def club_rows():
    return venues().filter(marketplace_owner__isnull=False).prefetch_related(
        published_sports(), "club_application",
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def directory(request):
    from django.db.models import Prefetch
    rows = club_rows().prefetch_related(
        Prefetch("club_application__images", queryset=ClubImage.objects.filter(slot__in=["logo", "cover"]).defer("webp")),
        Prefetch("facilities", queryset=facilities().only("id", "venue_id", "name", "slug", "facility_type").select_related(None),
                 to_attr="listed_facilities"),
    )
    for key, column in (("q", "name"), ("city", "city"), ("locality", "locality")):
        if value := request.query_params.get(key, "").strip()[:90]:
            rows = rows.filter(**{column + "__icontains": value})
    if sport := request.query_params.get("sport", "")[:50]:
        rows = rows.filter(sports__slug=sport, sports__is_published=True)
    if kind := request.query_params.get("type", "")[:12]:
        rows = rows.filter(facilities__in=facilities().filter(facility_type=kind))
    return paginated(request, "clubs", rows.distinct(), lambda row: {
        **club_summary(row, row.club_application.images.all()),
        "facilities": [{"slug": item.slug, "name": item.name, "type": item.facility_type} for item in row.listed_facilities[:6]],
    })


@api_view(["GET"])
@permission_classes([AllowAny])
def public_club(request, slug):
    venue = club_rows().filter(slug=slug).first()
    if venue is None:
        return Response({"message": "Club unavailable."}, status=404)
    return Response({**club_summary(venue, venue.club_application.images.defer("webp")),
                     **paginated(request, "facilities", facilities().filter(venue=venue).prefetch_related(
                         published_sports(), "operating_periods"), facility_payload).data})


def inventory_data(facility):
    return {
        "slug": facility.slug, "name": facility.name, "description": facility.description, "type": facility.facility_type,
        "setting": facility.playing_environment or "mixed", "capacity": facility.participant_capacity,
        "published": facility.is_published and facility.is_active, "slotMinutes": facility.slot_minutes,
        "sports": [sport.slug for sport in facility.sports.all()],
        "hours": [{"weekday": row.weekday, "opens": row.opens_minute, "closes": row.closes_minute}
                  for row in facility.operating_periods.all()],
    }


@guarded(["GET", "PATCH"])
def workspace(request, slug):
    venue = owned_venue(request.user, slug)
    if request.method == "PATCH":
        form = ClubProfileForm(data=request.data)
        form.is_valid(raise_exception=True)
        venue = save_profile(request.user, slug, form.validated_data)
    venue = venue_details(venue.pk)
    return Response({"club": club_summary(venue, venue.club_application.images.defer("webp")),
                     "reference": str(venue.club_application.reference),
                     "facilities": [inventory_data(item) for item in venue.facilities.prefetch_related("sports", "operating_periods").order_by("name")],
                     "staff": [{"email": grant.user.email, "role": grant.role}
                               for grant in venue.venueroleassignment_set.filter(revoked_at__isnull=True).exclude(
                                   user=request.user).select_related("user").order_by("role", "user__email")[:100]],
                     "reservations": [{"reference": row.reference, "facility": row.facility.name, "status": row.status,
                                       "canCancel": row.status == Reservation.Status.CONFIRMED and row.cancel_until >= timezone.now(),
                                       "startsAt": row.starts_at.isoformat()} for row in Reservation.objects.filter(
                                           facility__venue=venue, ends_at__gt=timezone.now()
                                       ).select_related("facility").order_by("starts_at")[:15]]})


def venue_details(pk):
    return venues().select_related("club_application").prefetch_related(published_sports()).get(pk=pk)


@guarded(["POST"])
def reservation_cancel(request, slug, reference):
    limits(request.data, ("reason",))
    reason = serializers.CharField(max_length=200, allow_blank=False).run_validation(request.data.get("reason"))
    cancel_owner_reservation(request.user, slug, reference, reason)
    return Response({"saved": True})


@guarded(["GET", "POST", "PATCH"])
def membership_plans(request, slug, plan_slug=None):
    from memberships.owner_catalogue import OwnerTerms, current_terms, write_terms

    if (request.method == "PATCH") != (plan_slug is not None):
        raise ClubError("Method unavailable for this resource.", 405)
    venue = owned_venue(request.user, slug)
    if request.method == "GET":
        return Response({"plans": current_terms(venue)}, headers={"Cache-Control": "no-store"})
    limits(request.data, ("version", "terms") if plan_slug else ("creationId", "terms"))
    expected = serializers.IntegerField(min_value=1).run_validation(request.data["version"]) if (
        plan_slug and "version" in request.data
    ) else None
    if plan_slug and expected is None:
        raise serializers.ValidationError({"version": "Send the current plan version."})
    creation_id = None if plan_slug else serializers.UUIDField().run_validation(request.data.get("creationId"))
    terms = None
    if not plan_slug or request.data.get("terms", {}) is not None:
        form = OwnerTerms(data=request.data.get("terms"))
        form.is_valid(raise_exception=True)
        terms = form.validated_data
    try:
        write_terms(request.user, slug, plan_slug, expected, terms, creation_id)
    except ValidationError as error:
        raise serializers.ValidationError(error.messages) from error
    return Response({"saved": True}, status=201 if not plan_slug else 200)


@guarded(["POST", "PATCH"])
def facility_write(request, slug, facility_slug=None):
    if (facility_slug is None) != (request.method == "POST"):
        raise ClubError("Method unavailable for this resource.", 405)
    form = FacilityForm(data=request.data)
    form.is_valid(raise_exception=True)
    result = save_facility(request.user, slug, facility_slug, form.validated_data)
    return Response(inventory_data(result), status=200 if facility_slug else 201)


@guarded(["POST"])
def closure(request, slug, facility_slug):
    form = ClosureForm(data=request.data)
    form.is_valid(raise_exception=True)
    values = form.validated_data
    with transaction.atomic():
        venue = owned_venue(request.user, slug, lock=True)
        row = Facility.objects.select_for_update().filter(venue=venue, slug=facility_slug).first()
        if row is None:
            raise ClubError("Facility unavailable.", 404)
        day = values["date"]
        zone = ZoneInfo(venue.time_zone)
        if day < timezone.localdate(timezone=zone):
            raise ClubError("Choose a current or future venue-local date.")
        apply_schedule_exception(row, values, zone)
        ensure_inventory_preserves_reservations(row)
        audit(venue.club_application, request.user, "schedule", note=f"{values['kind']} for {row.slug} on {day}")
    return Response({"saved": True})


@guarded(["POST"])
def staff(request, slug):
    fresh_proof(request)
    limits(request.data, ("email", "role", "action"))
    email = User.objects.normalize_email(serializers.EmailField().run_validation(request.data.get("email")))
    role = serializers.ChoiceField(STAFF_ROLES).run_validation(request.data.get("role"))
    action = serializers.ChoiceField(["grant", "revoke"]).run_validation(request.data.get("action"))
    change_staff(request.user, slug, email, role, action)
    return Response({"saved": True})


@guarded(["POST"])
def upload(request, reference, slot):
    maximum = 2 * 1024 * 1024
    length = request.META.get("CONTENT_LENGTH") or "0"
    if not length.isdecimal() or int(length) > maximum + 8192:
        raise ClubError("Upload an image of at most 2 MB.", 413)
    app = ClubApplication.objects.filter(reference=reference, applicant=request.user).first()
    if app is None:
        raise ClubError("Application unavailable.", 404)
    source = request.FILES.get("image")
    alt = serializers.CharField(max_length=180).run_validation(request.data.get("alt", ""))
    if not source or source.size > maximum:
        raise ClubError("Upload a JPEG, PNG or WebP image of at most 2 MB.")
    try:
        with Image.open(source, formats=["JPEG", "PNG", "WEBP"]) as original:
            if original.width * original.height > 8_000_000 or getattr(original, "n_frames", 1) != 1:
                raise ClubError("Choose a single image under 8 megapixels.")
            original.thumbnail((1440, 1440))
            image = ImageOps.exif_transpose(original).convert("RGBA" if slot == "logo" else "RGB")
            buffer = BytesIO()
            image.save(buffer, "WEBP", quality=82)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        raise ClubError("The uploaded image could not be decoded.") from None
    with transaction.atomic():
        venue = owned_venue(request.user, app.venue.slug, lock=True) if app.venue_id else None
        app = ClubApplication.objects.select_for_update().get(pk=app.pk)
        if app.status not in EDITABLE and not (venue and app.status == Status.APPROVED):
            raise ClubError("Images cannot change while this application is under review.", 409)
        facility = None
        draft_facility = (not venue and slot.startswith("draft-") and any(
            item.get("clientKey") == slot.removeprefix("draft-") for item in app.draft.get("facilities", [])
        ))
        if slot not in {"cover", "logo"} and not draft_facility:
            facility = Facility.objects.select_for_update().filter(venue=venue, slug=slot.removeprefix("facility-")).first() if venue and slot.startswith("facility-") else None
            if facility is None:
                raise ClubError("Facility unavailable.", 404)
        row, _ = ClubImage.objects.update_or_create(application=app, slot=slot, defaults={
            "uploader": request.user, "alt": alt, "webp": buffer.getvalue(),
        })
        if facility:
            facility.image = image_data(row)["url"]
            facility.image_alt = alt
            facility.save(update_fields=["image", "image_alt"])
        audit(app, request.user, "image", note=slot)
    return Response(image_data(row))


@api_view(["GET"])
@permission_classes([AllowAny])
def media(request, reference):
    row = ClubImage.objects.select_related("application__venue").filter(reference=reference).first()
    if row is None:
        return Response(status=404)
    venue = row.application.venue
    public = (row.application.status == Status.APPROVED and venue and venue.is_published
              and (synthetic_data_visible() or not venue.is_synthetic))
    if public and row.slot not in {"cover", "logo"}:
        public = row.slot.startswith("facility-") and facilities().filter(
            venue=venue, slug=row.slot.removeprefix("facility-"), image=image_data(row)["url"],
        ).exists()
    private = workflows_enabled() and request.user.is_authenticated and request.user.is_active and request.user.email_verified_at and (
        request.user.pk == row.application.applicant_id or request.user.is_staff and request.user.is_superuser)
    if venue and venue.is_synthetic and not synthetic_data_visible():
        private = False
    if not (public or private):
        return Response(status=404)
    response = HttpResponse(bytes(row.webp), content_type="image/webp")
    response["X-Content-Type-Options"] = "nosniff"
    add_never_cache_headers(response)
    return response


urlpatterns = [
    path("clubs/", directory),
    path("clubs/media/<uuid:reference>/", media),
    path("clubs/<slug:slug>/", public_club),
    path("club-owner/applications/", applications),
    path("club-owner/applications/<uuid:reference>/", application),
    path("club-owner/applications/<uuid:reference>/media/<slug:slot>/", upload),
    path("club-owner/workspaces/<slug:slug>/", workspace),
    path("club-owner/workspaces/<slug:slug>/reservations/<str:reference>/cancel/", reservation_cancel),
    path("club-owner/workspaces/<slug:slug>/membership-plans/", membership_plans),
    path("club-owner/workspaces/<slug:slug>/membership-plans/<slug:plan_slug>/", membership_plans),
    path("club-owner/workspaces/<slug:slug>/facilities/", facility_write),
    path("club-owner/workspaces/<slug:slug>/facilities/<slug:facility_slug>/", facility_write),
    path("club-owner/workspaces/<slug:slug>/facilities/<slug:facility_slug>/closures/", closure),
    path("club-owner/workspaces/<slug:slug>/staff/", staff),
    path("club-review/", reviews),
    path("club-review/<uuid:reference>/", review),
]
