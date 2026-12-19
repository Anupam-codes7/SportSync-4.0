import re
from datetime import date, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from config.workflow_policy import synthetic_data_visible
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from reservations.service import confirmed_intervals, training_intervals, within_booking_window
from sports_events.availability import facility_events

from .availability import operating_periods, schedule_slots
from .models import Facility, Sport, Venue


def published_sports():
    return Prefetch(
        "sports", queryset=Sport.objects.filter(is_published=True).only("slug", "name"), to_attr="public_sports",
    )


def venues():
    result = Venue.objects.filter(is_published=True)
    if not synthetic_data_visible():
        result = result.filter(is_synthetic=False)
    return result.order_by("name", "slug")


def facilities():
    return Facility.objects.filter(
        venue__in=venues(), is_published=True, is_active=True,
    ).select_related("venue").order_by("name", "venue__slug", "slug")


def sports_payload(record):
    return [{"slug": sport.slug, "name": sport.name} for sport in record.public_sports]


def venue_payload(venue):
    return {
        "slug": venue.slug, "name": venue.name, "description": venue.description,
        "timeZone": venue.time_zone, "isSynthetic": venue.is_synthetic, "sports": sports_payload(venue),
    }


def facility_payload(facility):
    return {
        "slug": facility.slug, "name": facility.name, "description": facility.description,
        "venue": {"slug": facility.venue.slug, "name": facility.venue.name,
                  **({"city": facility.venue.city, "locality": facility.venue.locality} if facility.venue.city else {})},
        "timeZone": facility.venue.time_zone, "isSynthetic": facility.venue.is_synthetic,
        "type": facility.facility_type, "participantCapacity": facility.participant_capacity,
        "bookableUnits": 1, "slotMinutes": facility.slot_minutes, "amenities": facility.amenities,
        "image": facility.image or None, "imageAlt": facility.image_alt or None, "sports": sports_payload(facility),
        "operatingHours": [
            {"weekday": period.weekday, "opensMinute": period.opens_minute, "closesMinute": period.closes_minute}
            for period in facility.operating_periods.all()
        ],
    }


def paginated(request, key, queryset, serialize):
    pagination = LimitOffsetPagination()
    pagination.default_limit = 24
    pagination.max_limit = 50
    page = pagination.paginate_queryset(queryset, request)
    return Response({
        key: [serialize(item) for item in page],
        "count": pagination.count, "next": pagination.get_next_link(), "previous": pagination.get_previous_link(),
    })


class FacilityFilters(serializers.Serializer):
    venue = serializers.SlugField(max_length=50, required=False)
    sport = serializers.SlugField(max_length=50, required=False)
    type = serializers.ChoiceField(choices=Facility.Type.values, required=False)


class VenueList(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return paginated(request, "venues", venues().prefetch_related(published_sports()), venue_payload)


class VenueDetail(APIView):
    permission_classes = [AllowAny]

    def get(self, request, venue_slug):
        venue = get_object_or_404(venues().prefetch_related(published_sports()), slug=venue_slug)
        return Response(venue_payload(venue))


class FacilityList(APIView):
    permission_classes = [AllowAny]

    def get(self, request, venue_slug=None):
        filters = FacilityFilters(data=request.query_params)
        filters.is_valid(raise_exception=True)
        values = filters.validated_data
        queryset = facilities().prefetch_related(published_sports(), "operating_periods")
        if venue_slug:
            get_object_or_404(venues(), slug=venue_slug)
            queryset = queryset.filter(venue__slug=venue_slug)
        if "venue" in values:
            queryset = queryset.filter(venue__slug=values["venue"])
        if "sport" in values:
            queryset = queryset.filter(sports__slug=values["sport"], sports__is_published=True)
        if "type" in values:
            queryset = queryset.filter(facility_type=values["type"])
        return paginated(request, "facilities", queryset, facility_payload)


class FacilityDetail(APIView):
    permission_classes = [AllowAny]

    def get(self, request, venue_slug, facility_slug):
        facility = get_object_or_404(
            facilities().prefetch_related(published_sports(), "operating_periods"),
            venue__slug=venue_slug, slug=facility_slug,
        )
        return Response(facility_payload(facility))


class FacilityAvailability(APIView):
    permission_classes = [AllowAny]

    def get(self, request, venue_slug, facility_slug):
        facility = get_object_or_404(facilities(), venue__slug=venue_slug, slug=facility_slug)
        requested = request.query_params.getlist("date")
        try:
            if len(requested) != 1 or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", requested[0]):
                raise ValueError
            day = date.fromisoformat(requested[0])
        except ValueError:
            raise serializers.ValidationError({"date": ["Provide one date in YYYY-MM-DD format."]}) from None
        try:
            zone = ZoneInfo(facility.venue.time_zone)
        except (ValueError, ZoneInfoNotFoundError):
            return Response({"detail": "The facility schedule is temporarily unavailable."}, status=503)
        now = timezone.now()
        today = now.astimezone(zone).date()
        if not today <= day <= today + timedelta(days=90):
            raise serializers.ValidationError({"date": ["Choose a date from venue-local today through 90 days ahead."]})
        periods = operating_periods(facility, day)
        slots = schedule_slots(facility, day, zone, periods, now)
        return Response(self.payload(facility, day, zone, now, periods, slots), headers={"Cache-Control": "no-store"})

    def payload(self, facility, day, zone, now, periods, slots):
        return {
            "venueSlug": facility.venue.slug, "facilitySlug": facility.slug, "date": day.isoformat(),
            "timeZone": facility.venue.time_zone, "participantCapacity": facility.participant_capacity,
            "bookableUnits": 1, "slotMinutes": facility.slot_minutes, "mode": "schedule_only",
            "status": "available" if slots else "no_slots" if periods else "closed",
            "effectiveHours": [{"opensMinute": start, "closesMinute": end} for start, end in periods],
            "slots": [{
                "startsAt": start.isoformat(), "endsAt": end.isoformat(),
                "localStartsAt": start.astimezone(zone).isoformat(), "localEndsAt": end.astimezone(zone).isoformat(),
            } for start, end in slots],
        }


class BookingAvailability(FacilityAvailability):
    def payload(self, facility, day, zone, now, periods, slots):
        payload = super().payload(facility, day, zone, now, periods, slots)
        occupancy = []
        if slots:
            start, end = slots[0][0], max(end for _, end in slots)
            occupancy = list(confirmed_intervals(facility, start, end).values_list("starts_at", "ends_at"))
            occupancy.extend(training_intervals(facility, start, end).values_list("starts_at", "ends_at"))
            occupancy.extend(facility_events(facility, start, end).values_list("starts_at", "ends_at"))
        count = 0
        for (start, end), slot in zip(slots, payload["slots"], strict=True):
            occupied = any(start < stop and end > begin for begin, stop in occupancy)
            eligible = within_booking_window(start, zone, now)
            bookable = eligible and not occupied
            count += bookable
            slot.update(scheduleEligible=True, occupied=occupied, policyEligible=eligible, bookable=bookable)
        payload.update(mode="reservation_aware", bookableCount=count)
        return payload
