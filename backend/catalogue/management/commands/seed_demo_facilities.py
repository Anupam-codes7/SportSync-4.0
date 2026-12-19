from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from catalogue.models import Facility, FacilityBlock, OperatingPeriod, ScheduleException, Sport, Venue


FIXTURES = (
    ("football-pitch", "Football pitch", ("football",), Facility.Type.PITCH, 22, 60,
     ("Floodlights", "Changing rooms"), 360, 1320),
    ("badminton-court", "Badminton court", ("badminton",), Facility.Type.COURT, 4, 30,
     ("Indoor court", "Equipment storage"), 420, 1260),
    ("swimming-pool", "Swimming pool", ("swimming",), Facility.Type.POOL, 16, 45,
     ("Changing rooms", "Poolside showers"), 360, 1200),
    ("athletics-track", "Athletics track", ("athletics",), Facility.Type.TRACK, 40, 60,
     ("Running lanes", "Warm-up area"), 360, 1140),
    ("cricket-nets", "Cricket practice nets", ("cricket",), Facility.Type.PITCH, 6, 60,
     ("Enclosed practice bay", "Batting crease"), 420, 1200),
    ("basketball-court", "Basketball court", ("basketball",), Facility.Type.COURT, 14, 60,
     ("Full court", "Two baskets"), 420, 1320),
    ("tennis-court", "Tennis court", ("tennis",), Facility.Type.COURT, 4, 60,
     ("Outdoor hard court", "Net"), 360, 1260),
    ("volleyball-court", "Volleyball court", ("volleyball",), Facility.Type.COURT, 12, 60,
     ("Indoor court", "Adjustable net"), 480, 1260),
    ("table-tennis-hall", "Table tennis hall", ("table-tennis",), Facility.Type.OTHER, 8, 30,
     ("Four tables", "Shared playing hall"), 480, 1260),
    ("squash-court", "Squash court", ("squash",), Facility.Type.COURT, 2, 45,
     ("Enclosed court", "Glass back wall"), 420, 1260),
    ("pickleball-court", "Pickleball court", ("pickleball",), Facility.Type.COURT, 4, 45,
     ("Marked court", "Fixed net"), 420, 1260),
    ("combat-studio", "Combat sports studio", ("boxing", "karate", "taekwondo", "judo", "wrestling"),
     Facility.Type.OTHER, 12, 60, ("Matted floor", "Pad station"), 480, 1260),
    ("fitness-studio", "Fitness studio", ("gym-fitness", "yoga"), Facility.Type.OTHER, 12, 45,
     ("Open floor", "Floor mats", "Resistance bands"), 360, 1260),
    ("chess-room", "Chess room", ("chess",), Facility.Type.OTHER, 12, 60,
     ("Six boards", "Chess clocks", "Quiet room"), 540, 1260),
    ("archery-range", "Archery range", ("archery",), Facility.Type.OTHER, 6, 60,
     ("Marked shooting line", "Target backstops"), 480, 1140),
)


class Command(BaseCommand):
    help = "Create clearly labelled local synthetic venues and facilities without overwriting changes."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED:
            raise CommandError("Synthetic facilities require the isolated local environment.")
        self.seed_facilities()

    def seed_facilities(self):
        sport_slugs = {sport for fixture in FIXTURES for sport in fixture[2]}
        sports = Sport.objects.in_bulk(sport_slugs, field_name="slug")
        if sport_slugs != sports.keys():
            raise CommandError("Import the editorial sports first with import_editorial_sports.")
        venue, _ = Venue.objects.get_or_create(
            slug="demo-velocity-arena",
            defaults={
                "name": "Velocity Arena Demo", "time_zone": "Asia/Kolkata", "is_synthetic": True,
                "is_published": True, "description": "Synthetic development venue for schedule and facility testing.",
            },
        )
        if not venue.is_synthetic:
            raise CommandError("The demo slug belongs to an existing non-synthetic venue.")
        venue = Venue.objects.select_for_update().get(pk=venue.pk)
        zone = ZoneInfo(venue.time_zone)
        today = timezone.now().astimezone(zone).date()
        count = 0
        added_sports = set()
        for slug, name, facility_sports, facility_type, capacity, slot, amenities, opens, closes in FIXTURES:
            facility, is_new = Facility.objects.get_or_create(
                venue=venue, slug=slug, defaults={
                    "name": name, "description": f"Synthetic {name.lower()} for local discovery and scheduling.",
                    "facility_type": facility_type, "participant_capacity": capacity, "slot_minutes": slot,
                    "amenities": list(amenities), "is_published": True,
                },
            )
            if not is_new:
                continue
            count += 1
            facility.sports.add(*(sports[sport] for sport in facility_sports))
            added_sports.update(facility_sports)
            OperatingPeriod.objects.bulk_create([
                OperatingPeriod(facility=facility, weekday=weekday, opens_minute=opens,
                                closes_minute=closes if weekday < 5 else closes - 120)
                for weekday in range(6)
            ])
            ScheduleException.objects.create(facility=facility, date=today + timedelta(days=7))
            ScheduleException.objects.create(
                facility=facility, date=today + timedelta(days=8), opens_minute=540, closes_minute=720,
            )
            start = datetime.combine(today + timedelta(days=2), time(10), tzinfo=zone).astimezone(UTC)
            FacilityBlock.objects.create(
                facility=facility, kind=FacilityBlock.Kind.MAINTENANCE,
                starts_at=start, ends_at=start + timedelta(hours=2), internal_note="Synthetic fixture.",
            )
        if added_sports:
            venue.sports.add(*(sports[sport] for sport in sorted(added_sports)))
        self.stdout.write(f"Created {count} synthetic facilities.")
