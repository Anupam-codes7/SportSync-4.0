from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction
from django.utils import timezone

from accounts.management.commands.bootstrap_production_admin import Command as AdminBootstrap
from accounts.models import User
from catalogue.management.commands.seed_demo_facilities import Command as FacilitySeed
from catalogue.models import ClubApplication, Facility, Venue
from coaching.management.commands.seed_demo_coaching import Command as CoachingSeed
from coaching.management.commands.seed_demo_training import Command as TrainingSeed
from config.workflow_policy import production_workflows_enabled
from equipment.models import EquipmentItem, VenueEquipmentStock
from memberships.management.commands.seed_demo_memberships import Command as MembershipSeed
from memberships.service import lock_version, publish_locked
from sports_events.models import Event
from sports_events.service import facility_issue


class Command(BaseCommand):
    help = "Initialize the approved synthetic academic dataset on a verified MySQL target."

    def add_arguments(self, parser):
        parser.add_argument("--expected-host", required=True)
        parser.add_argument("--expected-schema", required=True)
        parser.add_argument("--confirm-academic-demo", action="store_true", required=True)
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument("--dry-run", action="store_true")
        mode.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        if (not production_workflows_enabled() or not settings.PRODUCTION_DEMO_DATA_ENABLED
                or not options["confirm_academic_demo"]):
            raise CommandError("An explicitly authorized hosted academic demo configuration is required.")
        AdminBootstrap.validate_target(options["expected_host"], options["expected_schema"])
        with transaction.atomic():
            call_command("import_editorial_sports", stdout=self.stdout)
            FacilitySeed(stdout=self.stdout).seed_facilities()
            CoachingSeed(stdout=self.stdout).seed_coaching()
            TrainingSeed(stdout=self.stdout).seed_training()
            MembershipSeed(stdout=self.stdout).seed_memberships(self.publish_demo_plan)
            venue = Venue.objects.get(slug="demo-velocity-arena", is_synthetic=True)
            self.seed_club(venue)
            self.seed_equipment(venue)
            self.seed_event(venue)
            if options["dry_run"]:
                transaction.set_rollback(True)
        self.stdout.write("Demo transaction rolled back." if options["dry_run"] else "Demo initialization committed.")

    @staticmethod
    def seed_club(venue):
        reference = uuid5(NAMESPACE_URL, "sportsync/academic-demo/club")
        existing = ClubApplication.objects.filter(reference=reference).first()
        if existing:
            if existing.venue_id != venue.pk or existing.applicant_id != venue.marketplace_owner_id:
                raise CommandError("The demonstration club reference belongs to another dataset.")
            return
        mailbox = "academic-demo-club@sportsync.invalid"
        if venue.marketplace_owner_id or ClubApplication.objects.filter(venue=venue).exists() or User.objects.filter(email=mailbox).exists():
            raise CommandError("The demonstration club conflicts with an existing owner or application.")
        owner = User.objects.create_user(mailbox, is_active=False)
        venue.marketplace_owner = owner
        venue.save(update_fields=["marketplace_owner"])
        ClubApplication.objects.create(reference=reference, applicant=owner, venue=venue,
                                       status=ClubApplication.Status.APPROVED,
                                       draft={"name": venue.name})

    @staticmethod
    def publish_demo_plan(version_id):
        version = lock_version(version_id)
        if not version.plan.is_synthetic or not version.venue.is_synthetic:
            raise CommandError("Demo publication requires a synthetic plan at a synthetic venue.")
        publish_locked(version)

    @staticmethod
    def seed_equipment(venue):
        item, created = EquipmentItem.objects.get_or_create(
            slug="academic-demo-training-cones",
            defaults={"name": "Demo training cones", "category": "Markers", "tracking_mode": "bulk",
                      "status": "published", "is_synthetic": True},
        )
        if not item.is_synthetic:
            raise CommandError("The demonstration equipment slug belongs to operational inventory.")
        VenueEquipmentStock.objects.get_or_create(item=item, venue=venue, defaults={"total_quantity": 12})

    @staticmethod
    def seed_event(venue):
        reference = uuid5(NAMESPACE_URL, "sportsync/academic-demo/football-clinic")
        event = Event.objects.filter(reference=reference).first()
        if event:
            if not event.is_synthetic or event.facility.venue_id != venue.pk:
                raise CommandError("The demonstration event reference belongs to another dataset.")
            return
        facility = Facility.objects.filter(venue=venue, sports__slug="football", is_active=True,
                                           is_published=True).order_by("pk").first()
        if facility is None:
            raise CommandError("The demonstration football facility is unavailable.")
        now = timezone.now()
        zone = ZoneInfo(venue.time_zone)
        start = (now.astimezone(zone) + timedelta(days=3)).replace(hour=11, minute=0, second=0, microsecond=0)
        event = Event(reference=reference, facility=facility, sport=facility.sports.get(slug="football"),
                      title="Academic demo football clinic", category=Event.Category.DEMONSTRATION,
                      description="Synthetic exercise for demonstrating sports event registration.",
                      organizer="SportSync academic demonstration", starts_at=start,
                      ends_at=start + timedelta(hours=1), opens_at=now, closes_at=start,
                      time_zone=venue.time_zone, capacity=min(8, facility.participant_capacity),
                      status=Event.Status.SCHEDULED, published_at=now, is_synthetic=True)
        for _ in range(7):
            if not facility_issue(event, now=now):
                event.full_clean()
                event.save()
                return
            event.starts_at += timedelta(days=1)
            event.ends_at += timedelta(days=1)
            event.closes_at += timedelta(days=1)
        raise CommandError("No valid demonstration event slot was found.")
