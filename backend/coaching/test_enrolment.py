from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from accounts.models import User, VenueRoleAssignment
from reservations.models import Reservation
from reservations.service import ReservationError, cancel_reservation, create_reservation

from . import test_scheduling
from .enrolment_service import admit
from .enrolment_state import Seat, transition
from .models import EnrolmentEvent, EnrolmentRequest, TrainingEnrolment, TrainingSession
from .scheduling import Status, store_occurrence, venue_zone

BASE = "/api/v1/coaching/"


def setup_enrolment(case):
    test_scheduling.setup_schedule(case)
    case.venue_admin = case.admin
    case.second_customer = User.objects.create_user("wait-one@training.test", email_verified_at=timezone.now(),
                                                   first_name="Mina", last_name="Roy")
    case.third_customer = User.objects.create_user("wait-two@training.test", email_verified_at=timezone.now(),
                                                  first_name="Dev", last_name="Bose")
    case.new_customer = User.objects.create_user("newcomer@training.test", email_verified_at=timezone.now())
    case.unverified = User.objects.create_user("unverified@training.test")
    # Separate facilities and coaches let the customer commitment check exercise a genuine overlap.
    interval = (case.day, case.start, case.start + timedelta(hours=1))
    case.session = store_occurrence(case.batch, case.pitch, [case.other_coach], interval, venue_zone(case.first),
                                    Status.SCHEDULED, case.admin)
    case.remote_session = store_occurrence(case.remote_batch, case.remote, [case.coach], interval, venue_zone(case.second),
                                           Status.SCHEDULED, case.second_admin)
    TrainingSession.objects.filter(pk__in=[case.session.pk, case.remote_session.pk]).update(enrolment_capacity=1)


def customer_path(session):
    return BASE + f"training/sessions/{session.reference}/"


def roster_path(session):
    return BASE + f"staff/enrolment/sessions/{session.reference}/"


def join(client, session, action="enrol", key=None):
    return client.post(customer_path(session), {"action": action}, content_type="application/json",
                       headers={"Idempotency-Key": key or uuid4().hex})


def owner_cancel(client, reference, key=None):
    return client.patch(BASE + f"training/enrolments/{reference}/", {}, content_type="application/json",
                        headers={"Idempotency-Key": key or uuid4().hex})


def client_for(user):
    client = Client()
    client.force_login(user)
    return client


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class EnrolmentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_enrolment(cls)

    def add(self, user, *, session=None, action="enrol", expected=201):
        response = join(client_for(user), session or self.session, action)
        self.assertEqual(response.status_code, expected, response.content)
        return response.json()

    def test_verified_customer_only_and_no_new_membership_gate(self):
        self.assertEqual(join(Client(), self.session).status_code, 401)
        self.assertEqual(join(client_for(self.unverified), self.session).status_code, 403)
        for role in (self.admin, self.trainer, self.reception):
            self.assertEqual(join(client_for(role), self.session).status_code, 403)
        customer = client_for(self.customer)
        self.assertEqual(customer.post(customer_path(self.session), {"action": "enrol"}, content_type="application/json").status_code, 400)
        self.assertEqual(join(customer, self.session).status_code, 201)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.second_customer)
        self.assertEqual(join(csrf, self.session, "waitlist").status_code, 403)
        with self.settings(IDENTITY_LOCAL_ENABLED=False):
            self.assertEqual(customer.get(BASE + "training/enrolments/").status_code, 503)

    def test_capacity_unconfigured_and_closed_sessions_do_not_enrol(self):
        admin = client_for(self.admin)
        TrainingSession.objects.filter(pk=self.session.pk).update(enrolment_capacity=None, status=Status.DRAFT)
        self.assertEqual(self.add(self.customer, expected=409)["code"], "session_unavailable")
        TrainingSession.objects.filter(pk=self.session.pk).update(status=Status.SCHEDULED)
        self.assertEqual(self.add(self.customer, expected=409)["code"], "session_unavailable")
        for capacity in (0, -1, 25, None, True):
            self.assertEqual(admin.patch(roster_path(self.session), {"capacity": capacity}, content_type="application/json").status_code, 400)
        self.assertEqual(admin.patch(roster_path(self.session), {"capacity": 2}, content_type="application/json").status_code, 200)
        self.add(self.customer)
        self.add(self.second_customer)
        self.assertEqual(admin.patch(roster_path(self.session), {"capacity": 1}, content_type="application/json").status_code, 409)
        elapsed = timezone.now() - timedelta(hours=2)
        TrainingSession.objects.filter(pk=self.session.pk).update(starts_at=elapsed, ends_at=elapsed + timedelta(hours=1))
        self.assertEqual(self.add(self.third_customer, expected=409)["code"], "session_unavailable")
        TrainingSession.objects.filter(pk=self.session.pk).update(status=Status.COMPLETED, completed_at=timezone.now())
        self.assertEqual(self.add(self.third_customer, expected=409)["code"], "session_unavailable")
        self.assertEqual(admin.patch(roster_path(self.session), {"capacity": 3}, content_type="application/json").status_code, 409)

    def test_idempotent_replay_duplicate_prevention_and_db_constraints(self):
        customer = client_for(self.customer)
        response = join(customer, self.session, key="first-key")
        self.assertEqual(response.status_code, 201)
        reference = response.json()["enrolment"]["reference"]
        repeated = join(customer, self.session, key="first-key")
        self.assertTrue(repeated.headers.get("Idempotent-Replay"))
        self.assertEqual(repeated.json()["enrolment"]["reference"], reference)
        self.assertEqual(join(customer, self.session, "waitlist", "first-key").json()["code"], "idempotency_conflict")
        self.assertEqual(join(customer, self.session, key="new-attempt").json()["code"], "already_enrolled")
        for operation in (
            lambda: TrainingSession.objects.filter(pk=self.session.pk).update(enrolment_capacity=0),
            lambda: TrainingEnrolment.objects.filter(reference=reference).update(active=None),
            lambda: TrainingEnrolment.objects.filter(reference=reference).update(confirmed_at=None),
            lambda: transition(TrainingEnrolment(session=self.session, customer=self.customer), Seat.WAITLISTED, self.customer),
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                operation()
        self.assertEqual(owner_cancel(customer, reference, "cancel-initial").status_code, 200)
        self.assertTrue(owner_cancel(customer, reference, "cancel-initial").headers.get("Idempotent-Replay"))
        self.assertEqual(join(customer, self.session, key="first-key").json()["enrolment"]["status"], Seat.CUSTOMER_CANCELLED)
        later = join(customer, self.session, key="after-cancellation")
        self.assertEqual(later.status_code, 201)
        self.assertNotEqual(later.json()["enrolment"]["reference"], reference)

    def test_customer_overlap_is_bidirectional_but_waitlist_uses_no_time(self):
        reservation, _ = create_reservation(self.customer, self.first.slug, self.backup.slug, self.start, "reservation-first")
        self.assertEqual(self.add(self.customer, expected=409)["code"], "schedule_conflict")
        cancel_reservation(self.customer, reservation["reference"], "", "clear-reservation-first")
        self.add(self.second_customer)
        self.assertEqual(self.add(self.second_customer, session=self.remote_session, expected=409)["code"], "schedule_conflict")
        with self.assertRaises(ReservationError) as error:
            create_reservation(self.second_customer, self.first.slug, self.backup.slug, self.start, "enrolment-first")
        self.assertEqual(error.exception.code, "training_conflict")
        self.add(self.third_customer, action="waitlist")
        self.add(self.third_customer, session=self.remote_session)
        self.assertEqual(self.session.enrolments.filter(status=Seat.CONFIRMED).count(), 1)
        self.assertEqual(self.remote_session.enrolments.filter(status=Seat.CONFIRMED).count(), 1)

    def test_waitlist_requires_consent_and_promotes_in_order(self):
        self.assertEqual(self.add(self.third_customer, action="waitlist", expected=409)["code"], "seat_available")
        booked = self.add(self.customer)["enrolment"]
        self.assertEqual(self.add(self.second_customer, expected=409)["code"], "session_full")
        self.assertFalse(self.session.enrolments.filter(customer=self.second_customer).exists())
        first = self.add(self.second_customer, action="waitlist")["enrolment"]
        second = self.add(self.third_customer, action="waitlist")["enrolment"]
        self.assertEqual((first["waitlistPosition"], second["waitlistPosition"]), (1, 2))
        self.assertEqual(owner_cancel(client_for(self.customer), booked["reference"]).status_code, 200)
        confirmed = TrainingEnrolment.objects.get(reference=first["reference"])
        self.assertEqual(confirmed.status, Seat.CONFIRMED)
        self.assertEqual(list(confirmed.events.values_list("to_status", flat=True)), [Seat.WAITLISTED, Seat.CONFIRMED])
        other = client_for(self.third_customer).get(BASE + f"training/enrolments/{second['reference']}/").json()["enrolment"]
        self.assertEqual(other["waitlistPosition"], 1)
        self.assertEqual(owner_cancel(client_for(self.third_customer), second["reference"]).json()["enrolment"]["status"], Seat.WITHDRAWN)
        self.assertEqual(self.session.enrolments.filter(status=Seat.CONFIRMED).count(), 1)

    def test_promotion_skips_conflict_and_records_reason_then_capacity_promotes_next(self):
        booked = self.add(self.customer)["enrolment"]
        first = self.add(self.second_customer, action="waitlist")["enrolment"]
        next_ticket = self.add(self.third_customer, action="waitlist")["enrolment"]
        last = self.add(self.new_customer, action="waitlist")["enrolment"]
        create_reservation(self.second_customer, self.first.slug, self.backup.slug, self.start, "waitlist-conflict")
        self.assertEqual(owner_cancel(client_for(self.customer), booked["reference"]).status_code, 200)
        rejected = TrainingEnrolment.objects.get(reference=first["reference"])
        self.assertEqual(rejected.status, Seat.INELIGIBLE)
        self.assertIn("overlaps", rejected.events.last().reason)
        self.assertEqual(TrainingEnrolment.objects.get(reference=next_ticket["reference"]).status, Seat.CONFIRMED)
        response = client_for(self.admin).patch(roster_path(self.session), {"capacity": 2}, content_type="application/json")
        self.assertEqual(response.json()["availability"]["confirmedCount"], 2)
        self.assertEqual(TrainingEnrolment.objects.get(reference=last["reference"]).status, Seat.CONFIRMED)

    def test_promotion_rechecks_account_and_expiry_is_audited(self):
        booked = self.add(self.customer)["enrolment"]
        disabled = self.add(self.second_customer, action="waitlist")["enrolment"]
        waiting = self.add(self.third_customer, action="waitlist")["enrolment"]
        User.objects.filter(pk=self.second_customer.pk).update(is_active=False)
        self.assertEqual(owner_cancel(client_for(self.customer), booked["reference"]).status_code, 200)
        self.assertEqual(TrainingEnrolment.objects.get(reference=disabled["reference"]).status, Seat.INELIGIBLE)
        self.assertEqual(TrainingEnrolment.objects.get(reference=waiting["reference"]).status, Seat.CONFIRMED)
        still_waiting = self.add(self.new_customer, action="waitlist")["enrolment"]
        elapsed = timezone.now() - timedelta(minutes=5)
        TrainingSession.objects.filter(pk=self.session.pk).update(starts_at=elapsed)
        self.assertEqual(owner_cancel(client_for(self.third_customer), waiting["reference"]).status_code, 409)
        call_command("expire_training_waitlists")
        record = TrainingEnrolment.objects.get(reference=still_waiting["reference"])
        self.assertEqual(record.status, Seat.EXPIRED)
        self.assertIsNone(record.events.last().actor_id)

    def test_session_cancellation_closes_all_and_reschedule_protects_confirmed(self):
        seated = self.add(self.customer)["enrolment"]
        waiting = self.add(self.second_customer, action="waitlist")["enrolment"]
        admin = client_for(self.admin)
        path = BASE + f"staff/schedule/sessions/{self.session.reference}/"
        update = {"action": "edit", "revision": self.session.revision, "facility": self.backup.pk,
                  "coaches": [self.other_coach.pk], "dates": [self.day.isoformat()], "startTime": "10:00", "endTime": "11:00"}
        response = admin.patch(path, update, content_type="application/json")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("confirmed enrolment", str(response.json()["fields"]))
        self.assertEqual(admin.patch(path, {"action": "cancel", "revision": self.session.revision, "reason": "Facility closure"},
                                     content_type="application/json").status_code, 200)
        for ref in (seated["reference"], waiting["reference"]):
            item = TrainingEnrolment.objects.get(reference=ref)
            self.assertEqual(item.status, Seat.SESSION_CANCELLED)
            self.assertEqual(item.events.last().reason, "Facility closure")
        self.assertFalse(self.session.enrolments.filter(active=True).exists())
        self.assertEqual(self.add(self.third_customer, expected=409)["code"], "session_unavailable")
        self.assertFalse(TrainingSession.objects.get(pk=self.session.pk).allocation_key)

    def test_owner_staff_and_coach_scopes_and_staff_assisted_allocation(self):
        admin = client_for(self.admin)
        foreign = client_for(self.second_admin)
        self.assertEqual(foreign.get(roster_path(self.session)).status_code, 404)
        self.assertEqual(client_for(self.reception).get(roster_path(self.session)).status_code, 403)
        lookup = admin.post(roster_path(self.session) + "lookup/", {"email": self.second_customer.email},
                            content_type="application/json")
        self.assertEqual(lookup.json()["customer"]["id"], self.second_customer.pk)
        assisted = admin.post(roster_path(self.session), {"action": "enrol", "customerId": self.second_customer.pk},
                              content_type="application/json", headers={"Idempotency-Key": "staff-add"})
        self.assertEqual(assisted.status_code, 201, assisted.content)
        ref = assisted.json()["enrolment"]["reference"]
        self.assertEqual(client_for(self.customer).get(BASE + f"training/enrolments/{ref}/").status_code, 404)
        self.assertEqual(owner_cancel(client_for(self.customer), ref).status_code, 404)
        coach_path = BASE + f"me/sessions/{self.session.reference}/roster/"
        self.assertEqual(client_for(self.trainer).get(coach_path).status_code, 404)
        roster = client_for(self.other).get(coach_path).json()
        self.assertEqual(roster["participants"], [{"name": "Mina Roy"}])
        self.assertEqual(roster["confirmedCount"], 1)
        self.assertNotIn(self.second_customer.email, str(roster))
        staff_cancel = admin.patch(roster_path(self.session) + f"enrolments/{ref}/", {"reason": "Requested by customer"},
                                   content_type="application/json", headers={"Idempotency-Key": "staff-cancel"})
        self.assertEqual(staff_cancel.json()["enrolment"]["status"], Seat.STAFF_CANCELLED)

    def test_transition_and_idempotency_record_roll_back_together(self):
        with patch("coaching.enrolment_service.EnrolmentRequest.objects.create", side_effect=RuntimeError("fixture failure")):
            with self.assertRaises(RuntimeError):
                admit(self.customer, self.session.pk, self.customer.pk, "enrol", "rollback-key")
        self.assertFalse(TrainingEnrolment.objects.exists())
        self.assertFalse(EnrolmentRequest.objects.exists())
        self.assertFalse(EnrolmentEvent.objects.exists())
        self.assertEqual(join(client_for(self.customer), self.session, key="rollback-key").status_code, 201)


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class EnrolmentConcurrencyTests(TransactionTestCase):
    compete = test_scheduling.SchedulingConcurrencyTests.compete

    def setUp(self):
        setup_enrolment(self)

    def test_final_seat_allocates_once_to_two_independent_customers(self):
        first, second = client_for(self.customer), client_for(self.second_customer)
        statuses = self.compete([lambda: join(first, self.session).status_code, lambda: join(second, self.session).status_code],
                                TrainingSession._meta.db_table, self.session)
        self.assertEqual(statuses, [201, 409])
        self.assertEqual(self.session.enrolments.filter(status=Seat.CONFIRMED).count(), 1)

    def test_same_customer_parallel_request_replays_one_enrolment(self):
        first, second = client_for(self.customer), client_for(self.customer)
        statuses = self.compete([
            lambda: join(first, self.session, key="parallel-same").status_code,
            lambda: join(second, self.session, key="parallel-same").status_code,
        ], User._meta.db_table, self.customer)
        self.assertEqual(statuses, [200, 201])
        self.assertEqual(self.session.enrolments.filter(customer=self.customer, active=True).count(), 1)
        self.assertEqual(EnrolmentRequest.objects.count(), 1)

    def test_competing_cancellation_and_new_request_cannot_skip_waitlist(self):
        owner = client_for(self.customer)
        seated = join(owner, self.session).json()["enrolment"]
        queued = join(client_for(self.second_customer), self.session, "waitlist").json()["enrolment"]
        newcomer = client_for(self.new_customer)
        statuses = self.compete([
            lambda: owner_cancel(owner, seated["reference"]).status_code,
            lambda: join(newcomer, self.session).status_code,
        ], User._meta.db_table, self.second_customer)
        self.assertEqual(statuses, [200, 409])
        self.assertEqual(TrainingEnrolment.objects.get(reference=queued["reference"]).status, Seat.CONFIRMED)
        self.assertEqual(self.session.enrolments.filter(status=Seat.CONFIRMED).count(), 1)

    def test_two_cancellations_promote_two_waiters_without_overbooking(self):
        TrainingSession.objects.filter(pk=self.session.pk).update(enrolment_capacity=2)
        first, second = client_for(self.customer), client_for(self.second_customer)
        first_ref = join(first, self.session).json()["enrolment"]["reference"]
        second_ref = join(second, self.session).json()["enrolment"]["reference"]
        join(client_for(self.third_customer), self.session, "waitlist")
        join(client_for(self.new_customer), self.session, "waitlist")
        statuses = self.compete([
            lambda: owner_cancel(first, first_ref).status_code, lambda: owner_cancel(second, second_ref).status_code,
        ], User._meta.db_table, self.third_customer)
        self.assertEqual(statuses, [200, 200])
        self.assertEqual(set(self.session.enrolments.filter(status=Seat.CONFIRMED).values_list("customer_id", flat=True)),
                         {self.third_customer.pk, self.new_customer.pk})
        self.assertEqual(EnrolmentEvent.objects.filter(from_status=Seat.WAITLISTED, to_status=Seat.CONFIRMED).count(), 2)

    def test_conflicting_customer_reservation_and_enrolment_cannot_both_commit(self):
        customer = client_for(self.customer)

        def book():
            try:
                create_reservation(self.customer, self.first.slug, self.backup.slug, self.start, "parallel-reservation")
            except ReservationError as error:
                self.assertEqual(error.code, "training_conflict")
                return error.status
            return 201

        statuses = self.compete([book, lambda: join(customer, self.session).status_code], User._meta.db_table, self.customer)
        self.assertEqual(statuses, [201, 409])
        self.assertEqual(Reservation.objects.filter(status="confirmed").count() + self.session.enrolments.filter(status=Seat.CONFIRMED).count(), 1)
