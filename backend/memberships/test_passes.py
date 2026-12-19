from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.contrib.admin.models import LogEntry
from django.contrib.admin.sites import AdminSite
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, connection, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from catalogue.models import Venue

from .admin import AthletePassAdmin
from .models import AthletePass, Subscription
from .pass_service import (
    AthletePassError,
    digest_pass_token,
    issue_athlete_pass,
    revoke_athlete_pass,
    rotate_athlete_pass,
    verify_athlete_pass,
)
from .subscription_service import (
    activate_subscription,
    cancel_subscription,
    suspend_subscription,
    unsuspend_subscription,
)
from .test_subscriptions import make_customer, make_operator, make_published_plan


class AthletePassEngineAndApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actor = make_operator("pass-op@example.test")
        cls.athlete = make_customer(
            "pass-athlete@example.test",
            first_name="Aarav",
            last_name="Sharma",
        )
        cls.other_athlete = make_customer("pass-other@example.test")
        cls.venue_east = Venue.objects.create(slug="pass-east", name="East Arena", is_published=True)
        cls.venue_west = Venue.objects.create(slug="pass-west", name="West Arena", is_published=True)
        cls.global_plan, cls.global_v1 = make_published_plan("pass-global", cls.actor)
        cls.east_plan, cls.east_v1 = make_published_plan(
            "pass-east-club", cls.actor, venue=cls.venue_east, monthly_minor=129_900, annual_minor=1_299_900
        )

    def test_database_constraints_and_digest_only_storage(self):
        self.assertEqual(connection.vendor, "mysql")
        sub, _ = activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.global_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-PASS-DB-01",
        )
        athlete_pass, raw_token, created = issue_athlete_pass(customer_id=self.athlete.pk)
        self.assertTrue(created)
        self.assertNotEqual(athlete_pass.token_digest, raw_token)
        self.assertEqual(athlete_pass.token_digest, digest_pass_token(raw_token))
        self.assertTrue(athlete_pass.token_preview.startswith("..."))
        self.assertEqual(len(athlete_pass.token_preview), 9)

        # Admin model excludes token_digest
        model_admin = AthletePassAdmin(AthletePass, AdminSite())
        self.assertIn("token_digest", model_admin.exclude)
        self.assertNotIn("token_digest", model_admin.readonly_fields)

        # Direct MySQL check constraints enforce revocation state invariants
        for invalid_fields in (
            {"status": "unknown"},
            {"status": "revoked", "revoked_at": None},
            {"status": "active", "revoked_at": timezone.now()},
            {"status": "active", "revocation_reason": "Should fail"},
        ):
            with self.subTest(invalid_fields=invalid_fields), self.assertRaises(IntegrityError), transaction.atomic():
                AthletePass._base_manager.filter(pk=athlete_pass.pk).update(**invalid_fields)

    def test_owner_current_pass_and_rotation_lifecycle(self):
        current_url = reverse("athlete-pass-current")

        # Unauthenticated request rejected
        self.assertEqual(self.client.get(current_url).status_code, 401)

        # Signed-in customer without active membership gets hasActivePass=False
        self.client.force_login(self.athlete)
        empty_resp = self.client.get(current_url)
        self.assertEqual(empty_resp.status_code, 200)
        self.assertIn("no-store", empty_resp["Cache-Control"])
        self.assertEqual(empty_resp.json(), {"pass": None, "hasActivePass": False})

        # Activate subscription and fetch current pass twice -> deterministic pass & token
        sub, _ = activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.global_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-PASS-LIFE-01",
        )
        first_resp = self.client.get(current_url)
        self.assertEqual(first_resp.status_code, 200)
        first_data = first_resp.json()
        self.assertTrue(first_data["hasActivePass"])
        first_pass = first_data["pass"]
        self.assertEqual(first_pass["subscriptionReference"], sub.reference)
        self.assertEqual(first_pass["athlete"]["name"], "Aarav Sharma")
        self.assertTrue(first_pass["isValid"])

        second_data = self.client.get(current_url).json()
        self.assertEqual(second_data["pass"]["reference"], first_pass["reference"])
        self.assertEqual(second_data["pass"]["token"], first_pass["token"])

        # Cross-account rotation attempt returns 404
        rotate_url = reverse("athlete-pass-rotate", args=[first_pass["reference"]])
        self.client.force_login(self.other_athlete)
        self.assertEqual(
            self.client.post(rotate_url, data="{}", content_type="application/json").status_code,
            404,
        )

        # Owner rotates pass -> old token revoked, new token active
        self.client.force_login(self.athlete)
        rotate_resp = self.client.post(rotate_url, data="{}", content_type="application/json")
        self.assertEqual(rotate_resp.status_code, 200)
        rotated_pass = rotate_resp.json()["pass"]
        self.assertNotEqual(rotated_pass["reference"], first_pass["reference"])
        self.assertNotEqual(rotated_pass["token"], first_pass["token"])

        old_record = AthletePass.objects.get(reference=first_pass["reference"])
        new_record = AthletePass.objects.get(reference=rotated_pass["reference"])
        self.assertEqual(old_record.status, AthletePass.Status.REVOKED)
        self.assertEqual(old_record.revocation_reason, "Rotated by athlete")
        self.assertEqual(new_record.rotated_from_id, old_record.pk)

        # Rotating an already-revoked pass returns 409 pass_not_active
        repeat_rotate = self.client.post(rotate_url, data="{}", content_type="application/json")
        self.assertEqual(repeat_rotate.status_code, 409)
        self.assertEqual(repeat_rotate.json()["code"], "pass_not_active")

    def test_real_time_subscription_status_and_admin_revocation(self):
        sub, _ = activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.east_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-PASS-SYNC-01",
        )
        athlete_pass, raw_token, _ = issue_athlete_pass(customer_id=self.athlete.pk)

        east_reception = make_operator("east-reception@example.test", is_superuser=False)
        VenueRoleAssignment.objects.create(
            user=east_reception,
            venue=self.venue_east,
            role=VenueRoleAssignment.Role.RECEPTION,
            granted_by=self.actor,
        )

        # Valid before suspension
        ok_res = verify_athlete_pass(token=raw_token, venue_slug="pass-east", verifier=east_reception)
        self.assertTrue(ok_res["valid"])
        self.assertEqual(ok_res["verificationCount"] if "verificationCount" in ok_res else ok_res["pass"]["verificationCount"], 1)

        # Suspending subscription immediately invalidates verification
        suspend_subscription(
            subscription_reference=sub.reference,
            reason="Billing hold",
            actor=self.actor,
        )
        susp_res = verify_athlete_pass(token=raw_token, venue_slug="pass-east", verifier=east_reception)
        self.assertFalse(susp_res["valid"])
        self.assertEqual(susp_res["reason"], "subscription_suspended")

        # Restoring subscription restores pass validity immediately
        unsuspend_subscription(subscription_reference=sub.reference, actor=self.actor)
        restored_res = verify_athlete_pass(token=raw_token, venue_slug="pass-east", verifier=east_reception)
        self.assertTrue(restored_res["valid"])
        self.assertEqual(restored_res["pass"]["verificationCount"], 2)

        # Receptionist cannot administratively revoke; scoped venue admin can
        with self.assertRaises(PermissionDenied):
            revoke_athlete_pass(
                pass_reference=athlete_pass.reference,
                reason="Unauthorized attempt",
                actor=east_reception,
            )

        east_admin = make_operator("east-admin@example.test", is_superuser=False)
        VenueRoleAssignment.objects.create(
            user=east_admin,
            venue=self.venue_east,
            role=VenueRoleAssignment.Role.ADMIN,
            granted_by=self.actor,
        )
        before_logs = LogEntry.objects.filter(user=east_admin).count()
        revoke_athlete_pass(
            pass_reference=athlete_pass.reference,
            reason="Card reported lost at reception.",
            actor=east_admin,
        )
        self.assertEqual(LogEntry.objects.filter(user=east_admin).count(), before_logs + 1)

        revoked_res = verify_athlete_pass(token=raw_token, venue_slug="pass-east", verifier=east_reception)
        self.assertFalse(revoked_res["valid"])
        self.assertEqual(revoked_res["reason"], "pass_revoked")

        # Cancelled subscription also invalidates any future pass issuance
        cancel_subscription(
            subscription_reference=sub.reference,
            reason="Cancelled",
            actor=self.actor,
        )
        with self.assertRaises(AthletePassError) as ctx:
            issue_athlete_pass(customer_id=self.athlete.pk)
        self.assertEqual(ctx.exception.code, "active_membership_required")

    def test_staff_verification_authorization_and_venue_scope_isolation(self):
        # Issue a pass scoped strictly to East Arena
        activate_subscription(
            customer_id=self.athlete.pk,
            plan_version_id=self.east_v1.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-PASS-SCOPE-01",
        )
        _, east_token, _ = issue_athlete_pass(customer_id=self.athlete.pk)

        west_staff = make_operator("west-staff@example.test", is_superuser=False)
        VenueRoleAssignment.objects.create(
            user=west_staff,
            venue=self.venue_west,
            role=VenueRoleAssignment.Role.RECEPTION,
            granted_by=self.actor,
        )
        east_staff = make_operator("east-staff@example.test", is_superuser=False)
        VenueRoleAssignment.objects.create(
            user=east_staff,
            venue=self.venue_east,
            role=VenueRoleAssignment.Role.COACH,
            granted_by=self.actor,
        )

        verify_url = reverse("athlete-pass-verify")

        # Unauthenticated -> 401
        self.assertEqual(
            self.client.post(
                verify_url,
                data='{"token":"abc","venueSlug":"pass-east"}',
                content_type="application/json",
            ).status_code,
            401,
        )

        # Regular customer cannot call verify endpoint -> 404 venue_not_found
        self.client.force_login(self.athlete)
        cust_resp = self.client.post(
            verify_url,
            data=f'{{"token":"{east_token}","venueSlug":"pass-east"}}',
            content_type="application/json",
        )
        self.assertEqual(cust_resp.status_code, 404)

        # West staff cannot verify at East Arena -> 404 venue_not_found
        self.client.force_login(west_staff)
        cross_venue_resp = self.client.post(
            verify_url,
            data=f'{{"token":"{east_token}","venueSlug":"pass-east"}}',
            content_type="application/json",
        )
        self.assertEqual(cross_venue_resp.status_code, 404)

        # West staff verifying an East-scoped pass at West Arena -> valid=False (venue_scope_mismatch)
        mismatch_resp = self.client.post(
            verify_url,
            data=f'{{"token":"{east_token}","venueSlug":"pass-west"}}',
            content_type="application/json",
        )
        self.assertEqual(mismatch_resp.status_code, 200)
        mismatch_data = mismatch_resp.json()
        self.assertFalse(mismatch_data["valid"])
        self.assertEqual(mismatch_data["reason"], "venue_scope_mismatch")

        # East staff verifying East-scoped pass at East Arena -> valid=True, privacy-preserving payload
        self.client.force_login(east_staff)
        ok_resp = self.client.post(
            verify_url,
            data=f'{{"token":"{east_token}","venueSlug":"pass-east"}}',
            content_type="application/json",
        )
        self.assertEqual(ok_resp.status_code, 200)
        ok_data = ok_resp.json()
        self.assertTrue(ok_data["valid"])
        self.assertEqual(ok_data["reason"], "valid")
        self.assertEqual(ok_data["pass"]["athleteName"], "Aarav Sharma")
        self.assertNotIn("email", str(ok_data))
        self.assertNotIn("agreedAmountMinor", str(ok_data))


class AthletePassConcurrencyTests(TransactionTestCase):
    def test_concurrent_issuance_and_rotation_preserve_single_active_pass(self):
        self.assertEqual(connection.vendor, "mysql")
        actor = make_operator("pass-race-op@example.test")
        athlete = make_customer("pass-race-athlete@example.test")
        _, version = make_published_plan("pass-race-plan", actor)
        sub, _ = activate_subscription(
            customer_id=athlete.pk,
            plan_version_id=version.pk,
            interval="monthly",
            provenance=Subscription.Provenance.FIXTURE_SEED,
            order_reference="ORD-PASS-RACE-01",
        )

        # 1. Two concurrent issue_athlete_pass calls create only 1 active pass
        issue_barrier = Barrier(2, timeout=8)

        def run_issue():
            entered = False

            def synchronize(execute, sql, params, many, context):
                nonlocal entered
                if not entered and "accounts_user" in sql and "FOR UPDATE" in sql:
                    entered = True
                    issue_barrier.wait()
                return execute(sql, params, many, context)

            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT CONNECTION_ID()")
                    conn_id = cursor.fetchone()[0]
                with connection.execute_wrapper(synchronize):
                    ap, tok, _ = issue_athlete_pass(customer_id=athlete.pk)
                return conn_id, ap.reference, tok
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            issue_results = [f.result(timeout=15) for f in [pool.submit(run_issue), pool.submit(run_issue)]]

        self.assertEqual(len({r[0] for r in issue_results}), 2)
        self.assertEqual(len({r[1] for r in issue_results}), 1)
        self.assertEqual(len({r[2] for r in issue_results}), 1)
        self.assertEqual(AthletePass.objects.filter(subscription=sub, status=AthletePass.Status.ACTIVE).count(), 1)

        initial_ref = issue_results[0][1]

        # 2. Two concurrent rotate_athlete_pass calls yield 1 replacement and 1 pass_not_active error
        rotate_barrier = Barrier(2, timeout=8)

        def run_rotate():
            entered = False

            def synchronize(execute, sql, params, many, context):
                nonlocal entered
                if not entered and "accounts_user" in sql and "FOR UPDATE" in sql:
                    entered = True
                    rotate_barrier.wait()
                return execute(sql, params, many, context)

            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT CONNECTION_ID()")
                    conn_id = cursor.fetchone()[0]
                try:
                    with connection.execute_wrapper(synchronize):
                        rep, _ = rotate_athlete_pass(customer_id=athlete.pk, pass_reference=initial_ref)
                    return conn_id, "rotated", rep.reference
                except AthletePassError as err:
                    return conn_id, err.code, None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            rotate_results = [f.result(timeout=15) for f in [pool.submit(run_rotate), pool.submit(run_rotate)]]

        self.assertEqual(len({r[0] for r in rotate_results}), 2)
        self.assertEqual(sorted(r[1] for r in rotate_results), ["pass_not_active", "rotated"])
        self.assertEqual(AthletePass.objects.filter(subscription=sub, status=AthletePass.Status.ACTIVE).count(), 1)
        self.assertEqual(AthletePass.objects.filter(subscription=sub, status=AthletePass.Status.REVOKED).count(), 1)
