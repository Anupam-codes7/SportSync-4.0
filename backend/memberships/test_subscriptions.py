from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from zoneinfo import ZoneInfo

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, connection, connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from catalogue.models import Venue

from .models import (
    MembershipBenefit,
    MembershipPlan,
    MembershipPlanVersion,
    MembershipPrice,
    Subscription,
)
from .service import publish_synthetic_fixture, publish_version, retire_version
from .subscription_service import (
    SubscriptionError,
    activate_subscription,
    cancel_subscription,
    renew_subscription,
    suspend_subscription,
    unsuspend_subscription,
)
from .validity import compute_validity_window, is_subscription_active, resolve_subscription_status


def make_operator(email="sub-operator@example.test", **overrides):
    values = {"is_staff": True, "is_superuser": True, "email_verified_at": timezone.now()}
    return get_user_model().objects.create_user(email, **(values | overrides))


def make_customer(email="athlete@example.test", **overrides):
    values = {"email_verified_at": timezone.now()}
    return get_user_model().objects.create_user(email, **(values | overrides))


def make_published_plan(
    slug,
    actor,
    *,
    venue=None,
    monthly_minor=99_900,
    annual_minor=999_900,
    is_synthetic=True,
    accepts_new_purchases=True,
    number=1,
    existing_plan=None,
):
    plan = existing_plan or MembershipPlan.objects.create(slug=slug, is_synthetic=is_synthetic)
    version = MembershipPlanVersion.objects.create(
        plan=plan,
        number=number,
        name=f"{slug.title()} Plan v{number}",
        tier=slug,
        summary="Provisional membership plan.",
        description="Membership plan for subscription verification.",
        venue=venue,
        accepts_new_purchases=accepts_new_purchases,
    )
    MembershipPrice.objects.create(version=version, interval="monthly", amount_minor=monthly_minor)
    MembershipPrice.objects.create(version=version, interval="annual", amount_minor=annual_minor)
    MembershipBenefit.objects.create(
        version=version,
        kind="athlete_pass",
        status="planned",
        name="Digital athlete pass",
        description="Server-verified digital pass.",
    )
    if is_synthetic:
        publish_synthetic_fixture(version.pk)
    else:
        publish_version(version.pk, actor)
    return plan, version


class SubscriptionEngineAndApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actor = make_operator()
        cls.athlete = make_customer("athlete-one@example.test")
        cls.other_athlete = make_customer("athlete-two@example.test")
        cls.venue = Venue.objects.create(slug="arena-north", name="North Arena", is_published=True)
        cls.global_plan, cls.global_v1 = make_published_plan("silver", cls.actor)
        cls.venue_plan, cls.venue_v1 = make_published_plan(
            "north-club", cls.actor, venue=cls.venue, monthly_minor=149_900, annual_minor=1_499_900
        )

    def test_database_constraints_enforce_validity_and_lifecycle_invariants(self):
        self.assertEqual(connection.vendor, "mysql")
        sub, _ = activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.global_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-TEST-0001",
        )
        for invalid_fields in (
            {"ends_at": sub.starts_at},
            {"agreed_amount_minor": -1},
            {"currency": "USD"},
            {"interval": "weekly"},
            {"status": "unknown"},
            {"provenance": "unverified"},
            {"status": "suspended", "suspended_at": None},
            {"status": "active", "suspended_at": timezone.now()},
            {"status": "cancelled", "cancelled_at": None},
            {"status": "active", "cancelled_at": timezone.now()},
        ):
            with self.subTest(invalid_fields=invalid_fields), self.assertRaises(IntegrityError), transaction.atomic():
                Subscription._base_manager.filter(pk=sub.pk).update(**invalid_fields)

    def test_activation_provenance_and_authorization_guards(self):
        # Draft version cannot be activated
        draft_v2 = MembershipPlanVersion.objects.create(
            plan=self.global_plan,
            number=2,
            name="Draft v2",
            tier="silver",
            summary="Draft",
            description="Draft",
        )
        with self.assertRaises(SubscriptionError) as ctx:
            activate_subscription(
                customer_id=self.athlete.pk,
                plan_version_id=draft_v2.pk,
                interval="monthly",
                provenance=Subscription.Provenance.FIXTURE_SEED,
                order_reference="ORD-DRAFT",
            )
        self.assertEqual(ctx.exception.code, "plan_version_unavailable")

        # Verified order without order_reference is rejected
        with self.assertRaises(SubscriptionError) as ctx:
            activate_subscription(
                customer_id=self.athlete.pk,
                plan_version_id=self.global_v1.pk,
                interval="monthly",
                provenance=Subscription.Provenance.VERIFIED_ORDER,
                order_reference="",
            )
        self.assertEqual(ctx.exception.code, "order_reference_required")

        # Non-superadmin venue staff cannot grant complimentary memberships
        venue_admin = make_operator("venue-admin@example.test", is_superuser=False)
        VenueRoleAssignment.objects.create(
            user=venue_admin, venue=self.venue, role="admin", granted_by=self.actor
        )
        with self.assertRaises(PermissionDenied):
            activate_subscription(
                customer_id=self.athlete.pk,
                plan_version_id=self.global_v1.pk,
                interval="monthly",
                provenance=Subscription.Provenance.COMPLIMENTARY_GRANT,
                actor=venue_admin,
            )

        # Unverified customer cannot hold a subscription
        unverified = make_customer("unverified@example.test", email_verified_at=None)
        with self.assertRaises(SubscriptionError) as ctx:
            activate_subscription(
                customer_id=unverified.pk,
                plan_version_id=self.global_v1.pk,
                interval="monthly",
                provenance=Subscription.Provenance.COMPLIMENTARY_GRANT,
                actor=self.actor,
            )
        self.assertEqual(ctx.exception.code, "customer_required")

        # Privileged user cannot be activated as a customer subscriber
        with self.assertRaises(SubscriptionError) as ctx:
            activate_subscription(
                customer_id=venue_admin.pk,
                plan_version_id=self.global_v1.pk,
                interval="monthly",
                provenance=Subscription.Provenance.COMPLIMENTARY_GRANT,
                actor=self.actor,
            )
        self.assertEqual(ctx.exception.code, "customer_required")

        # Authorized complimentary grant succeeds with 0 agreed amount and audit LogEntry
        before_logs = LogEntry.objects.filter(user=self.actor).count()
        comp_sub, replayed = activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.global_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.COMPLIMENTARY_GRANT,
            actor=self.actor,
        )
        self.assertFalse(replayed)
        self.assertEqual(comp_sub.agreed_amount_minor, 0)
        self.assertEqual(comp_sub.provenance, Subscription.Provenance.COMPLIMENTARY_GRANT)
        self.assertEqual(LogEntry.objects.filter(user=self.actor).count(), before_logs + 1)

        # Fixture seed is blocked when IDENTITY_LOCAL_ENABLED=False
        _, synth_v1 = make_published_plan("demo-gold", self.actor, is_synthetic=True)
        with override_settings(IDENTITY_LOCAL_ENABLED=False), self.assertRaises(PermissionDenied):
            activate_subscription(
                customer_id=self.other_athlete.pk,
                plan_version_id=synth_v1.pk,
                interval="monthly",
                provenance=Subscription.Provenance.FIXTURE_SEED,
            )

    def test_historical_price_and_terms_preserved_across_version_retirement(self):
        sub, _ = activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.global_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-HIST-01",
        )
        self.assertEqual(sub.agreed_amount_minor, 99_900)

        # Retire v1 and publish v2 at a higher price (129,900 paise)
        retire_version(self.global_v1.pk, self.actor)
        _, global_v2 = make_published_plan(
            "silver",
            self.actor,
            monthly_minor=129_900,
            annual_minor=1_299_900,
            number=2,
            existing_plan=self.global_plan,
        )

        sub.refresh_from_db()
        self.assertEqual(sub.plan_version_id, self.global_v1.pk)
        self.assertEqual(sub.agreed_amount_minor, 99_900)
        self.assertEqual(sub.terms_snapshot["versionNumber"], 1)
        self.assertEqual(sub.terms_snapshot["agreedAmountMinor"], 99_900)

        # Early renewal uses the newly published v2 without altering active v1
        renewed, _ = renew_subscription(
            customer_id=self.athlete.pk,
            subscription_reference=sub.reference,
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-HIST-02",
        )
        self.assertEqual(renewed.plan_version_id, global_v2.pk)
        self.assertEqual(renewed.agreed_amount_minor, 129_900)
        self.assertEqual(renewed.starts_at, sub.ends_at)
        self.assertEqual(renewed.status, Subscription.Status.SCHEDULED)
        self.assertEqual(renewed.renewed_from_id, sub.pk)

    def test_duplicate_scope_prevention_idempotency_and_renewal_boundaries(self):
        first, replayed = activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.global_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-DUP-01",
            idempotency_key="activate-key-001",
        )
        self.assertFalse(replayed)

        # Same idempotency key + identical payload replays cleanly
        replay_sub, replayed_again = activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.global_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-DUP-01",
            idempotency_key="activate-key-001",
        )
        self.assertTrue(replayed_again)
        self.assertEqual(replay_sub.pk, first.pk)

        # Same idempotency key + different payload raises 409 idempotency_conflict
        with self.assertRaises(SubscriptionError) as ctx:
            activate_subscription(
                customer_id=self.athlete.pk,
                plan_version_id=self.global_v1.pk,
                interval="annual",
                provenance=Subscription.Provenance.FIXTURE_SEED,
                order_reference="ORD-DUP-01",
                idempotency_key="activate-key-001",
            )
        self.assertEqual(ctx.exception.code, "idempotency_conflict")

        # Duplicate active subscription for global scope is blocked
        with self.assertRaises(SubscriptionError) as ctx:
            activate_subscription(
                customer_id=self.athlete.pk,
                plan_version_id=self.global_v1.pk,
                interval="annual",
                provenance=Subscription.Provenance.FIXTURE_SEED,
                order_reference="ORD-DUP-02",
            )
        self.assertEqual(ctx.exception.code, "subscription_already_active")

        # Distinct venue scope can coexist alongside global subscription
        venue_sub, _ = activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.venue_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-VENUE-01",
        )
        self.assertEqual(venue_sub.venue_id, self.venue.pk)

        # Early renewal queues scheduled subscription; second renewal on same record is rejected
        renewed, _ = renew_subscription(
            customer_id=self.athlete.pk,
            subscription_reference=first.reference,
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-REN-01",
            idempotency_key="renew-key-001",
        )
        self.assertEqual(renewed.status, Subscription.Status.SCHEDULED)
        self.assertEqual(renewed.starts_at, first.ends_at)

        with self.assertRaises(SubscriptionError) as ctx:
            renew_subscription(
                customer_id=self.athlete.pk,
                subscription_reference=first.reference,
                provenance=Subscription.Provenance.FIXTURE_SEED,
                order_reference="ORD-REN-02",
            )
        self.assertEqual(ctx.exception.code, "subscription_already_renewed")

    def test_month_end_leap_year_and_scheduler_independent_expiry(self):
        ist = ZoneInfo("Asia/Kolkata")
        jan31 = datetime(2026, 1, 31, 10, 0, tzinfo=ist).astimezone(UTC)
        _, feb28, _ = compute_validity_window(jan31, "monthly", venue=self.venue)
        self.assertEqual(feb28.astimezone(ist), datetime(2026, 2, 28, 10, 0, tzinfo=ist))

        feb29_leap = datetime(2028, 2, 29, 10, 0, tzinfo=ist).astimezone(UTC)
        _, feb28_next, _ = compute_validity_window(feb29_leap, "annual", venue=self.venue)
        self.assertEqual(feb28_next.astimezone(ist), datetime(2029, 2, 28, 10, 0, tzinfo=ist))

        # Backdated subscription whose stored status is still 'active' resolves as 'expired' immediately
        past_start = timezone.now() - timedelta(days=40)
        expired_sub, _ = activate_subscription(
            customer_id=self.other_athlete.pk,
            plan_version_id=self.global_v1.pk,
            interval="monthly",
            starts_at=past_start,
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-EXP-01",
        )
        self.assertEqual(expired_sub.status, Subscription.Status.ACTIVE)
        self.assertEqual(resolve_subscription_status(expired_sub), Subscription.Status.EXPIRED)
        self.assertFalse(is_subscription_active(expired_sub))

        # Post-expiry renewal starts immediately as active
        post_renewal, _ = renew_subscription(
            customer_id=self.other_athlete.pk,
            subscription_reference=expired_sub.reference,
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-EXP-02",
        )
        self.assertEqual(post_renewal.status, Subscription.Status.ACTIVE)
        self.assertTrue(is_subscription_active(post_renewal))

    def test_suspend_unsuspend_and_cancel_transitions(self):
        sub, _ = activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.global_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-LIFE-01",
        )
        suspend_subscription(
            subscription_reference=sub.reference,
            reason="Payment chargeback review.",
            actor=self.actor,
        )
        sub.refresh_from_db()
        self.assertEqual(sub.status, Subscription.Status.SUSPENDED)
        self.assertFalse(is_subscription_active(sub))

        # Suspended subscription cannot be renewed
        with self.assertRaises(SubscriptionError) as ctx:
            renew_subscription(
                customer_id=self.athlete.pk,
                subscription_reference=sub.reference,
                provenance=Subscription.Provenance.FIXTURE_SEED,
                order_reference="ORD-LIFE-02",
            )
        self.assertEqual(ctx.exception.code, "subscription_not_renewable")

        unsuspend_subscription(subscription_reference=sub.reference, actor=self.actor)
        sub.refresh_from_db()
        self.assertEqual(sub.status, Subscription.Status.ACTIVE)
        self.assertTrue(is_subscription_active(sub))

        cancel_subscription(
            subscription_reference=sub.reference,
            reason="Administrative cancellation.",
            actor=self.actor,
        )
        sub.refresh_from_db()
        self.assertEqual(sub.status, Subscription.Status.CANCELLED)
        self.assertFalse(is_subscription_active(sub))

    def test_owner_scoped_apis_and_cross_account_denial(self):
        sub, _ = activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.global_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-API-01",
        )
        renewal, _ = renew_subscription(
            customer_id=self.athlete.pk,
            subscription_reference=sub.reference,
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-API-02",
        )

        list_url = reverse("subscriptions-list")
        current_url = reverse("subscriptions-current")
        detail_url = reverse("subscription-detail", args=[sub.reference])

        # Unauthenticated requests rejected
        self.assertEqual(self.client.get(list_url).status_code, 401)
        self.assertEqual(self.client.get(current_url).status_code, 401)
        self.assertEqual(self.client.get(detail_url).status_code, 401)

        # Cross-account access returns 404 on detail and empty on current/list
        self.client.force_login(self.other_athlete)
        self.assertEqual(self.client.get(detail_url).status_code, 404)
        other_current = self.client.get(current_url).json()
        self.assertFalse(other_current["hasActiveMembership"])
        self.assertIsNone(other_current["subscription"])

        # Owner receives authoritative subscription, scheduled renewal, and history
        self.client.force_login(self.athlete)
        self.assertEqual(self.client.post(list_url, {}).status_code, 405)

        cur_resp = self.client.get(current_url)
        self.assertEqual(cur_resp.status_code, 200)
        self.assertIn("no-store", cur_resp["Cache-Control"])
        cur_data = cur_resp.json()
        self.assertTrue(cur_data["hasActiveMembership"])
        self.assertEqual(cur_data["subscription"]["reference"], sub.reference)
        self.assertEqual(cur_data["scheduledRenewal"]["reference"], renewal.reference)

        hist_data = self.client.get(list_url).json()
        self.assertEqual(hist_data["count"], 2)
        self.assertEqual(
            {item["reference"] for item in hist_data["subscriptions"]},
            {sub.reference, renewal.reference},
        )

        det_data = self.client.get(detail_url).json()
        self.assertEqual(det_data["reference"], sub.reference)
        self.assertEqual(det_data["agreedAmountMinor"], 99_900)
        self.assertEqual(det_data["renewedToReference"], renewal.reference)
        self.assertNotIn("id", det_data)
        self.assertNotIn("customer", det_data)


class SubscriptionConcurrencyTests(TransactionTestCase):
    def test_concurrent_activations_for_same_scope_yield_single_winner(self):
        self.assertEqual(connection.vendor, "mysql")
        actor = make_operator("race-op@example.test")
        athlete = make_customer("race-athlete@example.test")
        _, version = make_published_plan("platinum", actor, monthly_minor=349_900, annual_minor=3_499_900)
        barrier = Barrier(2, timeout=8)

        def attempt(idx):
            def synchronize(execute, sql, params, many, context):
                if "accounts_user" in sql and "FOR UPDATE" in sql:
                    barrier.wait()
                return execute(sql, params, many, context)

            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT CONNECTION_ID()")
                    conn_id = cursor.fetchone()[0]
                try:
                    with connection.execute_wrapper(synchronize):
                        sub, _ = activate_subscription(
                            customer_id=athlete.pk,
                            plan_version_id=version.pk,
                            interval="monthly",
                            provenance=Subscription.Provenance.FIXTURE_SEED,
                            order_reference=f"ORD-RACE-{idx}",
                        )
                    return conn_id, "activated", sub.reference
                except SubscriptionError as err:
                    return conn_id, err.code, None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(attempt, idx) for idx in (1, 2)]
            results = [future.result(timeout=15) for future in futures]

        self.assertEqual(len({conn_id for conn_id, _, _ in results}), 2)
        self.assertEqual(
            sorted(outcome for _, outcome, _ in results),
            ["activated", "subscription_already_active"],
        )
        self.assertEqual(Subscription.objects.filter(customer=athlete).count(), 1)
