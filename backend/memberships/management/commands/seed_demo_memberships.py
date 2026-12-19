from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalogue.models import Venue
from memberships.models import MembershipBenefit, MembershipPlan, MembershipPlanVersion, MembershipPrice
from memberships.service import publish_synthetic_fixture


COMMON = (
    ("athlete_pass", "planned", "Digital athlete pass", "A future pass linked to verified membership validity.", None),
    ("member_access", "descriptive", "Standard member access", "Overview of the proposed standard member access category.", None),
    ("membership_history", "planned", "Membership history", "A future record of the member's subscription activity.", None),
)
PLANS = (
    ("silver", "Silver", "titanium-silver", 99_900, 999_900,
     "Standard membership features in the demonstration catalogue.", ()),
    ("gold", "Gold", "championship-gold", 199_900, 1_999_900,
     "Standard membership features with proposed facility and coaching discounts.", (
         ("facility_discount", "planned", "Eligible facility discount", "Proposed 10% discount for eligible facility bookings.", 1000),
         ("coaching_discount", "planned", "Eligible coaching discount", "Proposed 5% discount for eligible coaching.", 500),
     )),
    ("platinum", "Platinum", "velocity-blue", 349_900, 3_499_900,
     "Core membership features with proposed discounts, priority booking and programme eligibility.", (
         ("facility_discount", "planned", "Eligible facility discount", "Proposed 20% discount for eligible facility bookings.", 2000),
         ("coaching_discount", "planned", "Eligible coaching discount", "Proposed 10% discount for eligible coaching.", 1000),
         ("booking_priority", "planned", "Priority booking", "A proposed booking privilege. Rules and eligibility are pending.", None),
         ("programme_eligibility", "planned", "Exclusive programme eligibility", "A proposed benefit for future eligible programmes.", None),
     )),
)


class Command(BaseCommand):
    help = "Seed provisional development memberships at the published synthetic demo venue."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED:
            raise CommandError("Membership fixtures require the isolated local identity environment.")
        self.seed_memberships(publish_synthetic_fixture)

    def seed_memberships(self, publish):
        venue = Venue.objects.filter(slug="demo-velocity-arena", is_synthetic=True, is_published=True).first()
        if venue is None:
            raise CommandError("Seed the published synthetic venue with seed_demo_facilities first.")
        count = 0
        for order, (slug, name, appearance, monthly, annual, summary, extra) in enumerate(PLANS, 1):
            plan, _ = MembershipPlan.objects.get_or_create(slug=slug, defaults={"is_synthetic": True})
            plan = MembershipPlan.objects.select_for_update().get(pk=plan.pk)
            if not plan.is_synthetic:
                raise CommandError(f"The {slug!r} slug already belongs to a non-synthetic plan.")
            if plan.versions.exists():
                continue
            version = MembershipPlanVersion.objects.create(
                plan=plan, number=1, name=name, tier=slug, summary=summary,
                description=f"{summary} The amounts are provisional demonstration prices.",
                appearance=appearance, display_order=order * 10, venue=venue,
            )
            MembershipPrice.objects.create(version=version, interval="monthly", amount_minor=monthly)
            MembershipPrice.objects.create(version=version, interval="annual", amount_minor=annual)
            for position, (kind, status, label, description, discount) in enumerate(COMMON + extra, 1):
                MembershipBenefit.objects.create(
                    version=version, kind=kind, status=status, name=label, description=description,
                    discount_bps=discount, display_order=position * 10,
                )
            publish(version.pk)
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Published {count} new synthetic membership plan versions."))
