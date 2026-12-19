from datetime import UTC, date, datetime, timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import VenueRoleAssignment

from .models import Facility, FacilityBlock, OperatingPeriod, ScheduleException, Sport, Venue


NOW = datetime(2027, 1, 4, 0, tzinfo=UTC)  # Monday in Kolkata.
MONDAY = NOW.date()
BASE = "/api/v1/venues/arena/facilities/court/"


class FacilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("import_editorial_sports", stdout=StringIO())
        cls.venue = Venue.objects.create(name="Arena", slug="arena", is_published=True)
        cls.sport = Sport.objects.get(slug="badminton")
        cls.venue.sports.add(cls.sport)
        cls.facility = Facility.objects.create(
            venue=cls.venue, name="Court", slug="court", facility_type=Facility.Type.COURT,
            participant_capacity=4, slot_minutes=30, is_published=True, amenities=["Indoor court"],
        )
        cls.facility.sports.add(cls.sport)

    def availability(self, requested=MONDAY, now=NOW):
        with patch("catalogue.facility_views.timezone.now", return_value=now):
            return self.client.get(BASE + "availability/", {"date": requested})

    def period(self, weekday=0, start=360, end=480):
        return OperatingPeriod.objects.create(
            facility=self.facility, weekday=weekday, opens_minute=start, closes_minute=end,
        )

    def db_rejects(self, model, **fields):
        with self.assertRaises(IntegrityError), transaction.atomic():
            model.objects.create(**fields)

    def test_relationships_and_database_constraints(self):
        self.assertEqual(self.facility.venue_id, self.venue.pk)
        self.assertEqual(list(self.facility.sports.all()), [self.sport])
        values = {"venue": self.venue, "name": "Court", "facility_type": "court", "participant_capacity": 4}
        self.db_rejects(Facility, slug="court", **values)
        self.db_rejects(Facility, slug="zero", **(values | {"participant_capacity": 0}))
        self.db_rejects(Facility, slug="too-short", slot_minutes=4, **values)
        self.db_rejects(Facility, slug="bad-photo", image="/media/facility.webp", **values)
        values["venue"] = Venue.objects.create(name="Other", slug="other")
        Facility.objects.create(slug="court", **values)
        self.db_rejects(OperatingPeriod, facility=self.facility, weekday=7, opens_minute=60, closes_minute=120)
        self.db_rejects(OperatingPeriod, facility=self.facility, weekday=0, opens_minute=300, closes_minute=100)
        self.period()
        self.db_rejects(OperatingPeriod, facility=self.facility, weekday=0, opens_minute=360, closes_minute=480)
        self.db_rejects(ScheduleException, facility=self.facility, date=MONDAY, opens_minute=120)
        ScheduleException.objects.create(facility=self.facility, date=MONDAY)
        self.db_rejects(ScheduleException, facility=self.facility, date=MONDAY)
        self.db_rejects(FacilityBlock, facility=self.facility, kind="closure", starts_at=NOW, ends_at=NOW)
        with self.assertRaises(ValidationError):
            Venue(name="Invalid", slug="invalid", time_zone="invalid/zone").full_clean()

    def test_discovery_visibility_filters_and_navigation_contract(self):
        hidden = Sport.objects.get(slug="swimming")
        hidden.is_published = False
        hidden.save(update_fields=["is_published"])
        self.facility.sports.add(hidden)
        hidden_venue = Venue.objects.create(slug="private", name="Private")
        Facility.objects.create(
            venue=hidden_venue, slug="court", name="Private court", facility_type="court",
            participant_capacity=4, is_published=True,
        )
        for slug, published, active in [("inactive", True, False), ("draft", False, True)]:
            Facility.objects.create(
                venue=self.venue, slug=slug, name=slug, facility_type="court", participant_capacity=4,
                is_published=published, is_active=active,
            )
            base = f"/api/v1/venues/arena/facilities/{slug}/"
            self.assertEqual(self.client.get(base).status_code, 404)
            self.assertEqual(self.client.get(base + "availability/", {"date": MONDAY}).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/venues/").json()["count"], 1)
        self.assertEqual(self.client.get("/api/v1/venues/arena/").json()["sports"], [{"slug": "badminton", "name": "Badminton"}])
        self.assertEqual(self.client.get("/api/v1/venues/private/").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/venues/private/facilities/").status_code, 404)
        response = self.client.get("/api/v1/facilities/", {"venue": "arena", "sport": "badminton", "type": "court", "limit": 1})
        self.assertEqual(response.json()["count"], 1)
        facility = response.json()["facilities"][0]
        self.assertEqual(facility["sports"], [{"slug": "badminton", "name": "Badminton"}])
        self.assertEqual((facility["participantCapacity"], facility["bookableUnits"]), (4, 1))
        self.assertEqual(self.client.get(BASE).json(), facility)
        self.assertEqual(self.client.get("/api/v1/facilities/", {"sport": "swimming"}).json()["count"], 0)
        self.assertEqual(self.client.get("/api/v1/facilities/", {"type": "unknown"}).status_code, 400)
        self.assertEqual(self.client.post(BASE, {"participantCapacity": 99}).status_code, 405)

    def test_normal_hours_merge_overlap_and_clip_past_and_partial_slots(self):
        self.period(start=360, end=405)
        self.period(start=390, end=455)
        self.period(start=480, end=509)  # Too short for a slot.
        result = self.availability(now=NOW + timedelta(minutes=61)).json()
        self.assertEqual(result["effectiveHours"], [
            {"opensMinute": 360, "closesMinute": 455}, {"opensMinute": 480, "closesMinute": 509},
        ])
        self.assertEqual(result["mode"], "schedule_only")
        slots = result["slots"]
        self.assertEqual(len(slots), 1)
        self.assertEqual(slots[0]["startsAt"], "2027-01-04T01:30:00+00:00")
        self.assertEqual(slots[0]["localStartsAt"], "2027-01-04T07:00:00+05:30")
        self.assertEqual(slots[0]["endsAt"], "2027-01-04T02:00:00+00:00")
        self.assertEqual(self.availability(MONDAY + timedelta(days=1)).json()["status"], "closed")

    def test_exceptions_replace_weekly_hours_and_blocks_use_half_open_overlap(self):
        self.period()
        exc = ScheduleException.objects.create(facility=self.facility, date=MONDAY)
        self.assertEqual(self.availability().json()["status"], "closed")
        exc.opens_minute, exc.closes_minute = 540, 660
        exc.save()
        # Blocks straddle 09:30 and stop exactly at 10:30. The 10:30 slot survives.
        FacilityBlock.objects.create(
            facility=self.facility, kind="maintenance", starts_at=NOW + timedelta(hours=3, minutes=45),
            ends_at=NOW + timedelta(hours=4, minutes=45), internal_note="Private maintenance details",
        )
        FacilityBlock.objects.create(
            facility=self.facility, kind="closure", starts_at=NOW + timedelta(hours=4, minutes=45),
            ends_at=NOW + timedelta(hours=5),
        )
        response = self.availability()
        self.assertNotContains(response, "Private maintenance details")
        self.assertEqual(len(response.json()["slots"]), 1)
        self.assertEqual(response.json()["slots"][0]["localStartsAt"], "2027-01-04T10:30:00+05:30")
        self.assertEqual(self.availability(now=NOW + timedelta(hours=5, seconds=1)).json()["status"], "no_slots")

    def test_local_date_validation_and_midnight(self):
        self.period(start=1410, end=1440)
        self.assertEqual(self.availability().json()["slots"][0]["localEndsAt"], "2027-01-05T00:00:00+05:30")
        for invalid in ("2027-02-30", "20270104", "2027-W01-1", "2027-01-03", "2027-04-05"):
            self.assertEqual(self.availability(invalid).status_code, 400)
        self.assertEqual(self.availability("2027-04-04").status_code, 200)
        self.assertEqual(self.availability(MONDAY, now=datetime(2027, 1, 4, 19, tzinfo=UTC)).status_code, 400)
        self.assertEqual(self.client.get(BASE + "availability/").status_code, 400)

    def test_dst_gap_and_fold_have_real_duration_and_offsets(self):
        self.venue.time_zone = "America/New_York"
        self.venue.save(update_fields=["time_zone"])
        self.period(weekday=6, start=60, end=240)
        spring = self.availability(date(2027, 3, 14), datetime(2027, 3, 14, tzinfo=UTC)).json()["slots"]
        self.assertEqual([slot["localStartsAt"][11:16] for slot in spring], ["01:00", "03:00", "03:30"])
        fall = self.availability(date(2027, 11, 7), datetime(2027, 11, 7, tzinfo=UTC)).json()["slots"]
        repeated = [slot["localStartsAt"] for slot in fall if slot["localStartsAt"][11:16] == "01:00"]
        self.assertEqual(repeated, ["2027-11-07T01:00:00-04:00", "2027-11-07T01:00:00-05:00"])
        for slot in spring + fall:
            self.assertEqual(datetime.fromisoformat(slot["endsAt"]) - datetime.fromisoformat(slot["startsAt"]),
                             timedelta(minutes=30))

    def test_staff_cannot_mutate_venue_facilities_or_inline_schedules_in_admin(self):
        users = get_user_model()
        operator = users.objects.create_superuser(
            "operator@example.test", "fixture-operator-password", email_verified_at=timezone.now(),
        )
        staff = users.objects.create_user("staff@example.test", "fixture-staff-password", is_staff=True)
        VenueRoleAssignment.objects.create(user=staff, venue=self.venue, role="admin", granted_by=operator)
        staff.user_permissions.add(*Permission.objects.filter(content_type__app_label="catalogue"))
        other = Venue.objects.create(slug="other", name="Other")
        other_facility = Facility.objects.create(
            venue=other, slug="court", name="Another court", participant_capacity=4, facility_type="court",
        )
        self.client.force_login(staff)
        for object_name, key in [("venue", self.venue.pk), ("facility", self.facility.pk), ("facility", other_facility.pk)]:
            url = reverse(f"admin:catalogue_{object_name}_change", args=[key])
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(url, {"operating_periods-TOTAL_FORMS": 0}).status_code, 403)
        self.client.force_login(operator)
        url = reverse("admin:catalogue_facility_change", args=[self.facility.pk])
        self.assertContains(self.client.get(url), "Operating periods")

    def test_demo_seed_is_repeatable_and_preserves_local_changes(self):
        call_command("seed_demo_facilities", stdout=StringIO())
        demo = Venue.objects.get(slug="demo-velocity-arena")
        self.assertTrue(demo.is_synthetic)
        self.assertEqual(demo.facilities.count(), 15)
        self.assertEqual(demo.sports.count(), 20)
        self.assertSetEqual(set(demo.facilities.get(slug="combat-studio").sports.values_list("slug", flat=True)),
                            {"boxing", "karate", "taekwondo", "judo", "wrestling"})
        missing = Sport.objects.exclude(facilities__venue=demo).values_list("slug", flat=True)
        self.assertSetEqual(set(missing), {"hockey", "kabaddi", "water-polo", "gymnastics"})
        demo.facilities.filter(slug="football-pitch").update(name="Renamed pitch")
        call_command("seed_demo_facilities", stdout=StringIO())
        self.assertEqual(demo.facilities.count(), 15)
        self.assertEqual(demo.facilities.get(slug="football-pitch").name, "Renamed pitch")
        self.assertEqual(OperatingPeriod.objects.filter(facility__venue=demo).count(), 90)
        self.assertEqual(ScheduleException.objects.filter(facility__venue=demo).count(), 30)
        self.assertEqual(FacilityBlock.objects.filter(facility__venue=demo).count(), 15)
        with override_settings(IDENTITY_LOCAL_ENABLED=False):
            self.assertEqual(self.client.get("/api/v1/venues/demo-velocity-arena/").status_code, 404)
            self.assertEqual(self.client.get("/api/v1/facilities/").json()["count"], 1)
            with self.assertRaises(CommandError):
                call_command("seed_demo_facilities", stdout=StringIO())
