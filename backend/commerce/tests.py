import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, close_old_connections, connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from catalogue.models import Venue
from memberships.models import (
    AthletePass,
    MembershipBenefit,
    MembershipPlan,
    MembershipPlanVersion,
    MembershipPrice,
    Subscription,
)
from memberships.service import publish_version, retire_version

from .models import MembershipLead, MembershipOrder, OrderRequest, TaxProfile
from .service import (
    CommerceError,
    cancel_order,
    create_customer_order,
    create_lead,
    create_staff_assisted_order,
    expire_overdue_orders,
)
from .tax import (
    TaxConfigurationError,
    calculate_inclusive_tax,
    create_tax_profile_draft,
    publish_tax_profile,
    retire_tax_profile,
)

User = get_user_model()


def make_verified_user(email, *, is_staff=False, is_superuser=False, first_name="Test", last_name="User"):
    user = User.objects.create_user(
        email=email,
        password="ValidPassword#2026!",
        first_name=first_name,
        last_name=last_name,
        is_staff=is_staff,
        is_superuser=is_superuser,
    )
    user.email_verified_at = timezone.now()
    user.save(update_fields=["email_verified_at"])
    return user


def make_venue(slug, name="Arena Venue", *, is_synthetic=True):
    return Venue.objects.create(
        slug=slug,
        name=name,
        time_zone="Asia/Kolkata",
        is_published=True,
        is_synthetic=is_synthetic,
    )


def make_published_plan(
    slug,
    *,
    venue=None,
    monthly_minor=99900,
    annual_minor=999900,
    is_synthetic=True,
    actor=None,
):
    plan = MembershipPlan(slug=slug)
    plan._state.adding = True
    plan.is_synthetic = is_synthetic
    plan.save()

    version = MembershipPlanVersion.objects.create(
        plan=plan,
        number=1,
        name=f"{slug.title()} Membership",
        tier=slug,
        summary="Test plan summary",
        description="Test plan full description",
        appearance=MembershipPlanVersion.Appearance.VELOCITY,
        venue=venue,
        accepts_new_purchases=True,
    )
    MembershipPrice.objects.create(
        version=version,
        interval=MembershipPrice.Interval.MONTHLY,
        currency="INR",
        amount_minor=monthly_minor,
    )
    MembershipPrice.objects.create(
        version=version,
        interval=MembershipPrice.Interval.ANNUAL,
        currency="INR",
        amount_minor=annual_minor,
    )
    MembershipBenefit.objects.create(
        version=version,
        kind=MembershipBenefit.Kind.ATHLETE_PASS,
        status=MembershipBenefit.Status.DESCRIPTIVE,
        name="Digital Athlete Pass",
        description="Verified venue entry pass",
    )
    if actor is not None:
        publish_version(version.pk, actor)
    return plan, MembershipPlanVersion.objects.get(pk=version.pk)


class TaxProfileAndInclusiveMathTests(TestCase):
    def setUp(self):
        self.superadmin = make_verified_user(
            "superadmin@sportsync.test", is_staff=True, is_superuser=True, first_name="Super", last_name="Admin"
        )
        self.venue = make_venue("mumbai-central", "Mumbai Central Arena", is_synthetic=True)

    def test_inclusive_tax_preserves_published_gross_and_reconciles_components(self):
        profile = create_tax_profile_draft(
            name="Synthetic Split Tax Test",
            tax_treatment=TaxProfile.Treatment.TAXABLE,
            total_tax_bps=1800,
            components_spec=[
                {"code": "COMP_A", "label": "Component A", "bps": 900},
                {"code": "COMP_B", "label": "Component B", "bps": 900},
            ],
            is_synthetic=True,
        )
        publish_tax_profile(profile.pk, self.superadmin)
        profile.refresh_from_db()

        for gross in (99900, 999900, 199900, 1999900, 349900, 3499900, 10001):
            base, tax, total, snapshot = calculate_inclusive_tax(gross, profile, plan_is_synthetic=True)
            self.assertEqual(total, gross)
            self.assertEqual(base + tax, total)
            self.assertEqual(sum(c["amountMinor"] for c in snapshot["components"]), tax)
            self.assertEqual(snapshot["taxLabel"], "Inclusive of all applicable taxes (including GST)")

    def test_zero_tax_treatments_avoid_division_by_zero_and_unknown_is_rejected(self):
        for treatment in (
            TaxProfile.Treatment.EXEMPT,
            TaxProfile.Treatment.ZERO_RATED,
            TaxProfile.Treatment.UNREGISTERED,
        ):
            profile = create_tax_profile_draft(
                name=f"Synthetic {treatment}",
                tax_treatment=treatment,
                total_tax_bps=0,
                components_spec=[],
                is_synthetic=True,
            )
            publish_tax_profile(profile.pk, self.superadmin)
            profile.refresh_from_db()
            base, tax, total, snapshot = calculate_inclusive_tax(99900, profile, plan_is_synthetic=True)
            self.assertEqual((base, tax, total), (99900, 0, 99900))
            self.assertEqual(snapshot["components"], [])
            retire_tax_profile(profile.pk, self.superadmin)

        unknown_profile = create_tax_profile_draft(
            name="Unknown Treatment",
            tax_treatment=TaxProfile.Treatment.UNKNOWN,
            total_tax_bps=0,
            is_synthetic=True,
        )
        with self.assertRaises(ValidationError):
            publish_tax_profile(unknown_profile.pk, self.superadmin)
        unknown_profile.state = TaxProfile.State.PUBLISHED
        with self.assertRaises(TaxConfigurationError) as ctx:
            calculate_inclusive_tax(99900, unknown_profile, plan_is_synthetic=True)
        self.assertEqual(ctx.exception.code, "tax_treatment_unverified")

    def test_live_commercial_gate_blocks_synthetic_and_unverified_tax_profiles(self):
        syn_profile = create_tax_profile_draft(
            name="Synthetic Demo Tax",
            tax_treatment=TaxProfile.Treatment.EXEMPT,
            is_synthetic=True,
        )
        publish_tax_profile(syn_profile.pk, self.superadmin)
        syn_profile.refresh_from_db()

        with self.assertRaises(TaxConfigurationError) as ctx:
            calculate_inclusive_tax(99900, syn_profile, plan_is_synthetic=False)
        self.assertEqual(ctx.exception.code, "tax_profile_not_verified_for_live")
        retire_tax_profile(syn_profile.pk, self.superadmin)

        prod_candidate = create_tax_profile_draft(
            name="Operational Tax Candidate",
            tax_treatment=TaxProfile.Treatment.EXEMPT,
            is_synthetic=False,
            is_verified_for_production=True,
        )
        publish_tax_profile(prod_candidate.pk, self.superadmin)
        prod_candidate.refresh_from_db()

        # Blocked while COMMERCE_LIVE_TAX_ENABLED is False
        with self.assertRaises(TaxConfigurationError) as ctx_disabled:
            calculate_inclusive_tax(99900, prod_candidate, plan_is_synthetic=False)
        self.assertEqual(ctx_disabled.exception.code, "tax_profile_not_verified_for_live")

        with override_settings(COMMERCE_LIVE_TAX_ENABLED=True):
            base, tax, total, _ = calculate_inclusive_tax(99900, prod_candidate, plan_is_synthetic=False)
            self.assertEqual((base, tax, total), (99900, 0, 99900))

    def test_single_published_tax_profile_per_scope_and_immutability_guards(self):
        p1 = create_tax_profile_draft(
            name="Global Tax v1",
            tax_treatment=TaxProfile.Treatment.EXEMPT,
            is_synthetic=True,
        )
        publish_tax_profile(p1.pk, self.superadmin)
        p1.refresh_from_db()

        p2 = create_tax_profile_draft(
            name="Global Tax v2",
            tax_treatment=TaxProfile.Treatment.EXEMPT,
            is_synthetic=True,
        )
        with self.assertRaises(ValidationError):
            publish_tax_profile(p2.pk, self.superadmin)

        # Published tax profile cannot be edited or deleted via save/delete/queryset
        p1.name = "Tampered Name"
        with self.assertRaises(ValidationError):
            p1.save()
        with self.assertRaises(ValidationError):
            p1.delete()
        with self.assertRaises(ValidationError):
            TaxProfile.objects.filter(pk=p1.pk).update(name="Tampered Bulk")


class CommercePermissionsOrderAndLeadTests(TestCase):
    def setUp(self):
        self.superadmin = make_verified_user("super@sportsync.test", is_staff=True, is_superuser=True)
        self.venue_a = make_venue("venue-alpha", "Venue Alpha", is_synthetic=True)
        self.venue_b = make_venue("venue-beta", "Venue Beta", is_synthetic=True)

        self.customer = make_verified_user("athlete@sportsync.test", first_name="Aarav", last_name="Sharma")
        self.other_customer = make_verified_user("other@sportsync.test", first_name="Riya", last_name="Patel")

        self.receptionist_a = make_verified_user("reception.a@sportsync.test")
        VenueRoleAssignment.objects.create(
            user=self.receptionist_a,
            venue=self.venue_a,
            role=VenueRoleAssignment.Role.RECEPTION,
            granted_by=self.superadmin,
        )

        self.sales_a = make_verified_user("sales.a@sportsync.test")
        VenueRoleAssignment.objects.create(
            user=self.sales_a,
            venue=self.venue_a,
            role=VenueRoleAssignment.Role.SALES,
            granted_by=self.superadmin,
        )

        self.admin_a = make_verified_user("admin.a@sportsync.test")
        VenueRoleAssignment.objects.create(
            user=self.admin_a,
            venue=self.venue_a,
            role=VenueRoleAssignment.Role.ADMIN,
            granted_by=self.superadmin,
        )

        self.sales_b = make_verified_user("sales.b@sportsync.test")
        VenueRoleAssignment.objects.create(
            user=self.sales_b,
            venue=self.venue_b,
            role=VenueRoleAssignment.Role.SALES,
            granted_by=self.superadmin,
        )

        global_tax = create_tax_profile_draft(
            name="Synthetic Global Tax",
            tax_treatment=TaxProfile.Treatment.EXEMPT,
            is_synthetic=True,
        )
        publish_tax_profile(global_tax.pk, self.superadmin)

        venue_a_tax = create_tax_profile_draft(
            name="Synthetic Venue Alpha Tax",
            tax_treatment=TaxProfile.Treatment.TAXABLE,
            total_tax_bps=1800,
            components_spec=[
                {"code": "TAX_A", "label": "Tax A", "bps": 900},
                {"code": "TAX_B", "label": "Tax B", "bps": 900},
            ],
            venue=self.venue_a,
            is_synthetic=True,
        )
        publish_tax_profile(venue_a_tax.pk, self.superadmin)

        self.global_plan, self.global_version = make_published_plan(
            "silver",
            venue=None,
            monthly_minor=99900,
            annual_minor=999900,
            is_synthetic=True,
            actor=self.superadmin,
        )

    def _post_json(self, client, url, body, *, idem_key=None):
        headers = {}
        if idem_key:
            headers["HTTP_IDEMPOTENCY_KEY"] = idem_key
        return client.post(url, data=json.dumps(body), content_type="application/json", **headers)

    def _patch_json(self, client, url, body):
        return client.patch(url, data=json.dumps(body), content_type="application/json")

    def test_customer_checkout_idempotency_immutability_and_phase_boundaries(self):
        self.client.force_login(self.customer)
        res = self._post_json(
            self.client,
            "/api/v1/orders/",
            {"planSlug": "silver", "interval": "monthly"},
            idem_key="order-key-0001",
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()["order"]
        self.assertEqual(data["status"], "pending_payment")
        self.assertEqual(data["provenance"], "customer_checkout")
        self.assertEqual(data["grossAmountMinor"], 99900)
        self.assertEqual(data["totalAmountMinor"], 99900)
        self.assertEqual(data["baseAmountMinor"] + data["taxAmountMinor"], 99900)

        # Phase 3H strict boundary: zero subscriptions or passes created from unpaid order
        self.assertEqual(Subscription.objects.count(), 0)
        self.assertEqual(AthletePass.objects.count(), 0)

        # Matching idempotency replay returns 200 + Idempotent-Replay
        replay = self._post_json(
            self.client,
            "/api/v1/orders/",
            {"planSlug": "silver", "interval": "monthly"},
            idem_key="order-key-0001",
        )
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay["Idempotent-Replay"], "true")
        self.assertEqual(replay.json()["order"]["reference"], data["reference"])

        # Mismatched payload with same idempotency key returns 409
        conflict = self._post_json(
            self.client,
            "/api/v1/orders/",
            {"planSlug": "silver", "interval": "annual"},
            idem_key="order-key-0001",
        )
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()["code"], "idempotency_conflict")

        # Snapshot immutability & queryset write guards
        order_obj = MembershipOrder.objects.get(reference=data["reference"])
        order_obj.total_amount_minor = 100
        with self.assertRaises(ValidationError):
            order_obj.save()
        with self.assertRaises(ValidationError):
            MembershipOrder.objects.filter(pk=order_obj.pk).update(status="cancelled")
        with self.assertRaises(ValidationError):
            order_obj.delete()

        # Cross-customer access returns 404
        self.client.force_login(self.other_customer)
        other_res = self.client.get(f"/api/v1/orders/{data['reference']}/")
        self.assertEqual(other_res.status_code, 404)

    def test_role_permission_matrix_across_reception_sales_venue_admin_and_cross_venue(self):
        # 1. Receptionist creates a prospect lead at venue_a (201)
        self.client.force_login(self.receptionist_a)
        lead_res = self._post_json(
            self.client,
            "/api/v1/sales/leads/",
            {
                "venueSlug": "venue-alpha",
                "prospectName": "Kabir Verma",
                "prospectPhone": "+919876543210",
                "interestedPlanSlug": "silver",
                "preferredInterval": "annual",
                "notes": "Walk-in inquiry at front desk",
            },
        )
        self.assertEqual(lead_res.status_code, 201)
        lead_ref = lead_res.json()["lead"]["reference"]
        self.assertEqual(lead_res.json()["lead"]["status"], "new")

        # Receptionist cannot assign lead to another staff member (403)
        assign_denied = self._patch_json(
            self.client,
            f"/api/v1/sales/leads/{lead_ref}/",
            {"assignedToId": self.sales_a.pk},
        )
        self.assertEqual(assign_denied.status_code, 403)

        # Receptionist cannot create commercial orders (403 staff_order_forbidden)
        order_denied = self._post_json(
            self.client,
            "/api/v1/sales/orders/",
            {
                "customerId": self.customer.pk,
                "venueSlug": "venue-alpha",
                "planSlug": "silver",
                "interval": "annual",
                "leadReference": lead_ref,
            },
        )
        self.assertEqual(order_denied.status_code, 403)
        self.assertEqual(order_denied.json()["code"], "staff_order_forbidden")

        # 2. Venue admin assigns lead to sales_a and rejects cross-venue sales_b
        self.client.force_login(self.admin_a)
        cross_assign = self._patch_json(
            self.client,
            f"/api/v1/sales/leads/{lead_ref}/",
            {"assignedToId": self.sales_b.pk},
        )
        self.assertEqual(cross_assign.status_code, 400)

        valid_assign = self._patch_json(
            self.client,
            f"/api/v1/sales/leads/{lead_ref}/",
            {"assignedToId": self.sales_a.pk, "status": "qualified"},
        )
        self.assertEqual(valid_assign.status_code, 200)
        self.assertEqual(valid_assign.json()["lead"]["status"], "qualified")

        # Premature manual conversion is blocked until Phase 3I verified payment
        premature_conv = self._patch_json(
            self.client,
            f"/api/v1/sales/leads/{lead_ref}/",
            {"status": "converted"},
        )
        self.assertEqual(premature_conv.status_code, 409)

        # 3. Cross-venue sales_b cannot view or mutate venue_a lead (404)
        self.client.force_login(self.sales_b)
        self.assertEqual(
            self._patch_json(self.client, f"/api/v1/sales/leads/{lead_ref}/", {"notes": "Hacked"}).status_code,
            404,
        )

        # 4. Sales executive sales_a creates staff-assisted order on global plan -> retains originating_venue & venue tax
        self.client.force_login(self.sales_a)
        staff_order_res = self._post_json(
            self.client,
            "/api/v1/sales/orders/",
            {
                "customerId": self.customer.pk,
                "venueSlug": "venue-alpha",
                "planSlug": "silver",
                "interval": "annual",
                "leadReference": lead_ref,
            },
            idem_key="staff-order-0001",
        )
        self.assertEqual(staff_order_res.status_code, 201)
        order_payload = staff_order_res.json()["order"]
        self.assertEqual(order_payload["provenance"], "staff_assisted")
        self.assertEqual(order_payload["customer"]["id"], self.customer.pk)
        self.assertEqual(order_payload["initiatedBy"]["id"], self.sales_a.pk)
        self.assertIsNone(order_payload["planScope"]["venue"])
        self.assertEqual(order_payload["originatingVenue"]["slug"], "venue-alpha")
        self.assertEqual(order_payload["taxSnapshot"]["profileName"], "Synthetic Venue Alpha Tax")
        self.assertEqual(order_payload["grossAmountMinor"], 999900)

        lead_after = MembershipLead.objects.get(reference=lead_ref)
        self.assertEqual(lead_after.status, MembershipLead.Status.ORDER_INITIATED)
        self.assertEqual(lead_after.customer_id, self.customer.pk)

    def test_order_cancellation_idempotency_and_expiry_reverts_lead_safely(self):
        lead = create_lead(
            actor_id=self.sales_a.pk,
            venue_slug="venue-alpha",
            customer_id=self.customer.pk,
            interested_plan_slug="silver",
            preferred_interval="monthly",
        )
        order, _ = create_staff_assisted_order(
            actor_id=self.sales_a.pk,
            customer_id=self.customer.pk,
            venue_slug="venue-alpha",
            plan_slug="silver",
            interval="monthly",
            lead_reference=lead.reference,
        )
        lead.refresh_from_db()
        self.assertEqual(lead.status, MembershipLead.Status.ORDER_INITIATED)

        # Receptionist cannot cancel order (404)
        self.client.force_login(self.receptionist_a)
        rec_cancel = self._post_json(
            self.client,
            f"/api/v1/sales/orders/{order.reference}/cancel/",
            {"reason": "Attempted cancel"},
        )
        self.assertEqual(rec_cancel.status_code, 404)

        # Sales executive cancels order with mandatory reason -> idempotent replay on retry
        self.client.force_login(self.sales_a)
        c1 = self._post_json(
            self.client,
            f"/api/v1/sales/orders/{order.reference}/cancel/",
            {"reason": "Customer requested plan change"},
            idem_key="cancel-key-0001",
        )
        self.assertEqual(c1.status_code, 200)
        self.assertEqual(c1.json()["order"]["status"], "cancelled")

        lead.refresh_from_db()
        self.assertEqual(lead.status, MembershipLead.Status.QUALIFIED)

        audit_count = LogEntry.objects.filter(object_id=str(order.pk)).count()
        c2 = self._post_json(
            self.client,
            f"/api/v1/sales/orders/{order.reference}/cancel/",
            {"reason": "Customer requested plan change"},
            idem_key="cancel-key-0001",
        )
        self.assertEqual(c2.status_code, 200)
        self.assertEqual(c2["Idempotent-Replay"], "true")
        self.assertEqual(LogEntry.objects.filter(object_id=str(order.pk)).count(), audit_count)

        # Expiry test: create second order, advance time past 24h, verify half-open effective_status & command
        order2, _ = create_staff_assisted_order(
            actor_id=self.sales_a.pk,
            customer_id=self.customer.pk,
            venue_slug="venue-alpha",
            plan_slug="silver",
            interval="monthly",
            lead_reference=lead.reference,
        )
        future_after_expiry = order2.expires_at + timedelta(seconds=1)
        self.assertEqual(order2.effective_status(at=future_after_expiry), MembershipOrder.Status.EXPIRED)

        expire_overdue_orders(at=future_after_expiry)
        order2.refresh_from_db()
        lead.refresh_from_db()
        self.assertEqual(order2.status, MembershipOrder.Status.EXPIRED)
        self.assertEqual(lead.status, MembershipLead.Status.QUALIFIED)

        # Expired order cannot be cancelled or revived
        with self.assertRaises(CommerceError) as exp_ctx:
            cancel_order(order_reference=order2.reference, actor_id=self.customer.pk)
        self.assertEqual(exp_ctx.exception.code, "order_expired")

        # Management command smoke test
        call_command("expire_pending_orders")

    def test_mysql_check_constraints_enforced_at_database_layer(self):
        order, _ = create_customer_order(
            customer_id=self.customer.pk,
            plan_slug="silver",
            interval="monthly",
        )
        with self.assertRaises(IntegrityError):
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE commerce_membershiporder SET tax_amount_minor = 500 WHERE id = %s",
                    [order.pk],
                )


class CommerceConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.superadmin = make_verified_user("conc.super@sportsync.test", is_staff=True, is_superuser=True)
        self.customer = make_verified_user("conc.customer@sportsync.test")
        global_tax = create_tax_profile_draft(
            name="Concurrent Synthetic Tax",
            tax_treatment=TaxProfile.Treatment.EXEMPT,
            is_synthetic=True,
        )
        publish_tax_profile(global_tax.pk, self.superadmin)
        self.plan, self.version = make_published_plan(
            "gold",
            venue=None,
            monthly_minor=199900,
            annual_minor=1999900,
            is_synthetic=True,
            actor=self.superadmin,
        )

    def test_concurrent_duplicate_checkout_produces_single_order(self):
        shared_key = f"conc-key-{uuid4().hex[:16]}"

        def attempt():
            close_old_connections()
            try:
                order, replayed = create_customer_order(
                    customer_id=self.customer.pk,
                    plan_slug="gold",
                    interval="monthly",
                    idempotency_key=shared_key,
                )
                return ("ok", order.reference, replayed)
            except Exception as exc:
                return ("err", type(exc).__name__, str(exc))
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: attempt(), range(4)))

        ok_refs = {r[1] for r in results if r[0] == "ok"}
        self.assertEqual(len(ok_refs), 1, f"Unexpected concurrent outcomes: {results}")
        self.assertEqual(MembershipOrder.objects.filter(customer=self.customer).count(), 1)

    def test_concurrent_plan_retirement_and_checkout_serializes_cleanly(self):
        def checkout():
            close_old_connections()
            try:
                order, _ = create_customer_order(
                    customer_id=self.customer.pk,
                    plan_slug="gold",
                    interval="annual",
                    idempotency_key=f"race-{uuid4().hex[:16]}",
                )
                return ("created", order.reference)
            except CommerceError as exc:
                return ("blocked", exc.code)
            finally:
                close_old_connections()

        def retire():
            close_old_connections()
            try:
                retire_version(self.version.pk, self.superadmin)
                return ("retired", None)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_retire = pool.submit(retire)
            f_checkout = pool.submit(checkout)
            r_retire = f_retire.result()
            r_checkout = f_checkout.result()

        self.assertEqual(r_retire[0], "retired")
        self.assertIn(r_checkout[0], ("created", "blocked"))
        if r_checkout[0] == "blocked":
            self.assertEqual(r_checkout[1], "plan_version_unavailable")
