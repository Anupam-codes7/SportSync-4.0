from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from .models import TaxProfile
from .service import create_lead
from .test_payments import PaymentSetup


@override_settings(IDENTITY_LOCAL_ENABLED=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class WorkspaceTests(PaymentSetup, TestCase):
    def setUp(self):
        self.create_synthetic_records()

    def test_exact_customer_lookup_requires_a_venue_relationship_and_csrf(self):
        self.order()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.maker)
        csrf = client.get("/api/v1/auth/session/").json()["csrfToken"]
        url = "/api/v1/sales/customers/lookup/"
        data = {"email": self.owner.email, "venueSlug": self.venue.slug}
        self.assertEqual(client.post(url, data, content_type="application/json").status_code, 403)
        response = client.post(url, data, content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.json(), {"customer": {"id": self.owner.pk, "email": self.owner.email, "name": "Test User"}})
        for fields in ({"email": self.stranger.email}, {"venueSlug": self.other_venue.slug}):
            response = client.post(url, data | fields, content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
            self.assertEqual(response.status_code, 404)

    def test_staff_details_and_maker_projection_follow_order_scope(self):
        order = self.order()
        lead = create_lead(actor_id=self.seller.pk, venue_slug=self.venue.slug, customer_id=self.owner.pk)
        payment, _ = self.record(order, self.maker, staff=True, method="cash")
        order_url = f"/api/v1/sales/orders/{order.reference}/"
        lead_url = f"/api/v1/sales/leads/{lead.reference}/"
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(lead_url).json()["lead"]["reference"], lead.reference)
        self.assertEqual(self.client.get(order_url).json()["order"]["reference"], order.reference)
        self.assertEqual(self.client.get(order_url + "payments/").json()["payments"][0]["recordedBy"]["id"], self.maker.pk)
        lookup = f"/api/v1/sales/payments/?reference={payment.reference}"
        self.assertEqual(self.client.get(lookup).json()["payments"][0]["venueSlug"], self.venue.slug)
        self.client.force_login(self.remote)
        self.assertEqual(self.client.get(order_url).status_code, 404)
        self.assertEqual(self.client.get(lead_url).status_code, 404)
        self.assertEqual(self.client.get(order_url + "payments/").status_code, 404)
        self.assertEqual(self.client.get(lookup).json()["payments"], [])
        self.client.force_login(self.owner)
        payload = self.client.get(f"/api/v1/orders/{order.reference}/payments/").json()["payments"][0]
        self.assertNotIn("recordedBy", payload)
        self.assertNotIn("maskedEvidenceReference", payload)

    def test_checkout_availability_tracks_synthetic_tax_profile(self):
        from .tax import retire_tax_profile

        plan_url = f"/api/v1/membership-plans/{self.plan.slug}/?venue={self.venue.slug}"
        self.assertTrue(self.client.get(plan_url).json()["availability"]["checkoutEnabled"])
        retire_tax_profile(self.profile.pk, self.operator)
        self.assertFalse(self.client.get(plan_url).json()["availability"]["checkoutEnabled"])
        call_command("seed_demo_checkout")
        call_command("seed_demo_checkout")
        self.assertEqual(TaxProfile.objects.filter(state="published").count(), 1)
        self.assertTrue(self.client.get(plan_url).json()["availability"]["checkoutEnabled"])
        with override_settings(IDENTITY_LOCAL_ENABLED=False):
            self.assertEqual(self.client.get(plan_url).status_code, 404)
