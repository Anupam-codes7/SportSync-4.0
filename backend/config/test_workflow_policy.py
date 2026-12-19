from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings

from accounts.models import User, VenueRoleAssignment
from catalogue.models import ClubApplication, Venue
from coaching.models import TrainingSession
from equipment.models import VenueEquipmentStock
from memberships.models import MembershipPlanVersion
from reservations.tests import FIRST, NOW, create_customer, inventory
from sports_events.models import Event


@override_settings(
    DEBUG=False,
    IDENTITY_LOCAL_ENABLED=False,
    IDENTITY_PRODUCTION_ENABLED=True,
    PRODUCTION_WORKFLOWS_ENABLED=True,
    PRODUCTION_API_HOST="api.example.test",
    ALLOWED_HOSTS=["api.example.test"],
    IDENTITY_APP_ORIGIN="https://app.example.test",
)
class ProductionWorkflowTests(TestCase):
    def test_gate_and_authentication(self):
        client = Client(HTTP_HOST="api.example.test")
        path = "/api/v1/reservations/"
        with override_settings(PRODUCTION_WORKFLOWS_ENABLED=False):
            self.assertEqual(client.get(path, secure=True).status_code, 503)
        self.assertEqual(client.get(path, secure=True).status_code, 401)
        response = client.post("/api/v1/orders/", secure=True, HTTP_ORIGIN="https://app.example.test")
        self.assertEqual(response.json()["code"], "financial_writes_unavailable")

    def test_public_visibility(self):
        Venue.objects.create(slug="published", name="Published", is_published=True)
        Venue.objects.create(slug="unpublished", name="Unpublished")
        Venue.objects.create(slug="demo", name="Demo", is_published=True, is_synthetic=True)
        client = Client(HTTP_HOST="api.example.test")
        for slug, expected in (("published", 200), ("unpublished", 404), ("demo", 404)):
            self.assertEqual(client.get(f"/api/v1/venues/{slug}/", secure=True).status_code, expected)
        with override_settings(PRODUCTION_DEMO_DATA_ENABLED=True):
            self.assertEqual(client.get("/api/v1/venues/demo/", secure=True).status_code, 200)

    def test_production_reservation_is_idempotent_and_owner_scoped(self):
        inventory()
        client = Client(HTTP_HOST="api.example.test")
        client.force_login(create_customer("production-athlete"))
        request_headers = {"Origin": "https://app.example.test", "Idempotency-Key": "academic-booking-fixture"}
        body = {"venueSlug": "arena", "facilitySlug": "court", "startsAt": FIRST.isoformat()}
        with patch("reservations.service.timezone") as clock:
            clock.now.return_value = NOW
            created = client.post("/api/v1/reservations/", body, "application/json",
                                  secure=True, headers=request_headers)
            self.assertEqual(created.status_code, 201)
            replay = client.post("/api/v1/reservations/", body, "application/json",
                                 secure=True, headers=request_headers)
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json()["reference"], created.json()["reference"])
        client.force_login(create_customer("other-production-athlete"))
        reference = created.json()["reference"]
        self.assertEqual(client.get(f"/api/v1/reservations/{reference}/", secure=True).status_code, 404)

    @override_settings(PRIVILEGED_MFA_REQUIRED=True)
    def test_staff_dashboard_requires_mfa_and_assigned_venue(self):
        staff = create_customer("production-desk")
        venue = Venue.objects.create(slug="first-venue", name="First venue", is_published=True)
        Venue.objects.create(slug="second-venue", name="Second venue", is_published=True)
        role = VenueRoleAssignment.Role.RECEPTION
        VenueRoleAssignment.objects.create(user=staff, venue=venue, role=role, granted_by=staff)
        client = Client(HTTP_HOST="api.example.test")
        client.force_login(staff)
        path = "/api/v1/dashboard/"
        self.assertEqual(client.get(path, secure=True).json()["code"], "mfa_required")
        session = client.session
        session["privileged_mfa_user"] = staff.pk
        session.save()
        self.assertEqual(client.get(path, {"role": role, "venue": venue.slug}, secure=True).status_code, 200)
        self.assertEqual(client.get(path, {"role": role, "venue": "second-venue"}, secure=True).status_code, 404)

    @override_settings(PRODUCTION_DEMO_DATA_ENABLED=True)
    def test_seed_dry_run_and_repeated_application(self):
        options = {"expected_host": "127.0.0.1", "expected_schema": "sportsync4_test",
                   "confirm_academic_demo": True, "stdout": StringIO()}
        with self.assertRaisesMessage(CommandError, "does not match"):
            call_command("initialize_hosted_demo", dry_run=True, **options)
        with patch("catalogue.management.commands.initialize_hosted_demo.AdminBootstrap.validate_target"):
            call_command("initialize_hosted_demo", dry_run=True, **options)
            self.assertFalse(Venue.objects.exists())
            call_command("initialize_hosted_demo", apply=True, **options)
            models = (Venue, User, ClubApplication, TrainingSession, VenueEquipmentStock, MembershipPlanVersion, Event)
            counts = [model.objects.count() for model in models]
            self.assertTrue(all(counts))
            call_command("initialize_hosted_demo", apply=True, **options)
            self.assertEqual(counts, [model.objects.count() for model in models])
