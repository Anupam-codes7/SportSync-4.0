from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from accounts.models import User, VenueRoleAssignment
from catalogue.models import Facility, Sport, Venue

from .models import CoachProfile, Qualification, TrainingProgramme


BASE = "/api/v1/coaching/"


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class CoachingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.root = User.objects.create_superuser("root@coaching.test", email_verified_at=timezone.now())
        cls.admin = User.objects.create_user("admin@coaching.test", email_verified_at=timezone.now())
        cls.other_admin = User.objects.create_user("second-admin@coaching.test", email_verified_at=timezone.now())
        cls.trainer = User.objects.create_user("private-coach@coaching.test", email_verified_at=timezone.now())
        cls.other_trainer = User.objects.create_user("second-coach@coaching.test", email_verified_at=timezone.now())
        cls.reception = User.objects.create_user("reception@coaching.test", email_verified_at=timezone.now())
        cls.first = Venue.objects.create(slug="first", name="First venue", is_published=True)
        cls.second = Venue.objects.create(slug="second", name="Second venue", is_published=True)
        cls.track = Sport.objects.create(slug="track", name="Athletics", is_published=True)
        cls.swim = Sport.objects.create(slug="swim", name="Swimming", is_published=True)
        cls.tennis = Sport.objects.create(slug="tennis", name="Tennis", is_published=True)
        cls.first.sports.add(cls.track, cls.swim)
        cls.second.sports.add(cls.track, cls.tennis)
        cls.pool = Facility.objects.create(venue=cls.first, slug="pool", name="Pool", facility_type="pool",
                                           participant_capacity=5, is_published=True)
        cls.pool.sports.add(cls.swim)
        cls.lane = Facility.objects.create(venue=cls.first, slug="track", name="Track", facility_type="track",
                                           participant_capacity=5, is_published=True)
        cls.lane.sports.add(cls.track)
        cls.remote_lane = Facility.objects.create(venue=cls.second, slug="remote-track", name="Remote track",
                                                  facility_type="track", participant_capacity=5, is_published=True)
        cls.remote_lane.sports.add(cls.track)
        for user, venue, role in (
            (cls.admin, cls.first, "admin"), (cls.other_admin, cls.second, "admin"),
            (cls.trainer, cls.first, "coach"), (cls.trainer, cls.second, "coach"),
            (cls.other_trainer, cls.first, "coach"), (cls.reception, cls.first, "receptionist"),
        ):
            VenueRoleAssignment.objects.create(user=user, venue=venue, role=role, granted_by=cls.root)

    def request(self, method, path, body=None, status=200):
        response = getattr(self.client, method)(BASE + path, data=body, content_type="application/json") if body is not None else self.client.get(BASE + path)
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def make_coach(self, *, user=None, venues=None, **overrides):
        data = dict(
            accountId=(user or self.trainer).pk, displayName="Amélie Nair", experienceYears=12,
            portrait="/media/editorial/athletics-detail.webp", biography="Coaches technical track drills.",
            focus="Track movement", philosophy="Practice with feedback", primarySport=self.track.pk,
            venues=[venue.pk for venue in (venues or [self.first])],
            qualifications=[{"title": "Synthetic qualification", "issuer": "Demo issuer"}],
        )
        data.update(overrides)
        result = self.request("post", "staff/coaches/", data, status=201)
        return CoachProfile.objects.get(reference=result["reference"])

    def make_programme(self, coach, **overrides):
        data = dict(
            name="Track foundations", description="Practice acceleration and pacing.", objectives="Try a pacing cue.",
            audience="Adult club runners", level="beginner", durationMinutes=45, sport=self.track.pk, venue=self.first.pk,
            facilities=[self.lane.pk], coaches=[coach.pk],
        )
        data.update(overrides)
        result = self.request("post", "staff/programmes/", data, status=201)
        return TrainingProgramme.objects.get(reference=result["reference"])

    def test_public_visibility_search_and_private_field_exclusion(self):
        self.client.force_login(self.root)
        coach = self.make_coach(status="published", specializations=[self.swim.pk])
        archived = self.make_coach(user=self.other_trainer, displayName="Archived trainer")
        self.request("patch", f"staff/coaches/{archived.reference}/", {"status": "archived"})
        draft = self.make_programme(coach, name="Draft intervals")
        programme = self.make_programme(coach, status="published")
        self.client.logout()
        directory = self.request("get", "coaches/?q=amelie&sport=swim&venue=first")
        self.assertEqual([item["reference"] for item in directory["results"]], [str(coach.reference)])
        detail = self.request("get", f"coaches/{coach.reference}/")
        self.assertNotIn("private-coach", str(detail))
        self.assertNotIn("status", detail["coach"])
        self.assertNotIn("id", detail["coach"])
        self.assertEqual([item["reference"] for item in detail["programmes"]], [str(programme.reference)])
        result = self.request("get", f"programmes/?q=pacing&sport=track&coach={coach.reference}&venue=first&level=beginner")
        self.assertEqual([item["name"] for item in result["results"]], [programme.name])
        self.request("get", f"programmes/{draft.reference}/", status=404)
        self.request("get", f"coaches/{archived.reference}/", status=404)
        self.assertEqual(self.request("get", "programmes/?level=advanced")["results"], [])
        VenueRoleAssignment.objects.filter(user=self.trainer, venue=self.first).update(revoked_at=timezone.now())
        self.request("get", f"coaches/{coach.reference}/", status=404)
        self.request("get", f"programmes/{programme.reference}/", status=404)

    def test_shared_profiles_protect_out_of_scope_information_and_allow_local_assignment_updates(self):
        self.client.force_login(self.root)
        coach = self.make_coach(venues=[self.first, self.second])
        programme = self.make_programme(coach, venue=self.second.pk, facilities=[self.remote_lane.pk])
        self.client.force_login(self.admin)
        path = f"staff/coaches/{coach.reference}/"
        data = self.request("get", path)
        self.assertFalse(data["coach"]["editable"])
        self.assertEqual([item["slug"] for item in data["coach"]["venues"]], ["first"])
        self.assertEqual(data["programmes"], [])
        self.assertEqual(self.request("get", "staff/coaches/?venue=second")["results"], [])
        self.request("patch", path, {"biography": "Out of scope"}, status=403)
        self.request("patch", path, {"status": "published"}, status=403)
        self.request("patch", path, {"venues": [self.second.pk]}, status=403)
        self.request("patch", path, {"venues": [self.first.pk]})
        self.assertEqual(set(coach.venues.values_list("pk", flat=True)), {self.first.pk, self.second.pk})
        self.request("get", f"staff/programmes/{programme.reference}/", status=404)
        self.request("patch", f"staff/programmes/{programme.reference}/", {"venue": self.first.pk}, status=404)
        response = self.request("patch", path, {"venues": []})
        self.assertFalse(response["inScope"])
        self.assertEqual(list(coach.venues.values_list("pk", flat=True)), [self.second.pk])
        self.request("get", path, status=404)
        self.client.force_login(self.other_admin)
        self.assertEqual(self.request("get", path)["programmes"][0]["reference"], str(programme.reference))

    def test_creation_requires_existing_coach_grants_and_authorized_venues(self):
        self.client.force_login(self.admin)
        base = {"displayName": "Public name", "experienceYears": 0, "primarySport": self.track.pk}
        self.request("post", "staff/coaches/", {**base, "accountId": self.trainer.pk, "venues": [self.first.pk]}, status=403)
        self.request("post", "staff/coaches/", {**base, "accountId": self.other_trainer.pk, "venues": [self.second.pk]}, status=403)
        self.request("post", "staff/coaches/", {**base, "accountId": self.reception.pk, "venues": [self.first.pk]}, status=404)
        coach = self.make_coach(user=self.other_trainer)
        path = f"staff/coaches/{coach.reference}/"
        self.request("patch", path, {"displayName": "Updated name", "qualifications": [{"title": "Updated qualification"}]})
        coach.refresh_from_db()
        self.assertEqual(coach.display_name, "Updated name")
        self.assertEqual(list(coach.qualifications.values_list("title", flat=True)), ["Updated qualification"])
        self.request("get", f"coaches/{coach.reference}/", status=404)
        self.request("patch", path, {"qualifications": [{"title": "Certifié"}, {"title": "certifie"}]}, status=400)
        self.request("patch", path, {"specializations": [self.track.pk]}, status=400)
        self.request("patch", path, {"specializations": [self.tennis.pk]}, status=400)
        self.request("patch", path, {"portrait": "/media/../private.png"}, status=400)
        self.assertEqual(self.request("get", "staff/coaches/?q=Updated&venue=first&status=draft")["results"][0]["displayName"], "Updated name")

    def test_role_denial_and_coach_self_service_allowlist(self):
        self.request("get", "staff/options/", status=401)
        self.client.force_login(self.reception)
        self.request("get", "staff/options/", status=403)
        self.request("get", "me/", status=403)
        self.client.force_login(self.root)
        coach = self.make_coach(status="published")
        programme = self.make_programme(coach, status="published")
        self.client.force_login(self.trainer)
        data = self.request("get", "me/")
        self.assertEqual(data["coach"]["reference"], str(coach.reference))
        self.assertEqual(data["programmes"][0]["reference"], str(programme.reference))
        self.request("patch", "me/", {"focus": "Pacing", "biography": "Adult track training"})
        for payload in ({"status": "draft"}, {"venues": [self.second.pk]}, {"displayName": "Changed"},
                        {"qualifications": []}, {"experienceYears": 80}, {"primarySport": self.swim.pk}):
            self.request("patch", "me/", payload, status=400)
        self.request("patch", f"staff/coaches/{coach.reference}/", {"focus": "Denied"}, status=403)
        self.request("get", "staff/programmes/", status=403)
        self.assertEqual(self.client.get("/api/v1/sales/leads/").status_code, 403)
        self.request("patch", "me/", {"focus": ""}, status=400)
        coach.refresh_from_db()
        self.assertEqual(coach.focus, "Pacing")

    def test_programme_relationship_validation_and_historical_archival(self):
        self.client.force_login(self.admin)
        coach = self.make_coach(user=self.other_trainer, specializations=[self.swim.pk])
        coach_path = f"staff/coaches/{coach.reference}/"
        programme = self.make_programme(coach)
        path = f"staff/programmes/{programme.reference}/"
        self.request("patch", path, {"status": "published"}, status=400)
        self.request("patch", coach_path, {"status": "published"})
        self.request("patch", path, {"durationMinutes": 0}, status=400)
        self.request("patch", path, {"sport": self.tennis.pk}, status=400)
        self.request("patch", path, {"facilities": [self.pool.pk]}, status=400)
        self.request("patch", path, {"facilities": [self.remote_lane.pk]}, status=400)
        self.request("patch", path, {"coaches": [coach.pk, coach.pk]}, status=400)
        self.request("patch", path, {"venue": self.second.pk}, status=404)
        self.request("patch", path, {"status": "published"})
        self.request("patch", path, {"coaches": []}, status=400)
        self.request("patch", coach_path, {"primarySport": self.swim.pk, "specializations": []}, status=400)
        self.request("patch", coach_path, {"status": "draft"}, status=400)
        self.request("patch", path, {"status": "draft"})
        self.request("get", f"programmes/{programme.reference}/", status=404)
        self.request("patch", coach_path, {"status": "archived"}, status=400)
        self.request("patch", path, {"status": "archived"})
        self.request("patch", coach_path, {"status": "archived"})
        self.request("patch", path, {"status": "draft"}, status=400)
        self.request("patch", coach_path, {"status": "published"}, status=400)
        self.assertTrue(programme.coaches.filter(pk=coach.pk).exists())
        self.assertTrue(programme.facilities.filter(pk=self.lane.pk).exists())
        self.assertTrue(coach.specializations.filter(pk=self.swim.pk).exists())
        self.assertTrue(coach.qualifications.exists())

    def test_mysql_constraints(self):
        self.client.force_login(self.root)
        coach = self.make_coach()
        programme = self.make_programme(coach)
        for operation in (
            lambda: CoachProfile.objects.create(user=coach.user, display_name="Duplicate", experience_years=0, primary_sport=self.track),
            lambda: CoachProfile.objects.filter(pk=coach.pk).update(experience_years=81),
            lambda: CoachProfile.objects.filter(pk=coach.pk).update(status="invalid"),
            lambda: Qualification.objects.create(coach=coach, title="Synthetic qualification", issuer="Demo issuer"),
            lambda: TrainingProgramme.objects.filter(pk=programme.pk).update(duration_minutes=0),
            lambda: TrainingProgramme.objects.filter(pk=programme.pk).update(level="invalid"),
            lambda: TrainingProgramme.objects.filter(pk=programme.pk).update(status="invalid"),
            lambda: CoachProfile.venues.through.objects.create(coachprofile=coach, venue=self.first),
            lambda: TrainingProgramme.coaches.through.objects.create(trainingprogramme=programme, coachprofile=coach),
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                operation()

    def test_csrf_and_production_identity_gate(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.root)
        response = client.post(BASE + "staff/coaches/", data={}, content_type="application/json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "csrf_failed")
        with self.settings(IDENTITY_LOCAL_ENABLED=False):
            self.assertEqual(client.get(BASE + "staff/options/").status_code, 503)
            self.assertEqual(client.get(BASE + "me/").status_code, 503)
            self.assertEqual(client.get(BASE + "coaches/").status_code, 200)
