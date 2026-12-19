import time
from datetime import timedelta
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from accounts.models import User, VenueRoleAssignment
from memberships.models import Subscription
from memberships.pass_service import issue_athlete_pass, rotate_athlete_pass
from memberships.subscription_service import activate_subscription
from memberships.test_subscriptions import make_operator, make_published_plan

from . import test_enrolment, test_scheduling
from .attendance import Method, lookup_proof
from .enrolment_state import Seat, transition
from .models import AttendanceEvent, AttendanceFinalization, TrainingAttendance, TrainingEnrolment, TrainingSession

BASE = "/api/v1/coaching/"
STAFF = BASE + "staff/attendance/sessions/"


def setup_attendance(case):
    test_enrolment.setup_enrolment(case)
    case.now = timezone.now()
    case.session.starts_at = case.now + timedelta(minutes=8)
    case.session.ends_at = case.session.starts_at + timedelta(hours=1)
    case.session.local_date = timezone.localdate(case.session.starts_at, timezone=test_scheduling.ZONE)
    case.session.enrolment_capacity = 4
    case.session.save(update_fields=["starts_at", "ends_at", "local_date", "enrolment_capacity"])
    case.confirmed = transition(TrainingEnrolment(session=case.session, customer=case.customer), Seat.CONFIRMED, case.customer)
    case.another = transition(TrainingEnrolment(session=case.session, customer=case.second_customer), Seat.CONFIRMED, case.second_customer)
    case.waiting = transition(TrainingEnrolment(session=case.session, customer=case.third_customer), Seat.WAITLISTED, case.third_customer)
    case.foreign_reception = User.objects.create_user("other-reception@attendance.test", email_verified_at=case.now)
    VenueRoleAssignment.objects.create(user=case.foreign_reception, role="receptionist", venue=case.second, granted_by=case.admin)
    case.sales = User.objects.create_user("sales@attendance.test", email_verified_at=case.now)
    VenueRoleAssignment.objects.create(user=case.sales, role="sales_executive", venue=case.first, granted_by=case.admin)


def client_for(actor, *, fresh=False):
    client = Client()
    client.force_login(actor)
    if fresh:
        session = client.session
        session["identity_fresh_until"] = time.time() + 180
        session.save()
    return client


def url(session, action=""):
    return STAFF + f"{session.reference}/" + action


def post(client, session, action, payload):
    return client.post(url(session, action), payload, content_type="application/json")


def checkin(client, session, enrolment, proof):
    return post(client, session, "check-in/", {"enrolment": str(enrolment.reference), "proof": proof})


def finish(client, session, action, **fields):
    return client.patch(BASE + f"staff/schedule/sessions/{session.reference}/", {
        "action": action, "revision": session.revision, **fields,
    }, content_type="application/json")


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class AttendanceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_attendance(cls)

    def test_manual_checkin_timing_and_local_clock(self):
        desk = client_for(self.reception)
        opening = self.session.starts_at - timedelta(minutes=30)
        end_of_grace = self.session.starts_at + timedelta(minutes=10)
        proof = lookup_proof(self.reception, self.session, self.confirmed, Method.DESK)
        with patch("coaching.attendance.timezone.now", return_value=opening - timedelta(microseconds=1)):
            response = checkin(desk, self.session, self.confirmed, proof)
            self.assertEqual(response.json()["code"], "checkin_window_closed")
        with patch("coaching.attendance.timezone.now", return_value=opening):
            lookup = post(desk, self.session, "lookup/", {"email": self.customer.email}).json()
            self.assertTrue(lookup["eligible"])
            checked = checkin(desk, self.session, self.confirmed, lookup["proof"])
            self.assertEqual(checked.status_code, 201, checked.content)
            recorded = checked.json()["attendance"]
            self.assertEqual(recorded["status"], "present")
            self.assertEqual(recorded["checkedInAt"], opening.isoformat())
            self.assertTrue(recorded["localCheckedInAt"].endswith("+05:30"))
            self.assertEqual(checkin(desk, self.session, self.confirmed, lookup["proof"]).json()["code"], "attendance_already_recorded")
        late_proof = lookup_proof(self.reception, self.session, self.another, Method.DESK)
        with patch("coaching.attendance.timezone.now", return_value=end_of_grace):
            self.assertEqual(desk.get(url(self.session)).json()["timing"]["classification"], "present")
        with patch("coaching.attendance.timezone.now", return_value=end_of_grace + timedelta(microseconds=1)):
            self.assertEqual(checkin(desk, self.session, self.another, late_proof).json()["attendance"]["status"], "late")
        with patch("coaching.attendance.timezone.now", return_value=self.session.ends_at):
            self.assertEqual(desk.get(url(self.session)).json()["timing"]["classification"], "closed")
        self.assertEqual(AttendanceEvent.objects.count(), 2)

    def test_waitlist_cancelled_draft_and_ineligible_accounts_reject(self):
        desk = client_for(self.reception)
        for enrolment in (self.waiting, self.another):
            if enrolment == self.another:
                transition(enrolment, Seat.STAFF_CANCELLED, self.admin, "Test cancellation")
            response = checkin(desk, self.session, enrolment, lookup_proof(self.reception, self.session, enrolment, Method.DESK))
            self.assertEqual(response.json()["code"], "confirmed_enrolment_required")
        proof = lookup_proof(self.reception, self.session, self.confirmed, Method.DESK)
        User.objects.filter(pk=self.customer.pk).update(is_active=False)
        self.assertEqual(checkin(desk, self.session, self.confirmed, proof).json()["code"], "customer_ineligible")
        User.objects.filter(pk=self.customer.pk).update(is_active=True)
        TrainingSession.objects.filter(pk=self.session.pk).update(status="draft")
        self.assertEqual(checkin(desk, self.session, self.confirmed, proof).json()["code"], "session_unavailable")
        TrainingSession.objects.filter(pk=self.session.pk).update(status="cancelled", cancelled_at=self.now,
                                                                   cancellation_reason="Test cancellation", allocation_key=None)
        self.assertEqual(checkin(desk, self.session, self.confirmed, proof).json()["code"], "session_unavailable")
        self.assertFalse(TrainingAttendance.objects.exists())

    def test_scope_board_lookup_proof_and_csrf(self):
        desk = client_for(self.reception)
        with patch("coaching.attendance_views.timezone.now", return_value=self.session.starts_at):
            board = desk.get(BASE + "staff/attendance/?mode=desk").json()
        self.assertEqual([row["slug"] for row in board["venues"]], ["first"])
        self.assertEqual([row["reference"] for row in board["sessions"]], [str(self.session.reference)])
        self.assertEqual(desk.get(url(self.session)).json()["participants"], [])
        for actor in (self.foreign_reception, self.trainer, self.sales, self.customer):
            client = client_for(actor)
            self.assertEqual(client.get(url(self.session)).status_code, 404)
            self.assertEqual(post(client, self.session, "lookup/", {"email": self.customer.email}).status_code, 404)
        self.assertEqual(client_for(self.other).get(url(self.session)).status_code, 200)
        self.assertEqual(post(client_for(self.other), self.session, "lookup/", {"email": self.customer.email}).status_code, 404)
        self.assertEqual(desk.get(url(self.remote_session)).status_code, 404)
        foreign_proof = lookup_proof(self.admin, self.session, self.confirmed, Method.DESK)
        self.assertEqual(checkin(desk, self.session, self.confirmed, foreign_proof).json()["code"], "lookup_expired")
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.reception)
        self.assertEqual(post(csrf, self.session, "lookup/", {"email": self.customer.email}).status_code, 403)

    def test_athlete_pass_is_optional_identity_lookup_and_keeps_membership_counters(self):
        operator = make_operator("attendance-pass-op@example.test")
        _, version = make_published_plan("attendance-pass", operator, venue=self.first)
        for customer in (self.customer, self.new_customer):
            activate_subscription(customer_id=customer.pk, plan_version_id=version.pk, interval="monthly",
                                  provenance=Subscription.Provenance.FIXTURE_SEED, order_reference="attendance-test-" + str(customer.pk))
        athlete_pass, token, _ = issue_athlete_pass(customer_id=self.customer.pk)
        _, unrelated, _ = issue_athlete_pass(customer_id=self.new_customer.pk)
        desk = client_for(self.reception)
        no_enrolment = post(desk, self.session, "lookup/", {"token": unrelated})
        self.assertEqual(no_enrolment.json()["code"], "confirmed_enrolment_required")
        _, replacement = rotate_athlete_pass(customer_id=self.customer.pk, pass_reference=athlete_pass.reference)
        self.assertEqual(post(desk, self.session, "lookup/", {"token": token}).json()["code"], "pass_unavailable")
        response = post(desk, self.session, "lookup/", {"token": replacement})
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data["source"], "athlete_pass")
        self.assertNotIn(replacement, str(data))
        self.assertNotIn("subscription", str(data))
        self.assertEqual(checkin(desk, self.session, self.confirmed, data["proof"]).json()["attendance"]["method"], "athlete_pass")
        athlete_pass.refresh_from_db()
        self.assertEqual(athlete_pass.verification_count, 0)

    def test_coach_bulk_is_scoped_and_atomic_and_admin_corrections_keep_timestamp(self):
        coach = client_for(self.other)
        ids = [str(self.confirmed.reference), str(self.another.reference)]
        result = post(coach, self.session, "mark/", {"enrolments": [ids[0]], "status": "present"})
        self.assertEqual(result.status_code, 201, result.content)
        record = TrainingAttendance.objects.get(enrolment=self.confirmed)
        original = record.checked_in_at
        after_end = self.session.ends_at + timedelta(minutes=1)
        with patch("coaching.attendance.timezone.now", return_value=after_end):
            mixed = post(coach, self.session, "mark/", {"enrolments": [ids[1], str(self.waiting.reference)], "status": "absent"})
            self.assertEqual(mixed.json()["code"], "confirmed_enrolment_required")
            self.assertFalse(TrainingAttendance.objects.filter(enrolment=self.another).exists())
            remedy = url(self.session, f"corrections/{self.confirmed.reference}/")
            payload = {"status": "late", "reason": "Review of the desk entry", "revision": 1}
            self.assertEqual(coach.patch(remedy, payload, content_type="application/json").status_code, 404)
            admin = client_for(self.admin)
            self.assertEqual(admin.patch(remedy, payload, content_type="application/json").json()["code"], "fresh_authentication_required")
            admin = client_for(self.admin, fresh=True)
            self.assertEqual(admin.patch(remedy, {**payload, "reason": ""}, content_type="application/json").status_code, 400)
            self.assertEqual(admin.patch(remedy, payload, content_type="application/json").status_code, 200)
            self.assertEqual(admin.patch(remedy, {**payload, "status": "absent"}, content_type="application/json").json()["code"],
                             "stale_attendance")
        record.refresh_from_db()
        self.assertEqual(record.checked_in_at, original)
        self.assertEqual(list(record.events.values_list("previous_status", "status", "checked_in_at")),
                         [("", "present", original), ("present", "late", original)])
        self.assertEqual(record.events.last().reason, "Review of the desk entry")

    def test_completion_finalization_disposition_and_customer_privacy(self):
        admin = client_for(self.admin, fresh=True)
        original = post(client_for(self.other), self.session, "mark/", {"enrolments": [str(self.confirmed.reference)], "status": "present"})
        self.assertEqual(original.status_code, 201, original.content)
        result = post(admin, self.session, "finalize/", {"disposition": "absent", "reason": "Fixture review"})
        self.assertEqual(result.json()["code"], "session_completion_required")
        with patch("coaching.attendance.timezone.now", return_value=self.session.ends_at + timedelta(minutes=1)):
            response = finish(admin, self.session, "complete")
            self.assertEqual(response.status_code, 200, response.content)
            self.assertFalse(AttendanceFinalization.objects.exists())
            self.assertEqual(post(admin, self.session, "finalize/", {}).json()["code"], "unmarked_attendance")
            request = {"disposition": "excused", "reason": "Recorded before roster sign-off"}
            final = post(admin, self.session, "finalize/", request)
            self.assertEqual(final.status_code, 201, final.content)
            self.assertEqual(post(admin, self.session, "finalize/", request).status_code, 200)
            correction = admin.patch(url(self.session, f"corrections/{self.confirmed.reference}/"),
                                     {"status": "late", "reason": "After finalization", "revision": 1}, content_type="application/json")
            self.assertEqual(correction.json()["code"], "attendance_finalized")
        self.assertEqual(AttendanceFinalization.objects.count(), 1)
        self.assertEqual(TrainingAttendance.objects.get(enrolment=self.another).status, "excused")
        self.assertFalse(TrainingAttendance.objects.filter(enrolment=self.waiting).exists())
        history = client_for(self.customer).get(BASE + "training/attendance/").json()
        self.assertEqual([item["attendance"]["status"] for item in history["results"]], ["present"])
        self.assertEqual(history["summary"]["attended"], 1)
        self.assertNotIn("Recorded before roster", str(history))
        self.assertEqual(client_for(self.third_customer).get(BASE + "training/attendance/").json()["results"], [])

    def test_checked_in_cancellation_rejects_individual_and_requires_session_review(self):
        proof = lookup_proof(self.reception, self.session, self.confirmed, Method.DESK)
        self.assertEqual(checkin(client_for(self.reception), self.session, self.confirmed, proof).status_code, 201)
        response = test_enrolment.owner_cancel(client_for(self.customer), self.confirmed.reference, "attend-cancel")
        self.assertEqual(response.json()["code"], "attendance_recorded")
        admin = client_for(self.admin, fresh=True)
        self.assertEqual(finish(admin, self.session, "cancel", reason="Unexpected closure").status_code, 400)
        closed = finish(admin, self.session, "cancel", reason="Unexpected closure", attendanceDisposition="retain_for_review")
        self.assertEqual(closed.status_code, 200, closed.content)
        self.assertTrue(TrainingAttendance.objects.filter(enrolment=self.confirmed, status="present").exists())
        self.assertEqual(post(admin, self.session, "finalize/", {}).json()["code"], "attendance_disposition_required")
        final = post(admin, self.session, "finalize/", {"disposition": "retain", "reason": "Preserve original evidence"})
        self.assertEqual(final.status_code, 201, final.content)
        customer = client_for(self.customer).get(BASE + "training/attendance/").json()
        self.assertTrue(customer["results"][0]["cancelled"])
        self.assertEqual(customer["results"][0]["attendance"]["status"], "present")
        self.assertEqual(customer["summary"]["attended"], 0)

    def test_mysql_constraints_and_superadmin_permissions(self):
        root = User.objects.create_superuser("global@attendance.test", email_verified_at=self.now)
        self.assertEqual(client_for(root).get(url(self.session)).status_code, 200)
        self.assertEqual(post(client_for(root), self.session, "mark/", {
            "enrolments": [str(self.confirmed.reference)], "status": "present",
        }).status_code, 201)
        item = TrainingAttendance.objects.get(enrolment=self.confirmed)
        for operation in (
            lambda: TrainingAttendance.objects.create(enrolment=self.confirmed, status="present", method="roster", recorded_by=root),
            lambda: TrainingAttendance.objects.filter(pk=item.pk).update(method="desk", checked_in_at=None),
            lambda: TrainingAttendance.objects.filter(pk=item.pk).update(status="unknown"),
            lambda: AttendanceEvent.objects.create(attendance=item, revision=2, previous_status="present", status="absent",
                                                   method="correction", checked_in_at=item.checked_in_at, actor=root),
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                operation()


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class AttendanceConcurrencyTests(TransactionTestCase):
    compete = test_scheduling.SchedulingConcurrencyTests.compete

    def setUp(self):
        setup_attendance(self)

    def check_desk(self, client, actor):
        return checkin(client, self.session, self.confirmed,
                       lookup_proof(actor, self.session, self.confirmed, Method.DESK)).status_code

    def test_concurrent_checkins_create_one_record_and_one_event(self):
        desk, admin = client_for(self.reception), client_for(self.admin)
        outcomes = self.compete([
            lambda: self.check_desk(desk, self.reception), lambda: self.check_desk(admin, self.admin),
        ], User._meta.db_table, self.customer)
        self.assertEqual(outcomes, [201, 409])
        self.assertEqual(TrainingAttendance.objects.count(), 1)
        self.assertEqual(AttendanceEvent.objects.count(), 1)

    def test_concurrent_enrolment_cancellation_and_checkin_commit_one_outcome(self):
        desk, athlete = client_for(self.reception), client_for(self.customer)
        outcomes = self.compete([
            lambda: self.check_desk(desk, self.reception),
            lambda: test_enrolment.owner_cancel(athlete, self.confirmed.reference).status_code,
        ], User._meta.db_table, self.customer)
        self.assertIn(outcomes, ([200, 409], [201, 409]))
        self.confirmed.refresh_from_db()
        self.assertEqual(TrainingAttendance.objects.filter(enrolment=self.confirmed).exists(), self.confirmed.status == Seat.CONFIRMED)

    def test_concurrent_session_cancellation_needs_explicit_evidence_retention(self):
        desk, admin = client_for(self.reception), client_for(self.admin)
        outcomes = self.compete([
            lambda: self.check_desk(desk, self.reception),
            lambda: finish(admin, self.session, "cancel", reason="Unexpected closure").status_code,
        ], TrainingSession._meta.db_table, self.session)
        self.assertIn(outcomes, ([200, 409], [201, 400]))
        self.session.refresh_from_db()
        self.assertEqual(TrainingAttendance.objects.filter(enrolment=self.confirmed).exists(), self.session.status == "scheduled")

    def test_concurrent_finalization_replays_the_same_sealed_roster(self):
        now = timezone.now()
        TrainingSession.objects.filter(pk=self.session.pk).update(
            starts_at=now - timedelta(hours=2), ends_at=now - timedelta(hours=1), status="completed", completed_at=now,
        )
        left, right = client_for(self.admin, fresh=True), client_for(self.admin, fresh=True)
        payload = {"disposition": "excused", "reason": "Verified closure"}
        outcomes = self.compete([
            lambda: post(left, self.session, "finalize/", payload).status_code,
            lambda: post(right, self.session, "finalize/", payload).status_code,
        ], User._meta.db_table, self.admin)
        self.assertEqual(outcomes, [200, 201])
        self.assertEqual(AttendanceFinalization.objects.count(), 1)
        self.assertEqual(AttendanceEvent.objects.count(), 2)
