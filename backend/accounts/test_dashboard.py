from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from django.test import Client, TestCase, override_settings
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from coaching.enrolment_service import admit
from coaching.test_attendance import client_for, finish, post
from commerce.test_payments import PaymentSetup
from equipment.service import issue_equipment, return_equipment
from equipment.tests import reserve, setup_equipment
from reservations.models import Reservation
from reservations.service import create_reservation
from sports_events.tests import add, make
from .dashboard import day_bounds

BASE = "/api/v1/dashboard/"


def request(user, **query):
    return client_for(user).get(BASE, query)


def metrics(response):
    return {row["label"]: row["value"] for row in response.json()["metrics"]}


def rows(response, title):
    return next(panel["rows"] for panel in response.json()["panels"] if panel["title"] == title)


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_equipment(cls)

    def test_customer_workflows_and_ownership(self):
        create_reservation(self.customer, self.first.slug, self.backup.slug, self.start + timedelta(days=2), "dashboard-booking")
        admit(self.customer, self.session.pk, self.customer.pk, "enrol", "dashboard-training")
        admit(self.second_customer, self.session.pk, self.second_customer.pk, "waitlist", "dashboard-waitlist")
        event = make(self, starts_at=self.start + timedelta(days=1), ends_at=self.start + timedelta(days=1, hours=1))
        add(self.customer, event)
        add(self.second_customer, event, True)
        reserve(self)
        mine = request(self.customer, customer=self.second_customer.pk)
        self.assertIn("Confirmed", rows(mine, "Training commitments")[0]["status"])
        self.assertEqual(len(rows(mine, "Equipment due and reserved")), 1)
        self.assertEqual(len(rows(mine, "Facility reservations")), 1)
        self.assertEqual(len(rows(mine, "Event registrations")), 1)
        other = request(self.second_customer, customer=self.customer.pk)
        self.assertEqual(rows(other, "Facility reservations"), [])
        self.assertEqual(rows(other, "Training commitments")[0]["status"], "Waitlisted")
        self.assertEqual(rows(other, "Event registrations")[0]["status"], "Waitlisted")
        self.assertIn("no-store", mine.headers["Cache-Control"])
        self.assertEqual(Client().get(BASE).status_code, 401)
        self.assertEqual(request(self.customer, role="platform").status_code, 403)

    def test_coaching_assignment_completion_and_progress(self):
        self.session.enrolment_capacity = 2
        self.session.save(update_fields=["enrolment_capacity"])
        admit(self.customer, self.session.pk, self.customer.pk, "enrol", "coach-rehearsal")
        admit(self.second_customer, self.remote_session.pk, self.second_customer.pk, "enrol", "remote-rehearsal")
        admit(self.third_customer, self.session.pk, self.third_customer.pk, "enrol", "desk-rehearsal")
        self.assertEqual(request(self.other, role="coach", venue=self.second.slug).status_code, 404)
        response = request(self.other, role="coach", venue=self.first.slug)
        self.assertEqual(len(rows(response, "Upcoming training")), 1)
        self.assertIn("2 confirmed", rows(response, "Upcoming training")[0]["status"])
        enrolment = self.session.enrolments.get(customer=self.customer)
        now = timezone.now()
        self.session.starts_at = now - timedelta(minutes=20)
        self.session.save(update_fields=["starts_at"])
        desk = client_for(self.reception)
        lookup = post(desk, self.session, "lookup/", {"email": self.third_customer.email}).json()
        desk_row = self.session.enrolments.get(customer=self.third_customer)
        checked = post(desk, self.session, "check-in/", {"enrolment": str(desk_row.reference), "proof": lookup["proof"]})
        self.assertEqual(checked.status_code, 201, checked.content)
        coach = client_for(self.other)
        mark = post(coach, self.session, "mark/", {"enrolments": [str(enrolment.reference)], "status": "late"})
        self.assertEqual(mark.status_code, 201, mark.content)
        self.session.ends_at = now - timedelta(minutes=1)
        self.session.save(update_fields=["ends_at"])
        admin = client_for(self.admin, fresh=True)
        done = finish(admin, self.session, "complete")
        self.assertEqual(done.status_code, 200, done.content)
        self.assertEqual(metrics(request(self.admin))["Attendance awaiting finalization"], 1)
        self.assertEqual(post(admin, self.session, "finalize/", {}).status_code, 201)
        self.assertEqual(metrics(request(self.customer))["Finalized sessions attended"], 1)
        self.assertEqual(metrics(request(self.admin))["Attendance awaiting finalization"], 0)

    def test_reception_scope_and_equipment_counts_after_issue_return(self):
        loan, _ = reserve(self)
        self.assertEqual(request(self.reception, venue=self.second.slug).status_code, 404)
        self.assertEqual(request(self.reception, role="admin").status_code, 403)
        ready = metrics(request(self.reception))
        self.assertEqual(ready["Equipment loans awaiting issue"], 1)
        self.assertNotIn("Recorded payment claims", ready)
        issue_equipment(self.reception, rental_id=loan.pk)
        self.assertEqual(metrics(request(self.reception))["Equipment loans awaiting return"], 1)
        return_equipment(self.reception, rental_id=loan.pk, returned_quantity=1, expected_returned=0)
        self.assertEqual(metrics(request(self.reception))["Equipment loans awaiting return"], 0)

    def test_multiple_roles_never_inherit_other_venue_access(self):
        VenueRoleAssignment.objects.create(user=self.admin, venue=self.second, role="coach", granted_by=self.admin)
        view = request(self.admin, role="coach", venue=self.second.slug).json()
        self.assertEqual(view["venues"], [[self.second.slug, self.second.name]])
        self.assertFalse(any(row["path"] == "/commerce" for row in view["links"]))
        self.assertEqual(request(self.admin, role="admin", venue=self.second.slug).status_code, 404)
        self.assertEqual(request(self.admin, role="coach", venue=self.first.slug).status_code, 404)
        self.assertEqual(request(self.admin, role="admin", venue=self.first.slug).status_code, 200)

    def test_venue_days_and_bounded_rows(self):
        now = datetime(2026, 12, 13, 20, 0, tzinfo=UTC)
        start, end = day_bounds(now, "Asia/Kolkata")
        self.assertEqual(start, datetime(2026, 12, 13, 18, 30, tzinfo=UTC))
        self.assertEqual(end, datetime(2026, 12, 14, 18, 30, tzinfo=UTC))
        for index in range(9):
            booking = start + timedelta(hours=3, minutes=index * 15)
            Reservation.objects.create(customer=self.customer, facility=self.pitch, reference="SS-" + uuid4().hex,
                starts_at=booking, ends_at=booking+timedelta(minutes=10), cancel_until=booking-timedelta(hours=2), confirmation={})
        with patch("accounts.dashboard.timezone.now", return_value=now):
            view = request(self.reception)
            self.assertEqual(metrics(view)["Today's confirmed reservations"], 9)
            self.assertEqual(len(rows(view, "Today's facility arrivals")), 6)
        self.assertEqual(rows(request(self.new_customer), "Facility reservations"), [])


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class FinancialDashboardTests(PaymentSetup, TestCase):
    def setUp(self):
        self.create_synthetic_records()

    def test_sales_admin_and_platform_maker_checker(self):
        order = self.order()
        payment, _ = self.record(order, self.reviewer, staff=True, method="cash")
        sales = metrics(request(self.seller))
        self.assertEqual(sales["Recorded payment claims"], 1)
        self.assertEqual(sales["Verified conversions"], 0)
        self.assertNotIn("Submitted claims from another recorder", sales)
        self.assertEqual(request(self.seller, role="admin").status_code, 403)
        self.assertEqual(request(self.remote, venue=self.venue.slug).status_code, 404)
        self.assertEqual(metrics(request(self.reviewer))["Submitted claims from another recorder"], 0)
        self.assertEqual(metrics(request(self.other_reviewer))["Submitted claims from another recorder"], 1)
        self.assertEqual(rows(request(self.owner), "Membership orders awaiting payment")[0]["path"],
                         "/account/orders/" + order.reference)
        self.assertFalse(rows(request(self.stranger), "Membership orders awaiting payment"))
        self.assertEqual(metrics(request(self.operator, role="platform"))["Venues"], 2)
        self.assertTrue(rows(request(self.operator, role="platform", staff="1"), "Active venue role grants"))
        self.assertEqual(request(self.seller, role="platform", staff="1").status_code, 403)
        self.assertEqual(metrics(request(self.operator, role="platform", venue=self.venue.slug))["Recorded payment claims"], 1)
        self.deny("independent_reviewer_required", self.verify, payment, self.reviewer)
        self.deny("order_not_found", self.verify, payment, self.seller)
        self.verify(payment, self.other_reviewer)
        self.assertEqual(metrics(request(self.seller))["Recorded payment claims"], 0)
        self.assertEqual(metrics(request(self.operator, role="platform"))["Submitted claims from another recorder"], 0)
