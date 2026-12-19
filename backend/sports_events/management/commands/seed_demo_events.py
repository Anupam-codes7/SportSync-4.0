from datetime import datetime, time, timedelta
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from catalogue.models import Facility
from reservations.service import customer_eligible
from sports_events.models import Event, Registration
from sports_events.service import E, R, audit, customer_conflict, event_snapshot, facility_issue, registration_transition


class Command(BaseCommand):
    help = "Create a deterministic local sports event demonstration."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED:
            raise CommandError("Event fixtures require the isolated development profile.")
        facility = Facility.objects.select_for_update().filter(
            venue__slug="demo-velocity-arena", venue__is_synthetic=True, is_active=True, is_published=True,
            sports__slug="football", participant_capacity__gte=3,
        ).order_by("pk").first()
        if not facility:
            raise CommandError("Seed the synthetic venue and football facility first.")
        sport = facility.sports.get(slug="football")
        actor = User.objects.filter(email="attendance-seed@coaching.sportsync.test", venue_roles__venue=facility.venue,
                                    venue_roles__role="admin").first()
        customers = [row for row in User.objects.filter(email__endswith="@enrolment.sportsync.test",
                                                         is_active=True).order_by("pk") if customer_eligible(row)]
        if not actor or len(customers) < 3:
            raise CommandError("Expected the synthetic coaching customers and venue administrator.")
        now = timezone.now().replace(second=0, microsecond=0)
        zone = ZoneInfo(facility.venue.time_zone)
        today = now.astimezone(zone).date()
        created = 0
        specs = [
            ("Community passing clinic", "community", 3, False, "open"),
            ("Small-sided football workshop", "workshop", 1, False, "full"),
            ("Venue skills demonstration", "demonstration", 3, False, "cancel"),
            ("Community football afternoon", "community", 3, True, "history"),
        ]
        for index, (title, category, capacity, historical, kind) in enumerate(specs):
            reference = uuid5(NAMESPACE_URL, "sportsync/events/" + kind)
            if Event.objects.filter(reference=reference, is_synthetic=True).exists():
                continue
            event = Event(reference=reference, title=title, category=category, facility=facility, sport=sport,
                          description="A synthetic Velocity Arena event for practicing movement and ball control.",
                          organizer="Velocity Arena Demo", eligibility="Open to verified customers.",
                          capacity=capacity, is_synthetic=True, featured=index == 0, time_zone=zone.key, status=E.SCHEDULED)
            selected = []
            for day in range(0, 24):
                local_date = today + timedelta(days=(-1 if historical else 1) * (7 + 4 * index + day))
                for hour in (10, 14, 17):
                    event.starts_at = datetime.combine(local_date, time(hour), tzinfo=zone)
                    event.ends_at = event.starts_at + timedelta(hours=1)
                    event.opens_at = min(now, event.starts_at) - timedelta(days=3)
                    event.closes_at = event.starts_at - timedelta(minutes=10)
                    if facility_issue(event, historical=historical):
                        continue
                    selected = [customer for customer in customers if not customer_conflict(customer, event)]
                    if len(selected) >= 3:
                        break
                if len(selected) >= 3:
                    break
            if len(selected) < 3:
                raise CommandError("No conflict-free time and eligible customers found for demo events.")
            event.published_at = event.opens_at
            event.save()
            audit(event, actor, "publish", current=E.SCHEDULED, reason="Synthetic event.", snapshot=event_snapshot(event))
            if kind != "open":
                row = Registration(event=event, customer=selected[0])
                registration_transition(row, R.CONFIRMED, actor, "Synthetic registration.", now=event.opens_at)
            if kind == "full":
                registration_transition(Registration(event=event, customer=selected[1]), R.WAITLISTED, actor,
                                        "Synthetic opt-in waitlist.", now=event.opens_at)
            elif kind == "cancel":
                registration_transition(row, R.CANCELLED, actor, "Synthetic participant cancellation.")
            elif historical:
                row.checked_in_at, row.checked_in_by = event.starts_at, actor
                row.save(update_fields=["checked_in_at", "checked_in_by"])
                audit(event, actor, "check_in", row=row, snapshot={"checkedInAt": row.checked_in_at.isoformat()})
                event.status, event.revision = E.COMPLETED, 2
                event.save(update_fields=["status", "revision"])
                audit(event, actor, "complete", previous=E.SCHEDULED, current=E.COMPLETED, snapshot=event_snapshot(event))
            created += 1
        self.stdout.write(f"Created {created} synthetic events.")
