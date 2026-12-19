import time
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import connection
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from memberships.models import AthletePass, Subscription
from memberships.subscription_service import activate_subscription, cancel_subscription

from .models import AdjustmentDocument, FinancialCaseEvent, MembershipInvoice, MembershipPayment, PaymentReceipt, ReconciliationCase, RefundEvidence
from .refunds import open_refund, reconcile, refund_action
from .service import cancel_order, create_customer_order
from . import test_payments
from .tests import make_published_plan


class RefundSetup(test_payments.PaymentSetup):
    def setup_refunds(self):
        self.create_synthetic_records()

    def paid(self, owner=None, interval="monthly"):
        customer = owner or self.owner
        order, _ = create_customer_order(customer_id=customer.pk, plan_slug=self.plan.slug,
                                         interval=interval, venue_slug=self.venue.slug)
        payment, _ = self.record(order, customer)
        payment, _ = self.verify(payment)
        return order, payment

    def request(self, payment, *, actor=None, reason="purchase_error", key=None):
        user = actor or self.owner
        return open_refund(order_reference=payment.order.reference, payment_reference=payment.reference, reason=reason,
                           support_reference="CASE-SUPPORT-1234", staff=user.pk != self.owner.pk, **self.proof(user, key=key))

    def act(self, case, action, actor=None, data=None, key=None, **overrides):
        user = actor or self.reviewer
        arguments = self.proof(user, key=key) | overrides
        return refund_action(reference=case.reference, action=action, data=data or {}, staff=user.pk != self.owner.pk, **arguments)

    def approve(self, case, actor=None, key=None):
        type_ = {"purchase_error": "order_correction", "service_not_provided": "service_delivery"}.get(case.reason, "settlement_record")
        return self.act(case, "approve", actor, {"eligibilityReference": "APPROVAL-PROOF-5678", "evidenceType": type_,
                                                "confirmedEligible": True}, key)

    def outbound(self, case, *, method="offline_upi", ref=None, amount=None, actor=None):
        self.act(case, "record", actor or self.maker, {"method": method, "amountMinor": amount if amount is not None else case.approved_amount_minor,
            "returnedAt": timezone.now(), "returnReference": ref or "SYNTH-" + uuid4().hex, "destinationKind": "original_payer",
            "destinationReference": "PAYER-CHECK-0042"})
        return case.evidence.latest("pk")

    def review(self, case, evidence, *, actor=None, key=None, proof=None, destination=True):
        return self.act(case, "verify", actor, {"evidenceReference": evidence.reference, "confirmedReturn": True,
                                                "confirmedDestination": destination, "reviewReference": proof or "REVIEW-" + uuid4().hex}, key)


@override_settings(IDENTITY_LOCAL_ENABLED=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class RefundTests(RefundSetup, TestCase):
    def setUp(self):
        self.setup_refunds()

    def test_full_annual_return_keeps_frozen_tax_and_ends_only_purchased_entitlement(self):
        order, payment = self.paid(interval="annual")
        _, version = make_published_plan("other-venue-membership", actor=self.operator, venue=self.other_venue)
        unrelated, _ = activate_subscription(customer_id=self.owner.pk, plan_version_id=version.pk, interval="monthly",
                                             provenance=Subscription.Provenance.FIXTURE_SEED)
        invoice = MembershipInvoice.objects.get(payment=payment)
        original_snapshot = invoice.snapshot.copy()
        receipt = PaymentReceipt.objects.get(invoice=invoice)
        case = self.request(payment, reason="service_not_provided")
        case = self.approve(case)
        self.assertEqual(case.approved_amount_minor, order.total_amount_minor)
        evidence = self.outbound(case)
        pass_ = AthletePass.objects.get(subscription=invoice.subscription)
        self.assertEqual(pass_.effective_status(), Subscription.Status.ACTIVE)
        self.review(case, evidence)
        self.assertEqual(Subscription.objects.get(pk=invoice.subscription_id).effective_status(), "active")
        self.act(case, "finalize", key="final-annual-001")
        self.act(case, "finalize", key="final-annual-001")
        self.act(case, "finalize")
        pass_.refresh_from_db()
        self.assertEqual(pass_.effective_status(), "cancelled")
        unrelated.refresh_from_db()
        self.assertEqual(unrelated.effective_status(), "active")
        self.assertEqual(AdjustmentDocument.objects.count(), 1)
        adjustment = AdjustmentDocument.objects.get()
        self.assertEqual(adjustment.snapshot["invoiceSnapshot"], original_snapshot)
        invoice.refresh_from_db()
        self.assertEqual(invoice.snapshot, original_snapshot)
        self.assertEqual(PaymentReceipt.objects.get(invoice=invoice).reference, receipt.reference)
        order.refresh_from_db(); payment.refresh_from_db()
        self.assertEqual((order.status, payment.status), ("paid", "verified"))
        self.deny("refund_already_open", self.request, payment)

    def test_approved_reservation_requires_exact_amount_and_retains_confirmed_mismatch(self):
        _, payment = self.paid()
        self.deny("refund_ineligible", self.request, payment, reason="overpayment")
        case = self.request(payment, key="same-refund-intent-001")
        self.assertEqual(case.pk, self.request(payment, key="same-refund-intent-001").pk)
        self.deny("idempotency_conflict", self.request, payment, key="same-refund-intent-001", reason="service_not_provided")
        self.deny("refund_ineligible", self.act, case, "approve", data={"eligibilityReference": "APPROVAL-1234"})
        case = self.approve(case)
        self.act(case, "start", self.maker)
        self.deny("withdrawal_unavailable", self.act, case, "withdraw", self.owner)
        evidence = self.outbound(case, amount=case.approved_amount_minor - 1)
        self.review(case, evidence)
        evidence.refresh_from_db()
        self.assertEqual(evidence.status, "disputed")
        self.assertIsNotNone(evidence.confirmation_digest)
        self.assertTrue(ReconciliationCase.objects.filter(payment=payment, kind="return_exception").exists())
        self.assertEqual(AdjustmentDocument.objects.count(), 0)
        self.deny("withdrawal_unavailable", self.act, case, "withdraw", self.other_reviewer,
                  {"confirmedNoReturn": True, "reviewReference": "NO-RETURN-PROOF"})

    def test_no_return_release_preserves_evidence_and_requires_independent_review(self):
        _, payment = self.paid()
        case = self.approve(self.request(payment))
        self.act(case, "start", self.maker)
        evidence = self.outbound(case)
        self.act(case, "invalidate", data={"evidenceReference": evidence.reference, "reviewReference": "NO-CREDIT-4411", "confirmedNoReturn": True})
        withdrawn = self.act(case, "withdraw", self.other_reviewer, {"confirmedNoReturn": True, "reviewReference": "NO-CREDIT-8241"})
        self.assertEqual(withdrawn.status, "withdrawn")
        self.assertTrue(RefundEvidence.objects.filter(pk=evidence.pk, status="invalid").exists())
        self.assertNotEqual(self.request(payment).pk, case.pk)

    def test_rollback_preserves_verified_return_and_allows_safe_finalization_retry(self):
        _, payment = self.paid()
        case = self.approve(self.request(payment))
        evidence = self.outbound(case)
        self.review(case, evidence)
        with patch("commerce.refunds.terminate_refunded_subscription_in_tx", side_effect=ValidationError("fixture")):
            result = self.act(case, "finalize")
        self.assertIsNone(result.finalized_at)
        self.assertEqual(RefundEvidence.objects.get(pk=evidence.pk).status, "verified")
        self.assertEqual(AdjustmentDocument.objects.count(), 0)
        self.assertEqual(Subscription.objects.get().effective_status(), "active")
        self.assertEqual(FinancialCaseEvent.objects.filter(refund=case, action="finalization_attempt").get().detail["status"], "resolution_pending")
        self.act(case, "finalize")
        self.assertEqual(RefundEvidence.objects.filter(refund=case).count(), 1)
        self.assertEqual(AdjustmentDocument.objects.count(), 1)

    def test_exact_unallocated_return_never_changes_membership_or_terminal_order(self):
        _, paid = self.paid()
        other = self.order()
        payment, _ = self.record(other, amount_minor=100123)
        cancel_order(order_reference=other.reference, actor_id=self.owner.pk)
        payment, _ = self.verify(payment, received_amount_minor=100123)
        self.assertEqual(payment.outcome_reason, "order_cancelled")
        self.deny("refund_ineligible", self.request, payment, reason="purchase_error")
        case = self.approve(self.request(payment, reason="terminal_order_payment"))
        self.assertEqual(case.approved_amount_minor, 100123)
        self.review(case, self.outbound(case, method="cash"))
        self.act(case, "finalize")
        doc = AdjustmentDocument.objects.get()
        self.assertEqual(doc.snapshot["type"], "return_acknowledgment")
        self.assertIsNone(doc.original_invoice_id)
        self.assertNotIn("invoiceSnapshot", doc.snapshot)
        other.refresh_from_db()
        self.assertEqual(other.status, "cancelled")
        self.assertEqual(MembershipInvoice.objects.get(payment=paid).subscription.effective_status(), "active")
        self.assertEqual(ReconciliationCase.objects.get(payment=payment).outcome, "verified_return")

    def test_under_and_overpayments_require_matching_confirmed_source_amount(self):
        for actual, reason, invalid in ((100001, "overpayment", "underpayment"), (99800, "underpayment", "overpayment")):
            order = self.order()
            payment, _ = self.record(order)
            payment, _ = self.verify(payment, received_amount_minor=actual)
            self.deny("refund_ineligible", self.request, payment, reason=invalid)
            case = self.approve(self.request(payment, reason=reason))
            self.assertEqual(case.approved_amount_minor, actual)

    def test_late_received_funds_and_failed_activation_have_distinct_eligibility(self):
        now = timezone.now()
        with patch("commerce.service.timezone.now", return_value=now - timedelta(hours=25)):
            expired = self.order()
        payment, _ = self.record(expired, self.maker, staff=True, method="cash")
        payment, _ = self.verify(payment, received_at=expired.expires_at + timedelta(minutes=1))
        self.assertEqual(payment.outcome_reason, "order_expired")
        self.assertEqual(self.approve(self.request(payment, reason="late_payment")).approved_amount_minor, payment.received_amount_minor)
        order = self.order()
        payment, _ = self.record(order)
        with patch("commerce.payments._issue_documents", side_effect=ValidationError("synthetic rollback")):
            payment, _ = self.verify(payment)
        self.assertEqual(payment.outcome_reason, "activation_rolled_back")
        self.assertEqual(self.approve(self.request(payment, reason="activation_failure")).approved_amount_minor, payment.received_amount_minor)
        self.assertFalse(Subscription.objects.exists())

    def test_destination_dispute_retains_evidence_until_independent_proof_is_confirmed(self):
        _, payment = self.paid()
        case = self.approve(self.request(payment))
        evidence = self.outbound(case)
        self.review(case, evidence, destination=False)
        evidence.refresh_from_db()
        self.assertEqual(evidence.status, "disputed")
        self.deny("verified_return_required", self.act, case, "finalize")
        self.act(case, "resolve_evidence", self.other_reviewer, {"evidenceReference": evidence.reference,
                 "reviewReference": "VERIFIED-DESTINATION-2441", "confirmedReturn": True, "confirmedDestination": True})
        evidence.refresh_from_db()
        self.assertEqual(evidence.status, "verified")
        self.assertEqual(ReconciliationCase.objects.get(evidence=evidence).outcome, "verified_evidence")
        self.act(case, "finalize")
        self.assertEqual(AdjustmentDocument.objects.count(), 1)

    def test_duplicate_claim_without_new_payment_keeps_order_and_requires_independent_confirmation(self):
        first, second = self.order(), self.order(self.stranger)
        self.record(first, external="SYNTH-CLAIM-9988")
        self.deny("transaction_reference_reserved", self.record, second, self.stranger, method="bank_transfer", external="synth claim.9988")
        case = ReconciliationCase.objects.get(order=second)
        self.assertIsNone(case.payment_id)
        self.assertEqual(MembershipPayment.objects.count(), 1)
        self.assertEqual(case.evidence_mask, "••••9988")
        options = {"reference": case.reference, "action": "confirm_duplicate", "proof_reference": "RECON-PROOF-9988"}
        self.deny("reconciliation_evidence_required", reconcile, **options, **self.proof(self.reviewer))
        resolved = reconcile(**options, confirmed=True, **self.proof(self.reviewer))
        self.assertEqual(resolved.outcome, "duplicate_claim")

    def test_cross_method_duplicate_return_does_not_count_twice(self):
        _, paid = self.paid()
        first = self.approve(self.request(paid))
        verified = self.outbound(first, ref="RETURN-339771")
        self.review(first, verified)
        self.act(first, "finalize")
        second_order = self.order()
        payment, _ = self.record(second_order)
        payment, _ = self.verify(payment, received_amount_minor=100123)
        second = self.approve(self.request(payment, reason="overpayment"))
        attempted = self.outbound(second, ref="return339771", method="bank_transfer", amount=verified.amount_minor)
        self.assertIsNone(attempted.reserved_movement)
        self.review(second, attempted)
        attempted.refresh_from_db()
        self.assertEqual(attempted.status, "disputed")
        self.assertEqual(RefundEvidence.objects.filter(status="verified").count(), 1)
        self.assertEqual(AdjustmentDocument.objects.count(), 1)

    def test_scope_fresh_proof_and_superadmin_maker_checker(self):
        _, payment = self.paid()
        self.deny("order_not_found", self.request, payment, actor=self.stranger)
        case = self.request(payment, actor=self.operator)
        self.deny("independent_reviewer_required", self.approve, case, self.operator)
        self.deny("order_not_found", self.approve, case, self.remote)
        self.deny("order_not_found", self.approve, case, self.seller)
        self.deny("fresh_authentication_required", self.act, case, "approve", fresh_until=time.time() - 1)
        case = self.approve(case)
        evidence = self.outbound(case, actor=self.operator)
        self.deny("independent_reviewer_required", self.review, case, evidence, actor=self.operator)
        self.review(case, evidence)
        with self.assertRaises(ValidationError):
            FinancialCaseEvent.objects.filter(refund=case).update(action="changed")

    def test_customer_documents_and_combined_audit_are_scoped(self):
        order, payment = self.paid()
        case = self.approve(self.request(payment))
        self.review(case, self.outbound(case)); self.act(case, "finalize")
        doc = AdjustmentDocument.objects.get()
        customer = f"/api/v1/orders/adjustments/{doc.reference}/"
        staff = f"/api/v1/sales/adjustments/{doc.reference}/"
        audit = f"/api/v1/sales/orders/{order.reference}/audit/"
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        self.assertEqual(client.get(customer).json()["reference"], doc.reference)
        self.assertEqual(client.post(f"/api/v1/orders/{order.reference}/refunds/", {}, content_type="application/json").status_code, 403)
        client.force_login(self.stranger)
        self.assertEqual(client.get(customer).status_code, 404)
        client.force_login(self.remote)
        self.assertEqual(client.get(staff).status_code, 404)
        client.force_login(self.reviewer)
        self.assertEqual(client.get(staff).status_code, 200)
        self.assertEqual(client.get(audit).json()["code"], "fresh_authentication_required")
        session = client.session; session["identity_fresh_until"] = int(time.time()) + 60; session.save()
        response = client.get(audit)
        self.assertEqual(response.status_code, 200)
        self.assertTrue({"payment_verified", "refund_approved", "adjustment_issued"} <= {row["action"] for row in response.json()["events"]})
        self.assertNotIn("Digest", response.content.decode())


@override_settings(IDENTITY_LOCAL_ENABLED=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class RefundRaceTests(RefundSetup, TransactionTestCase):
    race = test_payments.MySQLPaymentRaces.race

    def setUp(self):
        self.setup_refunds()

    def test_competing_approvals_and_verification_each_have_one_winner(self):
        _, payment = self.paid()
        case = self.request(payment)
        self.assertEqual(connection.vendor, "mysql")
        approved = self.race(lambda: self.approve(case).status, lambda: self.approve(case, self.other_reviewer).status)
        self.assertCountEqual(approved, ["approved", "refund_already_decided"])
        case.refresh_from_db()
        evidence = self.outbound(case)
        verified = self.race(lambda: self.review(case, evidence).status, lambda: self.review(case, evidence, actor=self.other_reviewer).status)
        self.assertCountEqual(verified, ["approved", "evidence_already_reviewed"])
        self.assertEqual(RefundEvidence.objects.get().status, "verified")
        self.race(lambda: self.act(case, "finalize", self.reviewer).finalized_at,
                  lambda: self.act(case, "finalize", self.other_reviewer).finalized_at)
        self.assertEqual(AdjustmentDocument.objects.count(), 1)
        print("Independent refund connections: one approval, one verified return and one adjustment.")

    def test_subscription_cancellation_and_finalization_serialize_without_losing_the_return(self):
        _, payment = self.paid()
        invoice = MembershipInvoice.objects.get(payment=payment)
        case = self.approve(self.request(payment))
        self.review(case, self.outbound(case))
        def cancel():
            from memberships.subscription_service import SubscriptionError

            try:
                return cancel_subscription(subscription_reference=invoice.subscription.reference, reason="Synthetic lifecycle race",
                                           actor=self.operator).status
            except SubscriptionError as error:
                return error.code
        outcomes = self.race(lambda: bool(self.act(case, "finalize").finalized_at), cancel)
        self.assertTrue(outcomes[0])
        self.assertIn(outcomes[1], ("cancelled", "invalid_transition"))
        self.assertEqual(AdjustmentDocument.objects.count(), 1)
        self.assertEqual(Subscription.objects.get(pk=invoice.subscription_id).effective_status(), "cancelled")
