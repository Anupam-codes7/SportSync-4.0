from django.conf import settings
from config.workflow_policy import synthetic_data_visible
from django.db.models import Q
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from catalogue.facility_views import paginated, venues
from commerce.models import TaxProfile

from .models import MembershipPlanVersion, MembershipPrice


class MembershipFilters(serializers.Serializer):
    venue = serializers.SlugField(max_length=50, required=False)


def current_versions(request):
    filters = MembershipFilters(data=request.query_params)
    filters.is_valid(raise_exception=True)
    visible_venues = venues().order_by()
    versions = MembershipPlanVersion.objects.filter(state=MembershipPlanVersion.State.PUBLISHED)
    versions = versions.filter(Q(venue__isnull=True) | Q(venue__in=visible_venues))
    if not synthetic_data_visible():
        versions = versions.filter(plan__is_synthetic=False)
    if slug := filters.validated_data.get("venue"):
        venue = visible_venues.filter(slug=slug).first()
        if venue is None:
            raise NotFound("Venue unavailable.")
        versions = versions.filter(Q(venue__isnull=True) | Q(venue=venue))
    return versions.select_related("plan", "venue").prefetch_related("prices", "benefits").order_by("display_order", "plan__slug")


def checkout_profiles(request):
    if not settings.IDENTITY_LOCAL_ENABLED:
        return {}, None
    rows = TaxProfile.objects.filter(state=TaxProfile.State.PUBLISHED).values_list(
        "venue_id", "is_synthetic", "tax_treatment",
    )
    profiles = {venue_id: synthetic and treatment != TaxProfile.Treatment.UNKNOWN for venue_id, synthetic, treatment in rows}
    slug = request.query_params.get("venue")
    return profiles, venues().filter(slug=slug).values_list("pk", flat=True).first() if slug else None


def plan_payload(version, profiles, requested_venue):
    venue = version.venue
    prices = {price.interval: price for price in version.prices.all()}
    return {
        "slug": version.plan.slug, "version": version.number, "name": version.name, "tier": version.tier,
        "summary": version.summary, "description": version.description, "displayOrder": version.display_order,
        "appearance": version.appearance, "isSynthetic": version.plan.is_synthetic or bool(venue and venue.is_synthetic),
        "publishedAt": version.published_at.isoformat(),
        "scope": {"type": "venue", "venue": {"slug": venue.slug, "name": venue.name}} if venue else {"type": "global", "venue": None},
        "availability": {"acceptsNewPurchases": version.accepts_new_purchases,
                         "checkoutEnabled": bool(version.accepts_new_purchases and version.plan.is_synthetic
                                                 and profiles.get(requested_venue or version.venue_id, profiles.get(None)))},
        "prices": [
            {"interval": interval, "currency": prices[interval].currency, "amountMinor": prices[interval].amount_minor}
            for interval in MembershipPrice.Interval.values if interval in prices
        ],
        "benefits": [
            {"kind": benefit.kind, "status": benefit.status, "name": benefit.name,
             "description": benefit.description, "discountBps": benefit.discount_bps}
            for benefit in version.benefits.all()
        ],
    }


class MembershipPlanList(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        versions = current_versions(request)
        profiles, venue = checkout_profiles(request)
        response = paginated(request, "plans", versions, lambda version: plan_payload(version, profiles, venue))
        response["Cache-Control"] = "no-store"
        return response


class MembershipPlanDetail(APIView):
    permission_classes = [AllowAny]

    def get(self, request, slug):
        version = current_versions(request).filter(plan__slug=slug).first()
        if version is None:
            raise NotFound("Membership plan unavailable.")
        return Response(plan_payload(version, *checkout_profiles(request)), headers={"Cache-Control": "no-store"})
