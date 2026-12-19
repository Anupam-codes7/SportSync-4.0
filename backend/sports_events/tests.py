from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command, CommandError
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from accounts.models import User
from coaching import test_scheduling
from coaching.enrolment_service import EnrolmentError, admit
from coaching.models import TrainingSession
from coaching.scheduling import Status, store_occurrence, venue_zone
from coaching.test_attendance import client_for
from reservations.models import Reservation
from reservations.service import ReservationError, create_reservation, ensure_inventory_preserves_reservations, InventoryConflict
from .models import Event, EventAudit, Registration, RegistrationRequest
from .service import E, R, EventError, cancel_registration, check_in, manage_event, register, save_draft

BASE = "/api/v1/events/"


class IndiaEventSeedTests(TestCase):
    def test_idempotent_city_fixtures_are_local_only(self):
        call_command("import_editorial_sports", stdout=StringIO())
        first = StringIO()
        second = StringIO()
        call_command("seed_india_events", stdout=first)
        call_command("seed_india_events", stdout=second)
        self.assertIn("Created 10 synthetic events.", first.getvalue())
        self.assertIn("Created 0 synthetic events.", second.getvalue())
        self.assertEqual(Event.objects.filter(is_synthetic=True).values("facility__venue").distinct().count(), 10)
        local = self.client.get(BASE).json()["results"]
        self.assertEqual(len(local), 10)
        self.assertTrue(all(event["synthetic"] for event in local))
        with override_settings(IDENTITY_LOCAL_ENABLED=False):
            self.assertEqual(self.client.get(BASE).json()["results"], [])
            with self.assertRaises(CommandError):
                call_command("seed_india_events", stdout=StringIO())


def setup(case):
    test_scheduling.setup_schedule(case)
    now = timezone.now()
    case.second_customer = User.objects.create_user("second@events.test", email_verified_at=now)
    case.third_customer = User.objects.create_user("third@events.test", email_verified_at=now)
    case.fourth_customer = User.objects.create_user("fourth@events.test", email_verified_at=now)


def fields(case, **changes):
    return {"title": "Community practice", "category": "community", "description": "Footwork and passing.",
            "organizer": "Venue team", "eligibility": "", "facility_id": case.pitch.pk, "sport_id": case.sport.pk,
            "starts_at": case.start, "ends_at": case.start + timedelta(hours=1),
            "opens_at": timezone.now() - timedelta(hours=1), "closes_at": case.start - timedelta(minutes=5),
            "capacity": 1, "featured": False, **changes}


def make(case, *, published=True, **changes):
    event = save_draft(case.admin, fields(case, **changes))
    return manage_event(case.admin, event.pk, "publish", event.revision) if published else event


def add(customer, event, wait=False, key=None):
    return register(customer, event.pk, wait, key or uuid4().hex)[0]


def training(case, facility):
    session = store_occurrence(case.batch, facility, [case.coach], (case.day, case.start, case.start+timedelta(hours=1)),
                               venue_zone(case.first), Status.SCHEDULED, case.admin)
    session.enrolment_capacity = 4
    session.save(update_fields=["enrolment_capacity"])
    return session


def status(work, ok=201):
    try:
        work()
        return ok
    except (EventError, ReservationError, EnrolmentError) as error:
        return error.status


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class EventTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup(cls)

    def test_publication_conflicts_and_inventory(self):
        draft = make(self, published=False)
        self.assertEqual(client_for(self.customer).get(BASE + str(draft.reference) + "/").status_code, 404)
        self.assertEqual(save_draft(self.admin, fields(self), preview=True), "")
        event = manage_event(self.admin, draft.pk, "publish", 1)
        self.assertEqual(event.status, E.SCHEDULED)
        self.assertIn("scheduled event", save_draft(self.admin, fields(self), preview=True))
        self.assertEqual(status(lambda: create_reservation(self.customer, "first", "pitch", self.start, "blocked-1")), 409)
        self.pitch.participant_capacity = 0
        with self.assertRaises(InventoryConflict):
            ensure_inventory_preserves_reservations(self.pitch)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Event.objects.filter(pk=event.pk).update(capacity=0)
        self.assertEqual(client_for(self.second_admin).get(BASE + f"staff/{event.reference}/").status_code, 404)
        self.assertEqual(client_for(self.trainer).get(BASE + "staff/").status_code, 403)
        self.assertEqual(client_for(self.reception).post(BASE + f"staff/{event.reference}/lifecycle/",
                         {"action": "cancel", "revision": event.revision}, content_type="application/json").status_code, 403)

    def test_fifo_cancellation_replay_and_revalidation(self):
        event = make(self)
        row = add(self.customer, event, key="same-event-request")
        self.assertEqual(register(self.customer, event.pk, False, "same-event-request"), (row, False))
        self.assertEqual(status(lambda: register(self.customer, event.pk, True, "same-event-request")), 409)
        first = add(self.second_customer, event, True)
        next_row = add(self.third_customer, event, True)
        create_reservation(self.second_customer, "first", "backup", self.start, "training-alternative")
        cancel_registration(self.customer, row)
        first.refresh_from_db()
        next_row.refresh_from_db()
        self.assertEqual(first.status, R.INELIGIBLE)
        self.assertEqual(next_row.status, R.CONFIRMED)
        self.assertIsNotNone(next_row.promoted_at)
        self.assertEqual(status(lambda: manage_event(self.admin, event.pk, "capacity", event.revision, capacity=0)), 409)
        foreign = client_for(self.fourth_customer)
        self.assertEqual(foreign.patch(BASE + f"me/{next_row.reference}/cancel/", {}, content_type="application/json").status_code, 404)
        mine = client_for(self.third_customer).get(BASE + "me/").json()["results"]
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]["status"], R.CONFIRMED)

    def test_timing_checkin_completion_and_archive(self):
        event = make(self)
        row = add(self.customer, event)
        queued = add(self.second_customer, event, True)
        with patch("sports_events.service.timezone.now", return_value=event.closes_at):
            self.assertEqual(status(lambda: add(self.third_customer, event)), 409)
            self.assertEqual(status(lambda: check_in(self.reception, row)), 409)
        with patch("sports_events.service.timezone.now", return_value=event.starts_at):
            check_in(self.reception, row)
            self.assertEqual(status(lambda: check_in(self.reception, row)), 409)
            self.assertEqual(status(lambda: cancel_registration(self.admin, row, "Late withdrawal", staff=True)), 409)
        with patch("sports_events.service.timezone.now", return_value=event.ends_at):
            finished = manage_event(self.admin, event.pk, "complete", event.revision)
        queued.refresh_from_db()
        self.assertEqual(queued.status, R.EXPIRED)
        row.refresh_from_db()
        self.assertIsNotNone(row.checked_in_at)
        self.assertEqual(manage_event(self.admin, event.pk, "archive", finished.revision).status, E.ARCHIVED)
        self.assertEqual(EventAudit.objects.filter(event=event, kind="check_in").count(), 1)

    def test_event_cancellation_is_atomic_and_releases_facility(self):
        event = make(self)
        row = add(self.customer, event)
        queued = add(self.second_customer, event, True)
        with patch("sports_events.service.audit", side_effect=RuntimeError("Audit write failed")):
            with self.assertRaises(RuntimeError):
                manage_event(self.admin, event.pk, "cancel", event.revision, reason="Weather")
        row.refresh_from_db()
        self.assertEqual(row.status, R.CONFIRMED)
        cancelled = manage_event(self.admin, event.pk, "cancel", event.revision, reason="Weather")
        self.assertEqual(cancelled.status, E.CANCELLED)
        queued.refresh_from_db()
        self.assertEqual(queued.status, R.CANCELLED)
        create_reservation(self.customer, "first", "pitch", self.start, "released-timeslot")

    def test_seed_is_idempotent(self):
        self.first.slug = "demo-velocity-arena"
        self.first.is_synthetic = True
        self.first.save(update_fields=["slug", "is_synthetic"])
        self.admin.email = "attendance-seed@coaching.sportsync.test"
        self.admin.save(update_fields=["email"])
        for index, customer in enumerate((self.customer, self.second_customer, self.third_customer)):
            customer.email = f"fixture-{index}@enrolment.sportsync.test"
            customer.save(update_fields=["email"])
        first, second = StringIO(), StringIO()
        call_command("seed_demo_events", stdout=first)
        baseline = (Event.objects.count(), Registration.objects.count(), EventAudit.objects.count())
        call_command("seed_demo_events", stdout=second)
        self.assertIn("Created 4", first.getvalue())
        self.assertIn("Created 0", second.getvalue())
        self.assertEqual(baseline, (Event.objects.count(), Registration.objects.count(), EventAudit.objects.count()))


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class EventRaceTests(TransactionTestCase):
    compete = test_scheduling.SchedulingConcurrencyTests.compete

    def setUp(self):
        if connection.vendor != "mysql":
            self.skipTest("Independent MySQL connections required")
        setup(self)

    def test_final_place(self):
        event = make(self)
        self.assertEqual(self.compete([lambda: status(lambda: add(self.customer, event)),
                                      lambda: status(lambda: add(self.second_customer, event))], "sports_events_event", event), [201, 409])
        self.assertEqual(event.registrations.filter(status=R.CONFIRMED).count(), 1)

    def test_event_and_booking_share_facility(self):
        draft = make(self, published=False)
        self.assertEqual(self.compete([
            lambda: status(lambda: manage_event(self.admin, draft.pk, "publish", draft.revision)),
            lambda: status(lambda: create_reservation(self.customer, "first", "pitch", self.start, "event-versus-booking")),
        ], "catalogue_facility", self.pitch), [201, 409])
        self.assertEqual(Event.objects.filter(status=E.SCHEDULED).count() + Reservation.objects.count(), 1)

    def test_event_and_training_share_facility(self):
        draft = make(self, published=False)
        admin = client_for(self.admin)
        self.second_admin.is_superuser = True
        self.second_admin.save(update_fields=["is_superuser"])
        self.assertEqual(self.compete([
            lambda: status(lambda: manage_event(self.second_admin, draft.pk, "publish", draft.revision)),
            lambda: admin.post(test_scheduling.BASE + "sessions/", test_scheduling.proposal(self), content_type="application/json").status_code,
        ], "catalogue_facility", self.pitch), [201, 409])
        self.assertEqual(Event.objects.filter(status=E.SCHEDULED).count() + TrainingSession.objects.filter(status=Status.SCHEDULED).count(), 1)

    def test_event_and_training_share_customer(self):
        event = make(self, facility_id=self.backup.pk)
        session = training(self, self.pitch)
        self.assertEqual(self.compete([
            lambda: status(lambda: add(self.customer, event)),
            lambda: status(lambda: admit(self.customer, session.pk, self.customer.pk, "enrol", "training-during-event")),
        ], "accounts_user", self.customer), [201, 409])
        self.assertEqual(event.registrations.count() + session.enrolments.count(), 1)

    def test_event_and_booking_share_customer(self):
        event = make(self, facility_id=self.backup.pk)
        self.assertEqual(self.compete([
            lambda: status(lambda: add(self.customer, event)),
            lambda: status(lambda: create_reservation(self.customer, "first", "pitch", self.start, "booking-during-event")),
        ], "accounts_user", self.customer), [201, 409])
        self.assertEqual(event.registrations.count() + Reservation.objects.count(), 1)

    def test_duplicate_requests_replay_without_allocating_twice(self):
        event = make(self)
        def run():
            _, created = register(self.customer, event.pk, False, "duplicate-event-key")
            return 201 if created else 200
        self.assertEqual(self.compete([run, run], "accounts_user", self.customer), [200, 201])
        self.assertEqual(event.registrations.count(), 1)
        self.assertEqual(RegistrationRequest.objects.count(), 1)

    def test_cancel_and_newcomer_cannot_bypass_fifo(self):
        event = make(self)
        confirmed = add(self.customer, event)
        first = add(self.second_customer, event, True)
        self.assertEqual(self.compete([
            lambda: status(lambda: cancel_registration(self.customer, confirmed), 200),
            lambda: status(lambda: add(self.third_customer, event, True)),
        ], "accounts_user", self.second_customer), [200, 201])
        first.refresh_from_db()
        self.assertEqual(first.status, R.CONFIRMED)
        self.assertEqual(event.registrations.filter(status=R.CONFIRMED).count(), 1)

    def test_checkin_races_against_event_and_participant_cancellation(self):
        event = make(self)
        row = add(self.customer, event)
        with patch("sports_events.service.timezone.now", return_value=event.starts_at):
            result = self.compete([
                lambda: status(lambda: check_in(self.reception, row), 200),
                lambda: status(lambda: manage_event(self.admin, event.pk, "cancel", event.revision, reason="Weather"), 200),
            ], "sports_events_event", event)
            self.assertIn(result, ([200, 200], [200, 409]))
            row.refresh_from_db()
            self.assertEqual(row.status, R.CONFIRMED if row.checked_in_at else R.CANCELLED)
        event = make(self, facility_id=self.backup.pk)
        row = add(self.customer, event)
        with patch("sports_events.service.timezone.now", return_value=event.starts_at):
            self.assertEqual(self.compete([
                lambda: status(lambda: check_in(self.reception, row), 200),
                lambda: status(lambda: cancel_registration(self.admin, row, "Desk request", staff=True), 200),
            ], "accounts_user", self.customer), [200, 409])
        row.refresh_from_db()
        self.assertEqual(row.status, R.CONFIRMED if row.checked_in_at else R.CANCELLED)
