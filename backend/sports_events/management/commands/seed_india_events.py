from datetime import datetime, time, timedelta
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from catalogue.models import Facility, OperatingPeriod, Sport, Venue
from sports_events.models import Event
from sports_events.service import E, audit, event_snapshot, facility_issue


SHOWCASES = (
    ("mumbai", "Mumbai", "cricket", "Cricket Skills and Community Tournament", "pitch", "tournament"),
    ("pune", "Pune", "badminton", "Badminton Open", "court", "tournament"),
    ("new-delhi", "New Delhi", "football", "Community Football Cup", "pitch", "tournament"),
    ("bengaluru", "Bengaluru", "swimming", "Swimming Challenge", "pool", "tournament"),
    ("hyderabad", "Hyderabad", "kabaddi", "Kabaddi Skills Workshop", "court", "workshop"),
    ("chennai", "Chennai", "tennis", "Tennis Open", "court", "tournament"),
    ("kolkata", "Kolkata", "table-tennis", "Table Tennis Tournament", "court", "tournament"),
    ("jaipur", "Jaipur", "athletics", "Athletics Meet", "track", "tournament"),
    ("ahmedabad", "Ahmedabad", "basketball", "Community Basketball Challenge", "court", "community"),
    ("kochi", "Kochi", "gym-fitness", "Community Fitness and Movement Festival", "other", "community"),
)


class Command(BaseCommand):
    help = "Publish distinctly labeled Indian event fixtures on the isolated local MySQL profile."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED or settings.DATABASES["default"]["NAME"] not in {"sportsync4_dev", "sportsync4_test"}:
            raise CommandError("An isolated SportSync development or test profile is required.")
        recorded_at = timezone.now()
        zone = ZoneInfo("Asia/Kolkata")
        today = recorded_at.astimezone(zone).date()
        created = 0
        actor, _ = User.objects.get_or_create(email="india-event-seed@sportsync.test", defaults={"is_active": False})
        if actor.is_active or actor.is_staff or actor.is_superuser:
            raise CommandError("The reserved fixture actor is unavailable.")
        if actor.password == "":
            actor.set_unusable_password()
            actor.save(update_fields=["password"])
        for index, (slug, city, sport_slug, title, facility_type, category) in enumerate(SHOWCASES):
            reference = uuid5(NAMESPACE_URL, f"sportsync/india-event/{slug}/{sport_slug}")
            existing = Event.objects.filter(reference=reference).first()
            if existing:
                if not existing.is_synthetic:
                    raise CommandError("A protected event already uses the fixture reference.")
                continue
            sport = Sport.objects.filter(slug=sport_slug, is_published=True).first()
            if not sport:
                raise CommandError(f"Publish {sport_slug} before seeding its event.")
            venue, fresh_venue = Venue.objects.get_or_create(slug=f"demo-{slug}-sports-hub", defaults={
                "name": f"{city} Sports Hub (Demo)", "is_synthetic": True, "is_published": True, "time_zone": zone.key,
                "description": f"Fictional sporting venue in {city} for local demonstration.",
            })
            if not venue.is_synthetic or venue.time_zone != zone.key:
                raise CommandError("The requested fixture venue cannot be used.")
            facility, fresh_facility = Facility.objects.get_or_create(venue=venue, slug=f"{sport_slug}-arena", defaults={
                "name": f"{sport.name} arena (Demo)", "is_published": True,
                "facility_type": facility_type, "participant_capacity": 24,
            })
            facility = Facility.objects.select_for_update().get(pk=facility.pk)
            if fresh_venue:
                venue.sports.add(sport)
            if fresh_facility:
                facility.sports.add(sport)
                OperatingPeriod.objects.bulk_create([
                    OperatingPeriod(facility=facility, weekday=day, opens_minute=480, closes_minute=1200)
                    for day in range(7)
                ])
            starts = datetime.combine(today + timedelta(days=7 + index * 2), time(10), tzinfo=zone)
            event = Event(
                reference=reference, title=f"{city} · {title}", facility=facility, sport=sport,
                category=category, organizer="SportSync Demo", eligibility="Open to verified customers.",
                description=f"Illustrative SportSync event in {city}. Explore the {sport.name.lower()} registration and waitlist experience.",
                is_synthetic=True, capacity=16, time_zone=zone.key, status=E.SCHEDULED,
                starts_at=starts, ends_at=starts + timedelta(hours=2),
                opens_at=recorded_at, closes_at=starts - timedelta(hours=1), published_at=recorded_at,
            )
            if issue := facility_issue(event, now=recorded_at):
                raise CommandError(f"Demo schedule unavailable for {city}: {issue}")
            event.full_clean()
            event.save()
            audit(event, actor, "publish", current=E.SCHEDULED, reason="Published local synthetic fixture.", snapshot=event_snapshot(event))
            created += 1
        self.stdout.write(f"Created {created} synthetic events.")
