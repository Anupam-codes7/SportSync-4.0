from datetime import UTC, datetime, timedelta
from io import StringIO
from unittest.mock import patch
from uuid import uuid4
import csv

from django.db import connection
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from athlete_progress.service import attendance as progress_attendance
from coaching.models import AttendanceFinalization, TrainingAttendance
from coaching.test_attendance import client_for
from commerce.test_refunds import RefundSetup
from commerce.service import cancel_order
from equipment.service import issue_equipment
from equipment.tests import reserve, setup_equipment
from memberships.models import Subscription
from reservations.models import Reservation
from sports_events.models import Event, EventAudit, Registration

from .service import context
from .urls import csv_response, safe_cell

BASE = "/api/v1/analytics/"


def read(user, report="", **parameters):
    return client_for(user).get(BASE, {"report": report, **parameters})


def values(response):
    assert response.status_code == 200, response.content
    return {row["label"]: row for row in response.json()["metrics"]}


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class OperationalReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_equipment(cls)

    def test_roles_mixed_venues_and_export_permissions(self):
        VenueRoleAssignment.objects.create(user=self.other, venue=self.second, role="sales_executive", granted_by=self.admin)
        self.assertEqual(Client().get(BASE).status_code, 401)
        self.assertEqual(read(self.customer).status_code, 403)
        self.assertEqual(read(self.reception).status_code, 403)
        self.assertEqual(read(self.other, "financial", role="coach").status_code, 403)
        self.assertEqual(read(self.other, "sales", role="sales_executive", venue="second").status_code, 200)
        self.assertEqual(read(self.other, "sales", role="sales_executive", venue="first").status_code, 404)
        self.assertEqual(read(self.admin, "financial", role="admin", venue="second").status_code, 404)
        self.assertEqual(client_for(self.other).get(BASE + "export/", {"report": "financial", "role": "coach"}).status_code, 403)
        self.assertEqual(client_for(self.admin).get(BASE + "export/", {"venue": "second"}).status_code, 404)

    def test_local_days_boundaries_and_previous(self):
        now = datetime(2026, 11, 13, 23, 0, tzinfo=UTC)
        with patch("reporting.service.timezone.now", return_value=now):
            ctx = context(self.admin, {"period": "7", "venue": "first"})
        self.assertEqual(str(ctx.first), "2026-11-08")
        self.assertEqual(str(ctx.last), "2026-11-14")
        self.assertEqual(ctx.midnight(ctx.last), datetime(2026, 11, 13, 18, 30, tzinfo=UTC))
        for start in (ctx.midnight(ctx.first), ctx.midnight(ctx.first) - timedelta(hours=1)):
            Reservation.objects.create(customer=self.customer, facility=self.backup, reference="SS-" + uuid4().hex,
                                       starts_at=start, ends_at=start + timedelta(hours=1),
                                       cancel_until=start - timedelta(hours=2), confirmation={})
        response = read(self.admin, "facilities", period="custom", **{"from": str(ctx.first), "to": str(ctx.last)})
        totals = values(response)
        self.assertEqual(totals["Confirmed facility bookings"]["value"], 1)
        self.assertEqual(totals["Confirmed facility bookings"]["previous"], 1)
        self.assertEqual(totals["Reserved facility time"]["value"], 3600)
        self.assertEqual(totals["Reserved facility time"]["previous"], 3600)
        self.assertEqual(response.json()["series"][0]["points"], [["2026-11-08", 1]])
        self.assertEqual(read(self.admin, "facilities", period="custom", **{"from": "2020-01-01", "to": "2026-12-01"}).status_code, 400)

    def test_attendance_and_training_use_finalization_and_assignment(self):
        from coaching.enrolment_state import Seat, transition
        from coaching.models import TrainingEnrolment
        self.session.starts_at = timezone.now() - timedelta(hours=2)
        self.session.ends_at = timezone.now() - timedelta(hours=1)
        self.session.status = "completed"
        self.session.completed_at = timezone.now()
        self.session.save()
        for member, status in ((self.customer, "present"), (self.second_customer, "late"), (self.third_customer, "absent"),
                               (self.new_customer, "excused")):
            row = transition(TrainingEnrolment(session=self.session, customer=member), Seat.CONFIRMED, self.admin)
            TrainingAttendance.objects.create(enrolment=row, status=status, method="roster", recorded_by=self.admin)
        empty = values(read(self.other, "attendance", role="coach"))
        self.assertIsNone(empty["Attendance rate"]["value"])
        self.assertEqual(empty["Finalized training participation"]["value"], 0)
        AttendanceFinalization.objects.create(session=self.session, actor=self.admin)
        totals = values(read(self.other, "attendance", role="coach"))
        self.assertEqual(totals["Finalized training participation"]["value"], 2)
        self.assertEqual(totals["Attendance rate"]["value"], 6667)
        self.assertEqual(totals["On-time share"]["value"], 5000)
        self.assertEqual(progress_attendance(self.customer.pk).count(), 1)
        self.assertEqual(values(read(self.trainer, "attendance", role="coach"))["Finalized training participation"]["value"], 0)

    def test_equipment_events_and_query_budget(self):
        loan, _ = reserve(self)
        issue_equipment(self.reception, rental_id=loan.pk)
        equipment = values(read(self.admin, "equipment"))
        self.assertEqual(equipment["Equipment loans initiated"]["value"], 1)
        self.assertEqual(equipment["Equipment loans issued"]["value"], 1)
        self.assertEqual(equipment["Bulk units issued and outstanding"]["value"], 1)
        self.assertEqual(equipment["Unavailable individual assets"]["value"], 0)
        now = timezone.now()
        event = Event.objects.create(facility=self.pitch, sport=self.sport, title="Report session", category="community",
                    capacity=2, starts_at=now-timedelta(hours=3), ends_at=now-timedelta(hours=2),
                    opens_at=now-timedelta(days=2), closes_at=now-timedelta(days=1), time_zone=self.first.time_zone,
                    published_at=now-timedelta(days=2), status="completed")
        Registration.objects.create(event=event, customer=self.customer, status="confirmed",
                                    checked_in_at=event.starts_at, checked_in_by=self.reception)
        Registration.objects.create(event=event, customer=self.second_customer, status="confirmed")
        unfinished = values(read(self.admin, "events"))
        self.assertEqual(unfinished["Verified event participation"]["value"], 0)
        EventAudit.objects.create(event=event, actor=self.admin, kind="complete", revision=1)
        with CaptureQueriesContext(connection) as queries:
            totals = values(read(self.admin, "events", category="community"))
        self.assertEqual(totals["Verified event participation"]["value"], 1)
        self.assertEqual(totals["Completed-event participation rate"]["value"], 5000)
        self.assertLessEqual(len(queries), 45)
        self.assertEqual(event.registrations.count(), 2)

    def test_csv_formula_protection_and_limits(self):
        self.backup.name = " =1+2"
        self.backup.save(update_fields=["name"])
        now = timezone.now()
        Reservation.objects.create(customer=self.customer, facility=self.backup, reference="SS-" + uuid4().hex,
            starts_at=now-timedelta(hours=2), ends_at=now-timedelta(hours=1), cancel_until=now-timedelta(hours=4), confirmation={})
        response = client_for(self.admin).get(BASE + "export/", {"report": "facilities"})
        self.assertEqual(response.status_code, 200, response.content)
        output = list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))
        self.assertIn(["' =1+2", "1"], output)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(safe_cell("\tplain"), "'\tplain")
        from .service import Report
        ctx = context(self.admin, {"report": "facilities"})
        report = Report(ctx)
        report.tables.append({"label": "Overflow", "unit": "count", "rows": [["Row", 0]] * 3000})
        self.assertEqual(csv_response(ctx, report).status_code, 400)


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class FinancialReportTests(RefundSetup, TestCase):
    def setUp(self):
        self.create_synthetic_records()

    def test_verified_exact_money_orders_and_membership(self):
        order = self.order()
        payment, _ = self.record(order, actor=self.maker, staff=True, method="cash")
        self.assertEqual(values(read(self.reviewer, "financial"))["Verified membership collections"]["value"], "0")
        self.assertEqual(values(read(self.reviewer, "financial"))["Submitted payment claims"]["value"], 1)
        self.verify(payment)
        totals = values(read(self.reviewer, "financial"))
        self.assertEqual(totals["Verified membership collections"]["value"], str(payment.amount_minor))
        self.assertEqual(totals["Net verified collections"]["value"], str(payment.amount_minor))
        self.assertEqual(totals["Verified allocated refunds"]["value"], "0")
        self.assertEqual(values(read(self.reviewer, "memberships"))["Active memberships"]["value"], 1)
        self.assertEqual(values(read(self.seller, "sales"))["Verified paid orders"]["value"], 1)
        self.assertIsNone(values(read(self.seller, "sales"))["Lead cohort conversion"]["value"])
        self.assertEqual(read(self.seller, "financial").status_code, 403)
        self.assertEqual(values(read(self.remote, "financial"))["Verified membership collections"]["value"], "0")
        self.assertEqual(values(read(self.operator, "financial", role="platform"))["Verified membership collections"]["value"], str(payment.amount_minor))
        self.assertEqual(Subscription.objects.filter(customer=self.owner).count(), 1)

    def test_refund_only_reduces_net_after_verification_and_finalization(self):
        _, payment = self.paid()
        case = self.approve(self.request(payment))
        evidence = self.outbound(case)
        self.assertEqual(values(read(self.reviewer, "financial"))["Verified allocated refunds"]["value"], "0")
        self.review(case, evidence)
        pending = values(read(self.reviewer, "financial"))
        self.assertEqual(pending["Verified returns awaiting finalization"]["value"], 1)
        self.assertEqual(pending["Net verified collections"]["value"], str(payment.amount_minor))
        self.act(case, "finalize")
        completed = values(read(self.reviewer, "financial"))
        self.assertEqual(completed["Verified allocated refunds"]["value"], str(payment.amount_minor))
        self.assertEqual(completed["Net verified collections"]["value"], "0")

    def test_unallocated_returns_are_separate_and_exact(self):
        _, allocated = self.paid()
        order = self.order()
        payment, _ = self.record(order, amount_minor=100123)
        cancel_order(order_reference=order.reference, actor_id=self.owner.pk)
        payment, _ = self.verify(payment, received_amount_minor=100123)
        case = self.approve(self.request(payment, reason="terminal_order_payment"))
        self.review(case, self.outbound(case, method="cash"))
        self.act(case, "finalize")
        totals = values(read(self.reviewer, "financial"))
        self.assertEqual(totals["Verified unallocated funds"]["value"], "100123")
        self.assertEqual(totals["Verified returns of unallocated funds"]["value"], "100123")
        self.assertEqual(totals["Net verified collections"]["value"], str(allocated.amount_minor))
