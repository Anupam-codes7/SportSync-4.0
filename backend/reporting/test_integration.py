import csv
from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from accounts.test_dashboard import metrics as dashboard_metrics, request as dashboard
from athlete_progress.models import Award
from coaching.attendance import Method, correct, finalize, write_decision
from coaching.enrolment_service import admit
from coaching.scheduling import terminate_session
from coaching.test_attendance import client_for
from commerce.models import AdjustmentDocument, FinancialCaseEvent, MembershipInvoice, MembershipPayment, PaymentReceipt, ReconciliationCase
from commerce.refunds import reconcile
from commerce.service import create_lead, create_staff_assisted_order
from commerce import test_payments
from commerce.test_refunds import RefundSetup
from equipment.service import clear_maintenance, issue_equipment, open_maintenance, return_equipment
from equipment.tests import reserve, setup_equipment
from memberships.models import AthletePass, Subscription
from reporting.tests import read, values
from reporting.service import context
from reservations.service import create_reservation
from sports_events.service import check_in, manage_event
from sports_events.tests import add, make


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class OperationsReconciliationTests(TestCase):
    def test_committed_actions_agree_across_customer_dashboard_and_reports(self):
        setup_equipment(self)
        first = self.customer
        venue = self.first
        now = timezone.now()
        create_reservation(first, venue.slug, self.backup.slug, self.start + timedelta(days=2), "release-reservation")
        enrolment = admit(first, self.session.pk, first.pk, "enrol", "release-enrolment")[0]
        event = make(self, starts_at=self.start + timedelta(days=1), ends_at=self.start + timedelta(days=1, hours=1))
        event_entry = add(first, event)
        loan, _ = reserve(self, quantity=2)
        initial = dashboard(first).json()
        panels = {panel["title"]: panel["rows"] for panel in initial["panels"]}
        for name in ("Facility reservations", "Training commitments", "Equipment due and reserved", "Event registrations"):
            self.assertEqual(len(panels[name]), 1, name)
        self.assertEqual(values(read(self.admin, "events"))["Verified event participation"]["value"], 0)
        self.assertEqual(dashboard_metrics(dashboard(self.reception))["Equipment loans awaiting issue"], 1)

        issue_equipment(self.reception, rental_id=loan.pk)
        return_equipment(self.reception, rental_id=loan.pk, returned_quantity=1, damaged_quantity=1, expected_returned=0)
        hold, _ = open_maintenance(self.admin, stock_id=self.bulk.pk, quantity=1, from_damaged=True,
                                   reported_condition="damaged", reason="Release rehearsal inspection.")
        equipment = values(read(self.admin, "equipment"))
        self.assertEqual(equipment["Partial-return actions"]["value"], 1)
        self.assertEqual(equipment["Bulk units issued and outstanding"]["value"], 1)
        self.assertEqual(equipment["Bulk units damaged or held"]["value"], 1)
        clear_maintenance(self.admin, case_id=hold.pk, clearance_condition="good", clearance_notes="Passed inspection.")
        return_equipment(self.reception, rental_id=loan.pk, returned_quantity=1, expected_returned=1)
        self.assertEqual(dashboard_metrics(dashboard(self.reception))["Equipment loans awaiting return"], 0)
        self.assertEqual(values(read(self.admin, "equipment"))["Equipment loans fully returned"]["value"], 1)

        # Use a completed historical session in this isolated transaction.
        self.session.starts_at = now - timedelta(hours=2)
        self.session.ends_at = now - timedelta(hours=1)
        self.session.save(update_fields=["starts_at", "ends_at"])
        write_decision(enrolment, "present", Method.ROSTER, self.other, checked_at=self.session.starts_at)
        terminate_session(self.session, self.admin, "complete")
        from django.core.management import call_command
        call_command("seed_achievements", stdout=StringIO())
        with self.captureOnCommitCallbacks(execute=True):
            finalize(self.admin, self.session.pk, "", "", timezone.now().timestamp() + 60)
        award = Award.objects.get(customer=first, achievement__slug="first-move")
        original = award.earned_at
        for revision, decision in ((1, "absent"), (2, "present")):
            with self.captureOnCommitCallbacks(execute=True):
                correct(self.admin, self.session.pk, enrolment.reference, decision, "Release rehearsal result.",
                        revision, timezone.now().timestamp() + 60, amend_finalized=True)
            self.assertEqual(dashboard_metrics(dashboard(first))["Finalized sessions attended"], int(decision == "present"))
        award.refresh_from_db()
        self.assertEqual(award.earned_at, original)
        self.assertEqual(list(award.history.values_list("kind", flat=True)), ["earned", "invalidated", "requalified"])
        self.assertEqual(values(read(self.admin, "training"))["Completed sessions"]["value"], 1)
        self.assertEqual(values(read(self.admin, "attendance"))["Attendance rate"]["value"], 10000)

        with patch("sports_events.service.timezone.now", return_value=event.starts_at):
            check_in(self.reception, event_entry)
        with patch("sports_events.service.timezone.now", return_value=event.ends_at):
            manage_event(self.admin, event.pk, "complete", event.revision)
        local_day = event.starts_at.astimezone(ZoneInfo(venue.time_zone)).date().isoformat()
        params = {"period": "custom", "from": local_day, "to": local_day, "venue": venue.slug}
        with patch("reporting.urls.context", side_effect=lambda user, query: context(user, query, now=event.ends_at + timedelta(days=1))):
            event_report = values(read(self.admin, "events", **params))
        self.assertEqual(event_report["Verified event participation"]["value"], 1)
        progress = client_for(first).get("/api/v1/progress/me/").json()
        self.assertEqual(progress["statistics"]["attended"], 1)
        self.assertEqual(progress["events"][0]["event__reference"], str(event.reference))
        self.assertEqual(client_for(self.second_customer).get("/api/v1/progress/me/").json()["events"], [])


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class FinancialReconciliationTests(RefundSetup, TestCase):
    def test_sales_dashboard_financial_reports_and_csv_reconcile_one_conversion_and_return(self):
        self.setup_refunds()
        lead = create_lead(actor_id=self.seller.pk, venue_slug=self.venue.slug, customer_id=self.owner.pk)
        order, _ = create_staff_assisted_order(actor_id=self.seller.pk, customer_id=self.owner.pk,
            venue_slug=self.venue.slug, plan_slug=self.plan.slug, interval="monthly", lead_reference=lead.reference)
        payment, _ = self.record(order, self.maker, staff=True, method="cash")
        self.assertEqual(Subscription.objects.filter(customer=self.owner).count(), 0)
        self.assertEqual(dashboard_metrics(dashboard(self.seller))["Recorded payment claims"], 1)
        self.assertEqual(values(read(self.reviewer, "financial"))["Verified membership collections"]["value"], "0")
        self.verify(payment)
        invoice = MembershipInvoice.objects.get(payment=payment)
        receipt = PaymentReceipt.objects.get(invoice=invoice)
        original = invoice.snapshot.copy()
        self.assertEqual(AthletePass.objects.get(subscription=invoice.subscription).effective_status(), "active")
        self.assertEqual(dashboard_metrics(dashboard(self.seller))["Verified conversions"], 1)
        self.assertEqual(values(read(self.seller, "sales"))["Lead cohort conversion"]["value"], 10000)
        self.assertEqual(values(read(self.reviewer, "memberships"))["Membership activations"]["value"], 1)
        self.assertEqual(values(read(self.reviewer, "overview"))["Verified membership collections"]["value"], str(payment.amount_minor))
        case = self.approve(self.request(payment))
        self.assertEqual(values(read(self.reviewer, "financial"))["Net verified collections"]["value"], str(payment.amount_minor))
        evidence = self.outbound(case, method="cash")
        self.review(case, evidence)
        self.act(case, "finalize")
        self.act(case, "finalize")
        totals = values(read(self.reviewer, "financial"))
        self.assertEqual(totals["Verified allocated refunds"]["value"], str(payment.amount_minor))
        self.assertEqual(totals["Net verified collections"]["value"], "0")
        self.assertEqual(dashboard_metrics(dashboard(self.owner))["Active athlete passes"], 0)
        self.assertEqual(AdjustmentDocument.objects.count(), 1)
        invoice.refresh_from_db()
        self.assertEqual(invoice.snapshot, original)
        self.assertEqual(PaymentReceipt.objects.get(invoice=invoice).pk, receipt.pk)
        exported = client_for(self.reviewer).get("/api/v1/analytics/export/", {"report": "financial", "venue": self.venue.slug})
        self.assertEqual(exported.status_code, 200)
        csv_text = exported.content.decode("utf-8-sig")
        self.assertNotIn(self.owner.email, csv_text)
        self.assertNotIn(evidence.reference, csv_text)
        rows = {r[0]: r for r in csv.reader(StringIO(csv_text)) if r}
        self.assertEqual(rows["Net verified collections"][1:3], [totals["Net verified collections"]["value"], "inr_minor"])
        self.assertEqual(rows["Verified allocated refunds"][1:3], [str(payment.amount_minor), "inr_minor"])


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class ReconciliationRaceRegression(RefundSetup, TransactionTestCase):
    race = test_payments.MySQLPaymentRaces.race

    def test_competing_duplicate_case_resolutions_record_one_outcome(self):
        self.setup_refunds()
        first, second = self.order(), self.order(self.stranger)
        self.record(first, external="RELEASE-DUPLICATE-56611")
        self.deny("transaction_reference_reserved", self.record, second, self.stranger,
                  method="bank_transfer", external="release duplicate.56611")
        case = ReconciliationCase.objects.get(order=second)
        def review(actor, reference):
            return reconcile(reference=case.reference, action="confirm_duplicate", proof_reference=reference,
                             confirmed=True, **self.proof(actor)).outcome
        self.assertCountEqual(self.race(lambda: review(self.reviewer, "RECON-FIRST-56611"),
                                        lambda: review(self.other_reviewer, "RECON-SECOND-56611")),
                              ["duplicate_claim", "reconciliation_already_resolved"])
        self.assertEqual(FinancialCaseEvent.objects.filter(reconciliation=case, action="reconciliation_confirm_duplicate").count(), 1)
        self.assertEqual(MembershipPayment.objects.count(), 1)
        self.assertEqual(Subscription.objects.count(), 0)
