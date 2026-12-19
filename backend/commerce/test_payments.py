import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event
from unittest.mock import patch
from uuid import uuid4

from django.contrib.admin.sites import site
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, connection, connections, models, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from memberships.models import AthletePass, Subscription
from memberships.service import retire_version
from memberships.subscription_service import SubscriptionError, activate_subscription, activate_subscription_in_tx

from .models import FinancialAuditEvent, MembershipInvoice, MembershipLead, MembershipOrder, MembershipPayment, PaymentReceipt, PaymentRequest
from .payments import DEMO_NOTICE, record_payment, reject_payment, verify_payment
from .service import CommerceError, cancel_order, create_customer_order, create_lead, create_staff_assisted_order, expire_overdue_orders
from .tax import create_tax_profile_draft, publish_tax_profile, retire_tax_profile
from .tests import make_published_plan, make_venue, make_verified_user


class PaymentSetup:
    def create_synthetic_records(self):
        self.owner = make_verified_user("buyer@example.test")
        self.stranger = make_verified_user("other@example.test")
        self.operator = make_verified_user("operator@example.test", is_staff=True, is_superuser=True)
        self.venue = make_venue("main-arena")
        self.other_venue = make_venue("remote-arena")
        self.reviewer = self.staff("checker", "admin", self.venue)
        self.other_reviewer = self.staff("second-checker", "admin", self.venue)
        self.remote = self.staff("remote", "admin", self.other_venue)
        self.maker = self.staff("maker", "receptionist", self.venue)
        self.seller = self.staff("seller", "sales_executive", self.venue)
        self.coach = self.staff("trainer", "coach", self.venue)
        self.profile = create_tax_profile_draft(name="Synthetic profile", tax_treatment="taxable", total_tax_bps=500,
                                                components_spec=[{"code": "DEMO", "label": "Demo tax", "bps": 500}],
                                                is_synthetic=True)
        publish_tax_profile(self.profile.pk, self.operator)
        self.plan, self.version = make_published_plan("synthetic-silver", actor=self.operator)

    def staff(self, name, role, venue):
        account = make_verified_user(f"{name}@example.test")
        VenueRoleAssignment.objects.create(user=account, venue=venue, role=role, granted_by=self.operator)
        return account

    def order(self, owner=None, *, venue=True):
        return create_customer_order(customer_id=(owner or self.owner).pk, plan_slug=self.plan.slug,
                                     interval="monthly", venue_slug=self.venue.slug if venue else "")[0]

    def proof(self, actor, *, key=None):
        return dict(actor_id=actor.pk, session_version=actor.session_version, fresh_until=time.time() + 90,
                    idempotency_key=key or uuid4().hex)

    def record(self, order, actor=None, *, method="offline_upi", external=None, staff=False, **overrides):
        arguments = self.proof(actor or self.owner) | dict(
            order_reference=order.reference, staff=staff, method=method, amount_minor=order.total_amount_minor,
            external_reference=external if external is not None else ("" if method == "cash" else "UTR-" + uuid4().hex),
        )
        return record_payment(**(arguments | overrides))

    def verify(self, payment, actor=None, **overrides):
        arguments = self.proof(actor or self.reviewer) | dict(
            payment_reference=payment.reference, received_amount_minor=payment.amount_minor,
            received_at=payment.order.created_at, evidence_reference="RECON-" + uuid4().hex,
        )
        return verify_payment(**(arguments | overrides))

    def deny(self, expected, callback, *args, **kwargs):
        with self.assertRaises(CommerceError) as failure:
            callback(*args, **kwargs)
        self.assertEqual(failure.exception.code, expected)


@override_settings(IDENTITY_LOCAL_ENABLED=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PaymentTests(PaymentSetup, TestCase):
    def setUp(self):
        self.create_synthetic_records()

    def test_duplicate_submissions_and_cross_method_cross_venue_reference(self):
        order = self.order()
        key = "retry-claim-001"
        payment, replay = self.record(order, external="utr-AB 123.xY", idempotency_key=key)
        self.assertFalse(replay)
        second, replay = self.record(order, external="UTRAB123XY", idempotency_key=key)
        self.assertTrue(replay)
        self.assertEqual(payment.pk, second.pk)
        self.deny("idempotency_conflict", self.record, order, external="UTRAB123ZZ", idempotency_key=key)
        other = self.order(self.stranger, venue=False)
        self.deny("transaction_reference_reserved", self.record, other, self.stranger,
                  external="UTRab123XY", method="bank_transfer")
        self.deny("invalid_payment_method", self.record, order, method="cash")
        self.assertEqual(MembershipPayment.objects.count(), 1)
        self.assertEqual(FinancialAuditEvent.objects.count(), 1)

    def test_verified_payment_uses_frozen_price_converts_lead_and_issues_documents(self):
        lead = create_lead(actor_id=self.seller.pk, venue_slug=self.venue.slug, customer_id=self.owner.pk)
        order, _ = create_staff_assisted_order(actor_id=self.seller.pk, customer_id=self.owner.pk,
                                               venue_slug=self.venue.slug, plan_slug=self.plan.slug,
                                               interval="annual", lead_reference=lead.reference)
        retire_version(self.version.pk, self.operator)
        retire_tax_profile(self.profile.pk, self.operator)
        payment, _ = self.record(order, self.maker, staff=True, method="external_card_terminal", external="TERMINAL-47701")
        proof = {"idempotency_key": "verify-test-proof", "evidence_reference": "RECON-47701"}
        result, replay = self.verify(payment, **proof)
        self.assertFalse(replay)
        self.assertEqual(result.status, "verified")
        order.refresh_from_db()
        lead.refresh_from_db()
        self.assertEqual(order.status, "paid")
        self.assertEqual(order.paid_at, result.reviewed_at)
        self.assertEqual(lead.status, MembershipLead.Status.CONVERTED)
        subscription = Subscription.objects.get()
        self.assertEqual((subscription.plan_version_id, subscription.order_reference, subscription.agreed_amount_minor),
                         (self.version.pk, order.reference, 999900))
        self.assertEqual(subscription.terms_snapshot["taxSnapshot"], order.tax_snapshot)
        self.assertEqual(AthletePass.objects.get().subscription_id, subscription.pk)
        invoice = MembershipInvoice.objects.get()
        self.assertEqual(PaymentReceipt.objects.get().invoice_id, invoice.pk)
        self.assertEqual(invoice.snapshot["notice"], DEMO_NOTICE)
        self.assertEqual(invoice.snapshot["baseAmountMinor"] + invoice.snapshot["taxAmountMinor"], 999900)
        self.assertEqual(invoice.snapshot["totalPaidMinor"], 999900)
        self.assertEqual(invoice.snapshot["maskedExternalReference"], "••••7701")
        self.assertEqual(invoice.snapshot["plan"]["version"], 1)
        self.assertTrue(self.verify(payment, **proof)[1])
        self.deny("payment_already_reviewed", self.verify, payment)
        self.deny("order_not_pending", cancel_order, order_reference=order.reference, actor_id=self.owner.pk)
        self.assertEqual(list(payment.audit_events.order_by("pk").values_list("action", "previous_state", "resulting_state")),
                         [("payment_recorded", "", "submitted"), ("payment_verified", "submitted", "verified")])

    def test_maker_checker_scope_freshness_and_revocation(self):
        order = self.order()
        payment, _ = self.record(order, self.reviewer, staff=True, method="cash")
        self.deny("independent_reviewer_required", self.verify, payment)
        for actor in (self.remote, self.maker, self.seller, self.coach, self.stranger):
            self.deny("order_not_found", self.verify, payment, actor)
        self.deny("fresh_authentication_required", self.verify, payment, self.other_reviewer, fresh_until=time.time())
        self.deny("fresh_authentication_required", self.verify, payment, self.other_reviewer, session_version=99)
        VenueRoleAssignment.objects.filter(user=self.other_reviewer).update(revoked_at=timezone.now(), revoked_by=self.operator)
        self.deny("order_not_found", self.verify, payment, self.other_reviewer)
        self.deny("order_not_found", self.record, order, self.coach, staff=True)
        self.deny("order_not_found", self.record, order, self.stranger)
        independent, _ = self.record(order, self.operator, staff=True, method="cash")
        self.deny("independent_reviewer_required", self.verify, independent, self.operator)
        own_order = self.order(self.stranger)
        own_payment, _ = self.record(own_order, self.maker, staff=True, method="cash")
        VenueRoleAssignment.objects.create(user=self.stranger, venue=self.venue, role="admin", granted_by=self.operator)
        self.deny("independent_reviewer_required", self.verify, own_payment, self.stranger)

    def test_invalid_claim_releases_reference_but_confirmed_funds_keep_it(self):
        order = self.order()
        payment, _ = self.record(order, external="BANK-123455")
        args = self.proof(self.reviewer) | dict(payment_reference=payment.reference, reason="incorrect_reference")
        self.deny("invalid_rejection", reject_payment, **args, confirmed_invalid=False)
        rejected, _ = reject_payment(**args, confirmed_invalid=True)
        self.assertEqual(rejected.status, "rejected")
        self.assertTrue(reject_payment(**args, confirmed_invalid=True)[1])
        corrected, _ = self.record(order, external="BANK123455", method="bank_transfer")
        reviewed, _ = self.verify(corrected, received_amount_minor=99901, evidence_reference="RECON-123455")
        self.assertEqual((reviewed.status, reviewed.outcome_reason, reviewed.received_amount_minor),
                         ("unreconciled", "amount_mismatch", 99901))
        self.assertEqual(MembershipOrder.objects.get().status, "pending_payment")
        self.deny("transaction_reference_reserved", self.record, order, external="Bank-123455")
        self.deny("payment_already_reviewed", reject_payment, **(args | self.proof(self.reviewer)
                  | {"payment_reference": corrected.reference}), confirmed_invalid=True)
        second, _ = self.record(order)
        self.deny("evidence_reference_reserved", self.verify, second, evidence_reference="recon123455")
        self.assertFalse(MembershipInvoice.objects.exists())

    def test_cancelled_and_expired_orders_retain_received_evidence_without_activation(self):
        cancelled = self.order()
        payment, _ = self.record(cancelled)
        cancel_order(order_reference=cancelled.reference, actor_id=self.owner.pk)
        result, _ = self.verify(payment)
        self.assertEqual((result.status, result.outcome_reason), ("unreconciled", "order_cancelled"))
        boundary = timezone.now()
        with patch("commerce.service.timezone.now", return_value=boundary - timedelta(hours=24)):
            expired = self.order()
        with patch("commerce.payments.timezone.now", return_value=boundary):
            late, _ = self.record(expired, self.seller, staff=True, method="bank_transfer")
            reviewed, _ = self.verify(late, received_at=boundary - timedelta(hours=1))
        expired.refresh_from_db()
        self.assertEqual((reviewed.status, reviewed.outcome_reason, expired.status),
                         ("unreconciled", "order_expired", "expired"))
        self.assertEqual(reviewed.received_at, boundary - timedelta(hours=1))
        self.assertFalse(Subscription.objects.exists())

    def test_scope_duplicate_subscription_and_paid_order_reference_guards(self):
        first, second = self.order(), self.order()
        p1, _ = self.record(first)
        p2, _ = self.record(second)
        self.verify(p1)
        reviewed, _ = self.verify(p2)
        self.assertEqual((reviewed.status, reviewed.outcome_reason), ("unreconciled", "activation_rolled_back"))
        self.assertEqual(Subscription.objects.count(), 1)
        self.assertEqual(PaymentReceipt.objects.count(), 1)
        self.assertEqual(MembershipInvoice.objects.count(), 1)
        with self.assertRaises(SubscriptionError) as no_authority:
            activate_subscription(customer_id=self.stranger.pk, plan_version_id=self.version.pk, interval="annual",
                                  provenance=Subscription.Provenance.VERIFIED_ORDER, order_reference=first.reference)
        self.assertEqual(no_authority.exception.code, "verified_payment_required")
        sub = Subscription.objects.get()
        sub.pk, sub.reference = None, "SUB-DUPLICATE-FOR-TEST"
        with self.assertRaises(IntegrityError), transaction.atomic():
            sub.save(force_insert=True)

    def test_rollback_of_pass_or_document_failure_retains_only_financial_exception(self):
        for path, expected_step in (("issue_athlete_pass_in_tx", "pass"), ("_issue_documents", "document")):
            with self.subTest(step=expected_step):
                order = self.order()
                payment, _ = self.record(order)
                with patch("commerce.payments." + path, side_effect=ValidationError("Synthetic failure")):
                    result, _ = self.verify(payment)
                order.refresh_from_db()
                self.assertEqual((order.status, order.paid_at), ("pending_payment", None))
                self.assertEqual((result.status, result.outcome_reason), ("unreconciled", "activation_rolled_back"))
                self.assertEqual(list(payment.audit_events.order_by("pk").values_list("action", flat=True)),
                                 ["payment_recorded", "funds_unreconciled"])
                self.assertFalse(Subscription.objects.exists())
                self.assertFalse(AthletePass.objects.exists())
                self.assertFalse(MembershipInvoice.objects.exists())
                self.assertFalse(PaymentReceipt.objects.exists())

    def test_orm_audit_protection_and_db_constraint_backstops(self):
        order = self.order()
        payment, _ = self.record(order)
        self.verify(payment)
        for model in (MembershipPayment, PaymentRequest, MembershipInvoice, PaymentReceipt, FinancialAuditEvent):
            instance = model.objects.first()
            with self.subTest(model=model.__name__):
                if model is MembershipPayment:
                    payment_admin = site.get_model_admin(model)
                    self.assertFalse(payment_admin.has_add_permission(None))
                    self.assertFalse(payment_admin.has_change_permission(None, instance))
                    self.assertFalse(payment_admin.has_delete_permission(None, instance))
                    self.assertNotIn("external_digest", payment_admin.fields)
                    self.assertNotIn("evidence_digest", payment_admin.fields)
                else:
                    self.assertFalse(site.is_registered(model))
                for operation in (lambda: instance.save(), lambda: instance.save_base(raw=True),
                                  lambda: instance.delete(), lambda: model.objects.all().delete(),
                                  lambda: model.objects.bulk_create([instance]), lambda: model.objects.bulk_update([instance], ["id"]),
                                  lambda: model._base_manager.filter(pk=instance.pk).update(pk=instance.pk)):
                    with self.assertRaises(ValidationError):
                        operation()
        order.refresh_from_db()
        order.paid_at = None
        with self.assertRaises(ValidationError):
            order.save()
        with self.assertRaises(IntegrityError), transaction.atomic():
            models.Model.save(order, update_fields=["paid_at"])
        duplicate = MembershipInvoice.objects.get()
        duplicate.pk, duplicate.reference = None, "INV-DUPLICATE-FOR-TEST"
        with self.assertRaises(IntegrityError), transaction.atomic():
            models.Model.save_base(duplicate, force_insert=True)
        duplicate = PaymentReceipt.objects.get()
        duplicate.pk, duplicate.reference = None, "RCP-DUPLICATE-FOR-TEST"
        with self.assertRaises(IntegrityError), transaction.atomic():
            models.Model.save_base(duplicate, force_insert=True)

    def test_global_order_requires_platform_authority_and_real_money_gates_stay_closed(self):
        order = self.order(venue=False)
        payment, _ = self.record(order)
        self.deny("order_not_found", self.verify, payment)
        with override_settings(IDENTITY_LOCAL_ENABLED=False):
            self.deny("financial_release_closed", self.verify, payment, self.operator)
        self.assertEqual(self.verify(payment, self.operator)[0].status, "verified")

    def test_api_csrf_origin_freshness_data_minimization_and_owner_venue_reads(self):
        order = self.order()
        url = f"/api/v1/orders/{order.reference}/payments/"
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        csrf = client.get("/api/v1/auth/session/").json()["csrfToken"]
        body = {"method": "offline_upi", "amountMinor": 99900, "externalReference": "SYNTH-TEST-928463"}
        headers = {"HTTP_X_CSRFTOKEN": csrf, "HTTP_IDEMPOTENCY_KEY": "api-replay-001"}
        def post(payload=body, path=url, **extra):
            return client.post(path, payload, content_type="application/json", **extra)
        self.assertEqual(post().json()["code"], "csrf_failed")
        self.assertEqual(post(**(headers | {"HTTP_ORIGIN": "https://external.example.test"})).json()["code"], "csrf_failed")
        self.assertEqual(post(**headers).json()["code"], "fresh_authentication_required")
        fresh = post({"password": "ValidPassword#2026!"}, "/api/v1/auth/reauthenticate/", **headers)
        self.assertEqual(fresh.status_code, 204)
        self.assertEqual(post(body | {"cardNumber": "forbidden"}, **headers).status_code, 400)
        recorded = post(**headers)
        self.assertEqual(recorded.status_code, 201)
        self.assertIn("no-store", recorded["Cache-Control"])
        self.assertNotIn("SYNTH-TEST", recorded.content.decode())
        self.assertEqual(post(**headers)["Idempotent-Replay"], "true")
        payment = MembershipPayment.objects.get()
        self.verify(payment)
        receipt_url = url.replace("payments/", "receipt/")
        receipt = client.get(receipt_url)
        self.assertEqual(receipt.json()["snapshot"]["notice"], DEMO_NOTICE)
        self.assertNotIn("digest", receipt.content.decode())
        client.force_login(self.stranger)
        self.assertEqual(client.get(url).status_code, 404)
        self.assertEqual(client.get(receipt_url).status_code, 404)
        staff_receipt = receipt_url.replace("/orders/", "/sales/orders/")
        client.force_login(self.remote)
        self.assertEqual(client.get(staff_receipt).status_code, 404)
        self.assertEqual(client.get("/api/v1/sales/payments/").json()["payments"], [])
        client.force_login(self.maker)
        self.assertEqual(client.get(staff_receipt).status_code, 200)
        self.assertEqual(len(client.get("/api/v1/sales/payments/?status=verified&limit=1").json()["payments"]), 1)

    def test_staff_api_records_rejects_and_verifies_with_separate_sessions(self):
        order = self.order()

        def client_and_headers(actor):
            client = Client(enforce_csrf_checks=True)
            client.force_login(actor)
            csrf = client.get("/api/v1/auth/session/").json()["csrfToken"]
            headers = {"HTTP_X_CSRFTOKEN": csrf}
            response = client.post("/api/v1/auth/reauthenticate/", {"password": "ValidPassword#2026!"},
                                   content_type="application/json", **headers)
            self.assertEqual(response.status_code, 204)
            return client, headers

        maker, maker_headers = client_and_headers(self.maker)
        reviewer, reviewer_headers = client_and_headers(self.reviewer)

        def post(client, headers, suffix, body, key):
            return client.post("/api/v1/sales/" + suffix, body, content_type="application/json",
                               HTTP_IDEMPOTENCY_KEY=key, **headers)

        record_path = f"orders/{order.reference}/payments/"
        claim = {"method": "cash", "amountMinor": 99900}
        first = post(maker, maker_headers, record_path, claim, "staff-record-001")
        self.assertEqual(first.status_code, 201)
        reject_path = f"payments/{first.json()['payment']['reference']}/reject/"
        rejection = {"reason": "no_funds_received", "confirmedInvalid": True}
        self.assertEqual(post(maker, maker_headers, reject_path, rejection, "staff-reject-001").status_code, 404)
        rejected = post(reviewer, reviewer_headers, reject_path, rejection, "staff-reject-001")
        self.assertEqual(rejected.json()["payment"]["status"], "rejected")
        second = post(maker, maker_headers, record_path, claim, "staff-record-002")
        verify_path = f"payments/{second.json()['payment']['reference']}/verify/"
        evidence = {"receivedAmountMinor": 99900, "receivedAt": order.created_at.isoformat(),
                    "evidenceReference": "DEMO-TILL-3049"}
        verified = post(reviewer, reviewer_headers, verify_path, evidence, "staff-verify-001")
        self.assertEqual(verified.status_code, 200)
        self.assertEqual(verified.json()["payment"]["maskedEvidenceReference"], "••••3049")
        self.assertEqual(verified.json()["payment"]["status"], "verified")
        self.assertEqual(post(reviewer, reviewer_headers, verify_path, evidence, "staff-verify-001")["Idempotent-Replay"], "true")


@override_settings(IDENTITY_LOCAL_ENABLED=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class MySQLPaymentRaces(PaymentSetup, TransactionTestCase):
    def setUp(self):
        self.create_synthetic_records()

    def race(self, *tasks):
        self.assertEqual(connection.vendor, "mysql")
        gate = Barrier(len(tasks))
        def run(task):
            database = connections["default"]
            try:
                with database.cursor() as cursor:
                    cursor.execute("SELECT CONNECTION_ID(), @@SESSION.innodb_lock_wait_timeout")
                    identity, timeout = cursor.fetchone()
                gate.wait(8)
                try:
                    result = task()
                except CommerceError as failure:
                    result = failure.code
                with database.cursor() as cursor:
                    cursor.execute("SELECT @@SESSION.innodb_lock_wait_timeout")
                    self.assertEqual(cursor.fetchone()[0], timeout)
                return identity, result
            finally:
                database.close()
        with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
            results = list(pool.map(run, tasks, timeout=25))
        self.assertEqual(len({identity for identity, _ in results}), len(tasks))
        return [result for _, result in results]

    def test_independent_verifiers_and_document_uniqueness(self):
        order = self.order()
        payment, _ = self.record(order)
        outcomes = self.race(lambda: self.verify(payment)[0].status,
                             lambda: self.verify(payment, self.other_reviewer)[0].status)
        self.assertCountEqual(outcomes, ["verified", "payment_already_reviewed"])
        self.assertEqual((Subscription.objects.count(), MembershipInvoice.objects.count(), PaymentReceipt.objects.count()), (1, 1, 1))
        print("Payment verification race:", sorted(outcomes))

    def test_cross_method_reference_race_between_different_orders(self):
        a, b = self.order(), self.order(self.stranger)
        outcomes = self.race(lambda: self.record(a, external="RACE UTR-99999")[0].status,
                             lambda: self.record(b, self.stranger, method="bank_transfer", external="raceutr99999")[0].status)
        self.assertCountEqual(outcomes, ["submitted", "transaction_reference_reserved"])
        self.assertEqual(MembershipPayment.objects.count(), 1)
        print("Cross-method reference race:", sorted(outcomes))

    def test_verification_racing_cancellation(self):
        order = self.order()
        payment, _ = self.record(order)
        outcomes = self.race(lambda: self.verify(payment)[0].status,
                             lambda: cancel_order(order_reference=order.reference, actor_id=self.owner.pk)[0].status)
        order.refresh_from_db()
        if order.status == "paid":
            self.assertEqual(outcomes, ["verified", "order_not_pending"])
            self.assertEqual(Subscription.objects.count(), 1)
        else:
            self.assertEqual(outcomes, ["unreconciled", "cancelled"])
            self.assertEqual(order.status, "cancelled")
            self.assertFalse(Subscription.objects.exists())
        print("Verification/cancellation race:", outcomes)

    def test_verification_racing_expiry_at_exact_boundary(self):
        boundary = timezone.now()
        with patch("commerce.service.timezone.now", return_value=boundary - timedelta(hours=24)):
            order = self.order()
        with patch("commerce.payments.timezone.now", return_value=boundary - timedelta(seconds=1)):
            payment, _ = self.record(order, self.maker, staff=True, method="cash")
        with patch("commerce.payments.timezone.now", return_value=boundary):
            outcomes = self.race(lambda: self.verify(payment)[0].status,
                                 lambda: expire_overdue_orders(at=boundary))
        order.refresh_from_db()
        self.assertEqual(outcomes[0], "unreconciled")
        self.assertIn(outcomes[1], (0, 1))
        self.assertEqual(order.status, "expired")
        self.assertFalse(Subscription.objects.exists())
        print("Verification/expiry race:", outcomes)

    def test_internal_activation_requires_transaction(self):
        with self.assertRaises(RuntimeError):
            activate_subscription_in_tx(order_id=1)

    def test_rollback_exception_keeps_reference_against_concurrent_rejection(self):
        order = self.order()
        payment, _ = self.record(order)
        reached_documents = Event()
        rejection_started = Event()

        def fail_documents(*args):
            reached_documents.set()
            if not rejection_started.wait(5):
                self.fail("The independent rejection connection did not reach the race")
            raise ValidationError("Synthetic document failure")

        def reject():
            self.assertTrue(reached_documents.wait(5))
            rejection_started.set()
            return reject_payment(payment_reference=payment.reference, reason="no_funds_received", confirmed_invalid=True,
                                  **self.proof(self.other_reviewer))[0].status

        with patch("commerce.payments._issue_documents", side_effect=fail_documents):
            outcomes = self.race(lambda: self.verify(payment)[0].status, reject)
        self.assertEqual(outcomes, ["unreconciled", "payment_already_reviewed"])
        self.assertEqual(list(payment.audit_events.order_by("pk").values_list("action", flat=True)),
                         ["payment_recorded", "funds_unreconciled"])
        print("Rollback/rejection race:", outcomes)

    def test_verification_retries_a_real_lock_timeout(self):
        order = self.order()
        payment, _ = self.record(order)
        held = Event()
        timed_out = Event()

        def hold_order():
            with transaction.atomic():
                MembershipOrder.objects.select_for_update().get(pk=order.pk)
                held.set()
                self.assertTrue(timed_out.wait(6))
            return "released"

        def review():
            self.assertTrue(held.wait(5))

            def observe(execute, sql, params, many, context):
                try:
                    return execute(sql, params, many, context)
                except OperationalError as error:
                    if error.args[0] == 1205:
                        timed_out.set()
                    raise

            with connection.execute_wrapper(observe):
                return self.verify(payment)[0].status

        outcomes = self.race(hold_order, review)
        self.assertEqual(outcomes, ["released", "verified"])
        self.assertTrue(timed_out.is_set())
        print("Verification recovered after MySQL 1205 and restored the session timeout.")
