from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier, Event

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, connections, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from catalogue.models import Venue

from .models import MAX_PRICE_MINOR, MembershipBenefit, MembershipPlan, MembershipPlanVersion, MembershipPrice
from .service import publish_synthetic_fixture, publish_version, retire_version


def operator(email="operator@example.test", **overrides):
    values = {"is_staff": True, "is_superuser": True, "email_verified_at": timezone.now()}
    return get_user_model().objects.create_user(email, **(values | overrides))


def draft(plan, number, *, complete=True, **terms):
    version = MembershipPlanVersion.objects.create(plan=plan, number=number, **({
        "name": "Community", "tier": "community", "summary": "A local catalogue plan.",
        "description": "A local plan with a future athlete pass.",
    } | terms))
    if complete:
        MembershipPrice.objects.create(version=version, interval="monthly", amount_minor=45_000)
        MembershipBenefit.objects.create(version=version, kind="athlete_pass", name="Athlete pass", description="Planned feature.")
    return version


class MembershipCatalogueTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actor = operator()
        cls.venue = Venue.objects.create(slug="east", name="East Arena", is_published=True)
        cls.other_venue = Venue.objects.create(slug="west", name="West Arena", is_published=True)
        cls.plan = MembershipPlan.objects.create(slug="community")

    def test_money_interval_and_benefit_validation(self):
        self.assertEqual(connection.vendor, "mysql")
        version = draft(self.plan, 1, complete=False)
        for invalid in (-1, MAX_PRICE_MINOR + 1, 0.2, True):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                MembershipPrice.objects.create(version=version, interval="monthly", amount_minor=invalid)
        for interval, currency in (("weekly", "INR"), ("annual", "USD")):
            with self.subTest(interval=interval, currency=currency), self.assertRaises(ValidationError):
                MembershipPrice.objects.create(version=version, interval=interval, currency=currency, amount_minor=0)
        MembershipPrice.objects.create(version=version, interval="monthly", amount_minor=0)
        for invalid in (
            {"kind": "facility_discount", "discount_bps": None},
            {"kind": "coaching_discount", "discount_bps": 10001},
            {"kind": "coaching_discount", "discount_bps": 100.25},
            {"kind": "facility_discount", "discount_bps": 100, "status": "descriptive"},
            {"kind": "athlete_pass", "discount_bps": 100},
            {"kind": "member_access", "status": "enforceable"},
            {"kind": "unknown"},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                MembershipBenefit.objects.create(version=version, name="Benefit", description="Proposed benefit.", **invalid)
        self.assertEqual(version.prices.get().amount_minor, 0)
        self.assertEqual(version.benefits.count(), 0)

    def test_mysql_constraints_protect_identity_and_state(self):
        first = draft(self.plan, 1)
        second = draft(self.plan, 2)
        with self.assertRaises(ValidationError):
            MembershipPlan.objects.create(slug=self.plan.slug)
        with self.assertRaises(ValidationError):
            draft(self.plan, 1)
        for model, pk, invalid in (
            (MembershipPlanVersion, first.pk, {"state": "published"}),
            (MembershipPrice, first.prices.get().pk, {"amount_minor": -1}),
            (MembershipPrice, first.prices.get().pk, {"interval": "weekly"}),
            (MembershipPrice, first.prices.get().pk, {"currency": "USD"}),
            (MembershipBenefit, first.benefits.get().pk, {"discount_bps": 100}),
            (MembershipBenefit, first.benefits.get().pk, {"status": "enforceable"}),
        ):
            # Check database backstops directly, independently of guarded catalogue writes.
            with self.subTest(invalid=invalid), self.assertRaises(IntegrityError), transaction.atomic():
                model._base_manager.filter(pk=pk).update(**invalid)
        publish_version(first.pk, self.actor)
        with self.assertRaises(IntegrityError), transaction.atomic():
            MembershipPlanVersion._base_manager.filter(pk=second.pk).update(
                state="published", published_at=timezone.now(),
            )
        self.assertEqual(self.plan.versions.filter(state="published").get().pk, first.pk)

    def test_lifecycle_validates_publication_and_preserves_old_contract(self):
        version = draft(self.plan, 1, complete=False)
        with self.assertRaisesMessage(ValidationError, "at least one price and one benefit"):
            publish_version(version.pk, self.actor)
        with self.assertRaises(ValidationError):
            retire_version(version.pk, self.actor)
        next_version = draft(self.plan, 2)
        publish_version(next_version.pk, self.actor)
        replacement = draft(self.plan, 3, venue=self.venue)
        replacement_price = replacement.prices.get()
        replacement_price.amount_minor = 54_321
        replacement_price.save()
        with self.assertRaisesMessage(ValidationError, "Retire the current version"):
            publish_version(replacement.pk, self.actor)
        retire_version(next_version.pk, self.actor)
        publish_version(replacement.pk, self.actor)
        next_version.refresh_from_db()
        replacement.refresh_from_db()
        self.assertEqual(next_version.state, "retired")
        self.assertLessEqual(next_version.retired_at, replacement.published_at)
        self.assertEqual(next_version.prices.get().amount_minor, 45_000)
        self.assertEqual(next_version.benefits.get().name, "Athlete pass")
        self.assertEqual(replacement.prices.get().amount_minor, 54_321)
        with self.assertRaises(ValidationError):
            publish_version(next_version.pk, self.actor)
        retire_version(replacement.pk, self.actor)
        with self.assertRaisesMessage(ValidationError, "Publish a higher version"):
            publish_version(version.pk, self.actor)
        self.assertEqual(LogEntry.objects.filter(user=self.actor).count(), 4)

    def test_published_terms_resist_stale_objects_and_bulk_edits(self):
        version = draft(self.plan, 1, venue=self.venue)
        price, benefit = version.prices.get(), version.benefits.get()
        publish_version(version.pk, self.actor)
        version.name = "Rewritten"
        price.amount_minor = 0
        benefit.name = "Rewritten"
        another = draft(self.plan, 2)
        benefit.version = another
        detached_term = MembershipPrice(pk=price.pk, version=another, interval="annual", amount_minor=1)
        for operation in (
            version.save, version.delete, price.save, price.delete, benefit.save, benefit.delete,
            detached_term.save, detached_term.delete,
            lambda: MembershipPlanVersion.objects.filter(pk=version.pk).update(description="Rewritten"),
            lambda: MembershipPrice.objects.bulk_update([price], ["amount_minor"]),
            lambda: MembershipBenefit.objects.filter(pk=benefit.pk).delete(),
            lambda: MembershipPrice.objects.create(version=version, interval="annual", amount_minor=0),
        ):
            with self.subTest(operation=operation), self.assertRaises(ValidationError):
                operation()
        self.assertEqual(version.prices.get().amount_minor, 45_000)
        self.assertEqual(version.benefits.get().name, "Athlete pass")
        version.refresh_from_db()
        self.assertEqual(version.name, "Community")
        self.assertEqual(version.venue, self.venue)
        # Saving a new object with a populated primary key must not turn into an UPDATE.
        duplicate = MembershipPlan(pk=self.plan.pk, slug="renamed")
        with self.assertRaises(ValidationError):
            duplicate.save()
        detached_version = MembershipPlanVersion(
            pk=version.pk, plan=self.plan, number=3, name="Rewritten", tier="community",
            summary="Rewritten", description="Rewritten draft",
        )
        with self.assertRaises(ValidationError):
            detached_version.save()
        version.refresh_from_db()
        self.assertEqual(version.state, "published")
        self.assertEqual(version.name, "Community")

    def test_public_api_scope_order_filter_pagination_and_read_only_payload(self):
        draft(self.plan, 1)  # Unpublished.
        scoped = MembershipPlan.objects.create(slug="scoped")
        scoped_version = draft(scoped, 1, venue=self.venue, display_order=10, accepts_new_purchases=False)
        broad = MembershipPlan.objects.create(slug="global")
        global_version = draft(broad, 1, display_order=20)
        publish_version(scoped_version.pk, self.actor)
        publish_version(global_version.pk, self.actor)
        url = reverse("membership-plan-list")
        response = self.client.get(url, {"limit": 1, "venue": "east"})
        payload = response.json()
        self.assertEqual(payload["count"], 2)
        self.assertIn("offset=1", payload["next"])
        self.assertEqual([plan["slug"] for plan in payload["plans"]], ["scoped"])
        self.assertEqual(response["Cache-Control"], "no-store")
        item = payload["plans"][0]
        self.assertEqual(item["scope"], {"type": "venue", "venue": {"slug": "east", "name": "East Arena"}})
        self.assertEqual(item["availability"], {"acceptsNewPurchases": False, "checkoutEnabled": False})
        self.assertEqual(item["prices"], [{"interval": "monthly", "currency": "INR", "amountMinor": 45_000}])
        self.assertEqual(item["benefits"], [{
            "kind": "athlete_pass", "status": "planned", "name": "Athlete pass",
            "description": "Planned feature.", "discountBps": None,
        }])
        self.assertNotIn("id", item)
        self.assertNotIn("state", item)
        self.assertEqual(self.client.get(url, {"venue": "west"}).json()["plans"][0]["slug"], "global")
        self.assertEqual(self.client.get(url, {"venue": "missing"}).status_code, 404)
        self.assertEqual(self.client.get(url, {"venue": "/invalid"}).status_code, 400)
        self.assertEqual(self.client.post(url, {}).status_code, 405)
        detail = reverse("membership-plan-detail", args=["scoped"])
        self.assertEqual(self.client.get(detail).json(), item)
        self.assertEqual(self.client.get(detail, {"venue": "west"}).status_code, 404)
        self.assertEqual(self.client.get(reverse("membership-plan-detail", args=["community"])).status_code, 404)
        retire_version(scoped_version.pk, self.actor)
        self.assertEqual(self.client.get(detail).status_code, 404)

    def test_venue_publication_and_production_synthetic_visibility(self):
        hidden = Venue.objects.create(slug="hidden", name="Hidden")
        version = draft(self.plan, 1, venue=hidden)
        with self.assertRaises(ValidationError):
            publish_version(version.pk, self.actor)
        private_venue = Venue.objects.create(slug="demo", name="Demo", is_published=True, is_synthetic=True)
        synthetic = MembershipPlan.objects.create(slug="demo-plan", is_synthetic=True)
        publish_synthetic_fixture(draft(synthetic, 1).pk)
        publish_version(draft(self.plan, 2, venue=private_venue).pk, self.actor)
        live = MembershipPlan.objects.create(slug="real-catalogue")
        publish_version(draft(live, 1).pk, self.actor)
        self.assertEqual(self.client.get(reverse("membership-plan-list")).json()["count"], 3)
        with override_settings(IDENTITY_LOCAL_ENABLED=False):
            api = self.client.get(reverse("membership-plan-list")).json()
            self.assertEqual([plan["slug"] for plan in api["plans"]], ["real-catalogue"])
            with self.assertRaises(PermissionDenied):
                publish_version(draft(live, 2).pk, self.actor)
        private_venue.is_published = False
        private_venue.save()
        self.assertEqual(self.client.get(reverse("membership-plan-detail", args=[self.plan.slug])).status_code, 404)

    def test_admin_authorization_actions_historical_read_and_csrf(self):
        version = draft(self.plan, 1, venue=self.venue)
        member = operator("staff@example.test", is_superuser=False)
        VenueRoleAssignment.objects.create(user=member, venue=self.venue, role="admin", granted_by=self.actor)
        unverified = operator("legacy-admin@example.test", email_verified_at=None)
        change = reverse("admin:memberships_membershipplanversion_change", args=[version.pk])
        listing = reverse("admin:memberships_membershipplanversion_changelist")
        form = {"action": "publish_selected", "_selected_action": str(version.pk)}
        self.assertEqual(self.client.get(change).status_code, 302)
        for blocked in (member, unverified):
            with self.subTest(blocked=blocked):
                self.client.force_login(blocked)
                self.assertEqual(self.client.get(change).status_code, 403)
                self.assertEqual(self.client.post(listing, form).status_code, 403)
                with self.assertRaises(PermissionDenied):
                    publish_version(version.pk, blocked)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.actor)
        self.assertEqual(csrf_client.post(listing, form).status_code, 403)
        self.client.force_login(self.actor)
        self.assertContains(self.client.post(listing, form, follow=True), "Membership version published.")
        self.assertEqual(self.client.post(change, {"name": "Rewritten"}).status_code, 403)
        self.assertContains(self.client.post(listing, form | {"action": "retire_selected"}, follow=True), "Membership version retired.")
        self.assertContains(self.client.get(change), "Athlete pass")
        self.assertEqual(LogEntry.objects.filter(user=self.actor).count(), 2)

    def test_admin_creates_a_draft_with_structured_terms_and_audits_the_edit(self):
        self.client.force_login(self.actor)
        plan_url = reverse("admin:memberships_membershipplan_add")
        self.assertEqual(self.client.post(plan_url, {"slug": "junior"}).status_code, 302)
        plan = MembershipPlan.objects.get(slug="junior")
        version_url = reverse("admin:memberships_membershipplanversion_add")
        form = {
            "plan": plan.pk, "number": 1, "name": "Junior", "tier": "junior",
            "summary": "Provisional catalogue.", "description": "Draft future membership.",
            "appearance": "velocity-blue", "display_order": 20, "venue": self.venue.pk,
            "accepts_new_purchases": "on",
            "prices-TOTAL_FORMS": 1, "prices-INITIAL_FORMS": 0,
            "prices-0-interval": "monthly", "prices-0-currency": "INR", "prices-0-amount_minor": "12345",
            "benefits-TOTAL_FORMS": 1, "benefits-INITIAL_FORMS": 0,
            "benefits-0-kind": "facility_discount", "benefits-0-status": "planned",
            "benefits-0-name": "Facility discount", "benefits-0-description": "Proposed discount.",
            "benefits-0-discount_bps": 175, "benefits-0-display_order": 10,
        }
        response = self.client.post(version_url, form)
        self.assertEqual(response.status_code, 302)
        version = plan.versions.get()
        self.assertEqual(version.state, "draft")
        self.assertEqual(version.prices.get().amount_minor, 12_345)
        self.assertEqual(version.benefits.get().discount_bps, 175)
        self.assertEqual(LogEntry.objects.filter(user=self.actor).count(), 2)

    def test_seed_repeats_without_rewriting_or_reactivating_previous_terms(self):
        Venue.objects.create(slug="demo-velocity-arena", name="Velocity Arena Demo", is_published=True, is_synthetic=True)
        call_command("seed_demo_memberships", stdout=StringIO())
        response = self.client.get(reverse("membership-plan-list")).json()
        self.assertEqual([plan["slug"] for plan in response["plans"]], ["silver", "gold", "platinum"])
        self.assertEqual([[price["amountMinor"] for price in plan["prices"]] for plan in response["plans"]],
                         [[99_900, 999_900], [199_900, 1_999_900], [349_900, 3_499_900]])
        self.assertTrue(all(plan["isSynthetic"] for plan in response["plans"]))
        original = MembershipPlanVersion.objects.get(plan__slug="silver")
        retire_version(original.pk, self.actor)
        output = StringIO()
        call_command("seed_demo_memberships", stdout=output)
        self.assertIn("Published 0", output.getvalue())
        self.assertEqual(MembershipPlanVersion.objects.get(pk=original.pk).state, "retired")
        self.assertEqual(MembershipPrice.objects.count(), 6)
        self.assertEqual(MembershipBenefit.objects.count(), 15)
        with override_settings(IDENTITY_LOCAL_ENABLED=False), self.assertRaises(CommandError):
            call_command("seed_demo_memberships", stdout=StringIO())

    def test_seed_slug_collision_preserves_non_synthetic_catalogue(self):
        Venue.objects.create(slug="demo-velocity-arena", name="Demo", is_published=True, is_synthetic=True)
        real_plan = MembershipPlan.objects.create(slug="gold")
        with self.assertRaises(CommandError):
            call_command("seed_demo_memberships", stdout=StringIO())
        self.assertFalse(MembershipPlan.objects.filter(slug="silver").exists())
        self.assertFalse(MembershipPlan.objects.get(pk=real_plan.pk).is_synthetic)


class MembershipPublicationRaceTests(TransactionTestCase):
    def test_two_publication_requests_have_one_current_version_and_one_audit_entry(self):
        self.assertEqual(connection.vendor, "mysql")
        actors = [operator(), operator("second-operator@example.test")]
        plan = MembershipPlan.objects.create(slug="race")
        versions = [draft(plan, 1), draft(plan, 2)]
        barrier = Barrier(2, timeout=8)

        def publish(version_id, actor):
            def synchronize(execute, sql, params, many, context):
                if "memberships_membershipplan" in sql and "FOR UPDATE" in sql:
                    barrier.wait()
                return execute(sql, params, many, context)

            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT CONNECTION_ID()")
                    connection_id = cursor.fetchone()[0]
                try:
                    with connection.execute_wrapper(synchronize):
                        publish_version(version_id, actor)
                    return connection_id, "published"
                except ValidationError:
                    return connection_id, "rejected"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(publish, version.pk, actor) for version, actor in zip(versions, actors)]
            results = [future.result(timeout=15) for future in futures]
        self.assertEqual(len({connection_id for connection_id, _ in results}), 2)
        self.assertEqual(sorted(outcome for _, outcome in results), ["published", "rejected"])
        self.assertEqual(plan.versions.filter(state="published").count(), 1)
        self.assertEqual(LogEntry.objects.filter(user__in=actors).count(), 1)

    def test_stale_price_edit_waits_for_publication_and_cannot_mutate_terms(self):
        actor = operator()
        plan = MembershipPlan.objects.create(slug="race")
        version = draft(plan, 1)
        price = version.prices.get()
        at_lock = Event()

        def edit():
            def observe(execute, sql, params, many, context):
                if "FOR UPDATE" in sql:
                    at_lock.set()
                return execute(sql, params, many, context)

            try:
                with connection.execute_wrapper(observe):
                    candidate = MembershipPrice.objects.get(pk=price.pk)
                    candidate.amount_minor = 99
                    with self.assertRaisesMessage(ValidationError, "only be edited on a draft"):
                        candidate.save()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                MembershipPlan.objects.select_for_update().get(pk=plan.pk)
                worker = pool.submit(edit)
                self.assertTrue(at_lock.wait(8))
                publish_version(version.pk, actor)
            worker.result(timeout=15)
        price.refresh_from_db()
        self.assertEqual(price.amount_minor, 45_000)
