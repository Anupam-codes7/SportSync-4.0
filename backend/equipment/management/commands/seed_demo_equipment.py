from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from catalogue.models import Sport, Venue
from equipment.models import EquipmentAsset, EquipmentAuditEvent, EquipmentItem, EquipmentMaintenance, EquipmentRental, EquipmentRentalAsset, VenueEquipmentStock


def ref(key):
    return uuid5(NAMESPACE_URL, f"sportsync.local/equipment/{key}")


class Command(BaseCommand):
    help = "Add deterministic, non-financial demonstration equipment and historical loan fixtures."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED:
            raise CommandError("Equipment fixtures require the isolated local environment.")
        venue = Venue.objects.filter(slug="demo-velocity-arena", is_synthetic=True).first()
        actor = User.objects.filter(email="attendance-seed@coaching.sportsync.test",
                                    venue_roles__venue=venue, venue_roles__role="admin").first()
        customer = User.objects.filter(email__endswith="@enrolment.sportsync.test", training_enrolments__is_synthetic=True).order_by("pk").first()
        if not venue or not actor or not customer:
            raise CommandError("The synthetic venue, customer and fixture administrator must exist.")
        specs = [
            ("demo-training-racquet", "Graphite practice racquet", "Racquets", "individual", "badminton",
             "A lightweight practice racquet for footwork and controlled rally drills.",
             [("Frame", "Graphite-style composite"), ("Grip", "Textured overgrip")],
             [("String bed", "Open weave for a clear view of the impact area.", 0),
              ("Grip", "Textured grip section for control on repeated strokes.", 42)]),
            ("demo-marker-cones", "Low-profile marker cones", "Training markers", "bulk", "football",
             "Flexible low-profile markers for spacing, passing patterns and change-of-direction drills.",
             [("Profile", "Low, wide base"), ("Use", "Positioning and footwork")],
             [("Wide base", "A low silhouette keeps markers readable across the drill area.", 0),
              ("Centre opening", "The opening allows the markers to stack between sessions.", 55)]),
        ]
        created = 0
        moment = timezone.now()
        for slug, name, category, mode, sport, description, specifications, hotspots in specs:
            if EquipmentItem.objects.filter(reference=ref(slug), is_synthetic=True).exists():
                continue
            if EquipmentItem.objects.filter(slug=slug).exists():
                raise CommandError("An equipment fixture identifier is already in use.")
            item = EquipmentItem.objects.create(
                reference=ref(slug), slug=slug, name=name, category=category, tracking_mode=mode, description=description,
                specifications=[{"label": label, "value": value} for label, value in specifications],
                hotspots=[{"label": label, "detail": detail, "angle": angle} for label, detail, angle in hotspots],
                status="published", is_synthetic=True,
            )
            item.sports.add(Sport.objects.get(slug=sport, is_published=True))
            bulk = mode == "bulk"
            stock = VenueEquipmentStock.objects.create(reference=ref(slug + "/stock"), item=item, venue=venue,
                                                       total_quantity=12 if bulk else 4, damaged_quantity=int(bulk),
                                                       maintenance_quantity=int(bulk))
            asset = None
            if not bulk:
                for code, state in (("01", "available"), ("02", "maintenance"), ("03", "damaged"), ("04", "issued")):
                    row = EquipmentAsset.objects.create(reference=ref(slug + code), stock=stock, asset_code="DEMO-R-" + code,
                                                        operational_status=state, condition="damaged" if state == "damaged" else "good",
                                                        is_synthetic=True)
                    if state == "maintenance":
                        EquipmentMaintenance.objects.create(reference=ref(slug + "/hold"), stock=stock, asset=row, reason="Synthetic frame inspection",
                                                            reported_condition="worn", opened_by=actor, is_synthetic=True)
                    elif state == "issued":
                        asset = row
            else:
                EquipmentMaintenance.objects.create(reference=ref(slug + "/hold"), stock=stock, reason="Synthetic shape inspection",
                                                    reported_condition="worn", opened_by=actor, is_synthetic=True)
            fixtures = [("reserved", 2, 5)] + ([("issued", -1, 4), ("returned", -48, -46)] if bulk else [("issued", -50, -48)])
            for status, start, end in fixtures:
                begins, due = moment + timedelta(hours=start), moment + timedelta(hours=end)
                issued = status != "reserved"
                returned = status == "returned"
                rental = EquipmentRental.objects.create(
                    reference=ref(slug + "/" + status), stock=stock, customer=customer, quantity=1,
                    starts_at=begins, due_at=due, status=status, is_synthetic=True, issued_quantity=int(issued),
                    issued_at=begins if issued else None, issued_by=actor if issued else None, returned_quantity=int(returned),
                    returned_at=due if returned else None, returned_by=actor if returned else None,
                    return_condition="good" if returned else "",
                )
                if asset and issued:
                    EquipmentRentalAsset.objects.create(rental=rental, asset=asset, issued_at=begins, outstanding=True)
                EquipmentAuditEvent.objects.create(stock=stock, rental=rental, actor=actor, new_state=status,
                                                   kind={"reserved": "rental_reserved", "issued": "rental_issued", "returned": "rental_returned"}[status],
                                                   reason="Synthetic equipment demonstration.")
            created += 1
        self.stdout.write(f"Created {created} synthetic equipment catalogue entries and their fixtures.")
