from hashlib import sha256

from django.db.models import OuterRef, Q, Subquery
from rest_framework import serializers

from accounts.security import lock_accounts
from catalogue.club_service import ClubError, audit, owned_venue
from config.mysql_transactions import mysql_transaction

from .models import MAX_PRICE_MINOR, MembershipBenefit, MembershipPlan, MembershipPlanVersion, MembershipPrice
from .service import publish_locked, retire_locked
from .views import plan_payload


class OwnerPrice(serializers.Serializer):
    interval = serializers.ChoiceField(MembershipPrice.Interval.values)
    amountMinor = serializers.IntegerField(min_value=0, max_value=MAX_PRICE_MINOR)


class OwnerBenefit(serializers.Serializer):
    kind = serializers.ChoiceField(MembershipBenefit.Kind.values)
    status = serializers.ChoiceField(["descriptive", "planned"])
    name = serializers.CharField(max_length=100)
    description = serializers.CharField(max_length=320)
    discountBps = serializers.IntegerField(min_value=1, max_value=10000, allow_null=True)


class OwnerTerms(serializers.Serializer):
    name = serializers.CharField(max_length=90)
    summary = serializers.CharField(max_length=240)
    description = serializers.CharField(max_length=4000)
    acceptsNewPurchases = serializers.BooleanField()
    prices = OwnerPrice(many=True, allow_empty=False, max_length=2)
    benefits = OwnerBenefit(many=True, allow_empty=False, max_length=len(MembershipBenefit.Kind.values))


def scoped_plans(venue):
    # The whole version lineage must belong to this venue. Legacy global plans
    # and mixed lineages remain with platform catalogue management.
    foreign = MembershipPlanVersion.objects.filter(Q(venue__isnull=True) | ~Q(venue=venue)).values("plan_id")
    return MembershipPlan.objects.filter(versions__venue=venue).exclude(pk__in=foreign).distinct()


def current_terms(venue):
    state = MembershipPlanVersion.State
    latest = MembershipPlanVersion.objects.filter(plan=OuterRef("plan_id")).exclude(
        state=state.DRAFT,
    ).order_by("-number").values("pk")[:1]
    versions = MembershipPlanVersion.objects.filter(
        pk=Subquery(latest), plan__in=scoped_plans(venue),
    ).select_related("plan", "venue").prefetch_related("prices", "benefits")
    return [plan_payload(version, {}, venue.pk) | {"state": version.state} for version in versions.order_by("plan__slug")]


def terms_match(version, incoming):
    stored = plan_payload(version, {}, version.venue_id)
    prices = [{"interval": item["interval"], "amountMinor": item["amountMinor"]} for item in stored["prices"]]
    return (
        all(stored[key] == incoming[key] for key in ("name", "summary", "description"))
        and stored["availability"]["acceptsNewPurchases"] == incoming["acceptsNewPurchases"]
        and sorted(prices, key=lambda item: item["interval"]) == sorted(incoming["prices"], key=lambda item: item["interval"])
        and sorted(stored["benefits"], key=lambda item: item["kind"]) == sorted(incoming["benefits"], key=lambda item: item["kind"])
    )


@mysql_transaction(lambda: ClubError("Membership plans are busy. Try again.", 503))
def write_terms(actor, venue_slug, plan_slug, expected, terms, creation_id=None):
    current = lock_accounts(actor.pk).get(actor.pk)
    if current is None or not current.is_active or not current.email_verified_at or (
        current.get_session_auth_hash() != actor.get_session_auth_hash()
    ):
        raise ClubError("Sign in again to continue.", 403)
    venue = owned_venue(current, venue_slug, lock=True)
    state = MembershipPlanVersion.State
    previous = None
    if plan_slug:
        plan_id = scoped_plans(venue).filter(slug=plan_slug).values_list("pk", flat=True).first()
        if plan_id is None:
            raise ClubError("Membership plan unavailable.", 404)
        plan = MembershipPlan.objects.select_for_update().get(pk=plan_id)
        versions = list(plan.versions.select_for_update().order_by("-number"))
        if any(version.venue_id != venue.pk or version.state == state.DRAFT for version in versions):
            raise ClubError("This plan is managed by the platform catalogue.", 409)
        previous = versions[0]
        if previous.number != expected:
            raise ClubError("This plan has changed. Reload its current terms and try again.", 409)
        if terms is None and previous.state == state.RETIRED:
            return
    else:
        identity = sha256(f"{venue.pk}:{creation_id}".encode()).hexdigest()[:32]
        slug = "club-" + identity
        plan = MembershipPlan.objects.select_for_update().filter(slug=slug).first()
        if plan:
            original = plan.versions.select_related("plan", "venue").filter(venue=venue, number=1).first()
            if original and original.state != state.DRAFT and terms_match(original, terms):
                return
            raise ClubError("This creation request has already been used. Reload the membership plans.", 409)
        plan = MembershipPlan.objects.create(slug=slug, is_synthetic=venue.is_synthetic)
    if terms is not None:
        version = MembershipPlanVersion.objects.create(
            plan=plan, venue=venue, number=previous.number + 1 if previous else 1,
            name=terms["name"], summary=terms["summary"], description=terms["description"],
            tier=previous.tier if previous else plan.slug,
            appearance=previous.appearance if previous else MembershipPlanVersion.Appearance.VELOCITY,
            accepts_new_purchases=terms["acceptsNewPurchases"],
        )
        for price in terms["prices"]:
            MembershipPrice.objects.create(version=version, interval=price["interval"], amount_minor=price["amountMinor"])
        for benefit in terms["benefits"]:
            MembershipBenefit.objects.create(version=version, kind=benefit["kind"], status=benefit["status"],
                                             name=benefit["name"], description=benefit["description"],
                                             discount_bps=benefit["discountBps"])
    if previous and previous.state == state.PUBLISHED:
        retire_locked(previous)
    if terms is None:
        audit(venue.club_application, current, "membership_retired", note=plan.slug)
        return
    publish_locked(version)
    audit(venue.club_application, current, "membership_published", note=f"{plan.slug} v{version.number}")
