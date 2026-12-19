import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core import mail
from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from google.auth import crypt, jwt
from google.auth.exceptions import TransportError

from .models import EmailProof, ExternalIdentity, GoogleChallenge, User, VenueRoleAssignment
from .tests import Browser, NEW_PASSWORD, PASSWORD, PREFIX
from catalogue.models import Venue


CLIENT_ID = "fixture.apps.googleusercontent.com"
HOST = "localhost:4174"
ORIGIN = "http://" + HOST


class GoogleFixtures:
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Local Google test fixture")])
        now = timezone.now()
        certificate = (
            x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=1)).sign(key, hashes.SHA256())
        )
        cls.signer = crypt.RSASigner(key, "fixture-key")
        data = json.dumps({"fixture-key": certificate.public_bytes(serialization.Encoding.PEM).decode()}).encode()
        cls.enterClassContext(patch(
            "accounts.google_credentials.google_certs", return_value=SimpleNamespace(status=200, data=data)
        ))

    def browser(self):
        return Browser(HTTP_HOST=HOST, HTTP_ORIGIN=ORIGIN)

    def nonce(self, browser, intent="sign_in"):
        response = browser.write("google/challenge/", {"intent": intent})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["nonce"]

    def credential(self, challenge_nonce, **claims):
        now = int(time.time())
        payload = {
            "sub": "google-subject", "nonce": challenge_nonce, "aud": CLIENT_ID, "iss": "https://accounts.google.com",
            "iat": now - 10, "exp": now + 300, "email": "athlete@gmail.com", "email_verified": True,
        }
        return jwt.encode(self.signer, payload | claims).decode()

    def google_session(self, browser, *, intent="sign_in", **claims):
        token = self.credential(self.nonce(browser, intent), **claims)
        response = browser.write("google/sign-in/", {"credential": token})
        if response.status_code == 200:
            browser.csrf = response.json()["csrfToken"]
        return response

    def mail_token(self):
        link = next(line for line in mail.outbox[-1].body.splitlines() if line.startswith("http"))
        return parse_qs(urlsplit(link).fragment)


@override_settings(GOOGLE_DEV_CLIENT_ID=CLIENT_ID, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class GoogleTests(GoogleFixtures, TestCase):
    def test_verified_google_creates_customer_and_changes_in_email_do_not_rekey_it(self):
        browser = self.browser()
        self.assertEqual(browser.refresh().json()["googleClientId"], CLIENT_ID)
        nonce = self.nonce(browser)
        old_session = browser.client.session.session_key
        token = self.credential(nonce, role="admin", is_superuser=True, hd="club.example.test",
                                given_name="Asha", family_name="Rao")
        result = browser.write("google/sign-in/", {"credential": token})
        self.assertEqual(result.status_code, 200)
        data = result.json()["user"]
        self.assertTrue(data["emailVerified"] and data["googleLinked"])
        self.assertFalse(data["isPlatformSuperadmin"])
        self.assertEqual(data["venueRoles"], [])
        self.assertEqual((data["firstName"], data["lastName"]), ("Asha", "Rao"))
        access = result.json()["accessToken"]
        bearer = self.browser().client.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(bearer.json()["user"]["id"], data["id"])
        self.assertNotEqual(old_session, browser.client.session.session_key)
        self.assertNotIn(token, result.content.decode())
        self.assertNotIn(token, repr(dict(browser.client.session.items())))
        user = User.objects.get(pk=data["id"])
        self.assertFalse(user.has_usable_password() or user.is_staff)
        self.assertEqual(ExternalIdentity.objects.get().subject, "google-subject")
        self.assertFalse(GoogleChallenge.objects.exists())
        self.assertEqual(self.google_session(self.browser(), email="changed@example.test", email_verified=False).status_code, 401)
        renewed = self.google_session(self.browser(), email="changed@example.test", email_verified=True)
        self.assertEqual(renewed.status_code, 200)
        self.assertEqual(renewed.json()["user"]["email"], "athlete@gmail.com")
        self.assertEqual(User.objects.count(), 1)
        Venue.objects.create(name="Private venue", slug="private")
        self.assertEqual(browser.client.get(PREFIX + "venues/private/access/").status_code, 404)

    def test_verifier_rejects_signature_audience_issuer_expiry_and_replay(self):
        browser = self.browser()
        nonce = self.nonce(browser)
        valid = self.credential(nonce)
        header, payload, signature = valid.split(".")
        tampered = ".".join((header, payload, ("A" if signature[0] != "A" else "B") + signature[1:]))
        credentials = [
            tampered, self.credential(nonce, aud="other-client"), self.credential(nonce, iss="https://other.test"),
            self.credential(nonce, exp=int(time.time()) - 1), self.credential(nonce, nonce="wrong"),
            self.credential(nonce, azp="other-client"),
        ]
        for index, credential in enumerate(credentials):
            with self.subTest(case=index):
                response = browser.write("google/sign-in/", {"credential": credential})
                self.assertEqual(response.status_code, 401)
                self.assertNotIn(credential, response.content.decode())
        self.assertFalse(User.objects.exists())
        self.assertEqual(browser.write("google/sign-in/", {"credential": valid}).status_code, 200)
        browser.refresh()
        browser.write("logout/", {})
        browser.refresh()
        self.nonce(browser)
        self.assertEqual(browser.write("google/sign-in/", {"credential": valid}).status_code, 401)

    def test_challenge_expiry_browser_binding_intent_csrf_and_provider_outage(self):
        browser = self.browser()
        nonce = self.nonce(browser)
        credential = self.credential(nonce)
        other = self.browser()
        self.nonce(other)
        self.assertEqual(other.write("google/sign-in/", {"credential": credential}).status_code, 401)
        self.assertEqual(browser.write("google/sign-in/", {"credential": credential}, csrf=False).status_code, 403)
        self.assertEqual(browser.write("google/sign-in/", {"credential": credential}, HTTP_ORIGIN="https://other.test").status_code, 403)
        self.assertEqual(browser.write("google/verify-email/", {"credential": credential, "token": "fixture"}).status_code, 401)
        with patch("accounts.google_credentials.google_certs", side_effect=TransportError("fixture failure")):
            self.assertEqual(browser.write("google/sign-in/", {"credential": credential}).status_code, 503)
        GoogleChallenge.objects.update(expires_at=timezone.now())
        self.assertEqual(browser.write("google/sign-in/", {"credential": credential}).status_code, 401)
        self.assertFalse(User.objects.exists())

    def test_collision_never_links_and_privileged_and_suspended_accounts_are_denied(self):
        existing = User.objects.create_user("athlete@gmail.com", PASSWORD, email_verified_at=timezone.now())
        browser = self.browser()
        self.assertEqual(self.google_session(browser).status_code, 409)
        self.assertFalse(ExternalIdentity.objects.exists())
        ExternalIdentity.objects.create(user=existing, provider="google", subject="google-subject")
        existing.is_active = False
        existing.save(update_fields=["is_active"])
        self.assertEqual(self.google_session(browser).status_code, 403)
        existing.is_active = True
        existing.is_staff = True
        existing.save(update_fields=["is_active", "is_staff"])
        self.assertEqual(self.google_session(browser).status_code, 403)
        browser.login(existing.email)
        self.assertEqual(browser.write("google/challenge/", {"intent": "link"}).status_code, 403)

    @override_settings(PRIVILEGED_MFA_REQUIRED=True)
    def test_previously_linked_privileged_account_must_complete_mfa_after_google(self):
        from .models import ApiGrant

        user = User.objects.create_superuser("athlete@gmail.com", PASSWORD, email_verified_at=timezone.now())
        ExternalIdentity.objects.create(user=user, provider="google", subject="google-subject")
        browser = self.browser()
        response = self.google_session(browser)
        self.assertEqual(response.json()["code"], "mfa_required")
        self.assertFalse(ApiGrant.objects.filter(user=user).exists())
        self.assertEqual(browser.client.get("/api/auth/me/").status_code, 403)

    @override_settings(DEBUG=False, IDENTITY_LOCAL_ENABLED=False, IDENTITY_PRODUCTION_ENABLED=True,
                       GOOGLE_PROD_CLIENT_ID="example-client", PRODUCTION_API_HOST="api.example.test",
                       IDENTITY_APP_ORIGIN="https://public.example.test", ALLOWED_HOSTS=["api.example.test", "public.example.test"])
    def test_production_client_requires_enabled_https_api_ingress(self):
        from django.test import RequestFactory
        from .google_credentials import google_client_id

        factory = RequestFactory()
        self.assertEqual(google_client_id(factory.get("/", secure=True, HTTP_HOST="api.example.test")), "example-client")
        self.assertIsNone(google_client_id(factory.get("/", HTTP_HOST="api.example.test")))
        self.assertIsNone(google_client_id(factory.get("/", secure=True, HTTP_HOST="public.example.test")))
        with override_settings(IDENTITY_PRODUCTION_ENABLED=False):
            self.assertIsNone(google_client_id(factory.get("/", secure=True, HTTP_HOST="api.example.test")))

    def test_link_requires_password_and_confirmation_and_unlink_revokes_other_sessions(self):
        user = User.objects.create_user("existing@example.test", PASSWORD, email_verified_at=timezone.now())
        browser = self.browser()
        browser.login(user.email)
        self.assertEqual(browser.write("google/challenge/", {"intent": "link"}).status_code, 403)
        self.assertEqual(browser.write("reauthenticate/", {"password": PASSWORD}).status_code, 204)
        nonce = self.nonce(browser, "link")
        token = self.credential(nonce)
        self.assertEqual(browser.write("google/link/", {"credential": token, "confirm": False}).status_code, 400)
        self.assertEqual(browser.write("google/link/", {"credential": token, "confirm": True}).status_code, 204)
        self.assertTrue(browser.refresh().json()["user"]["googleLinked"])
        self.assertEqual(browser.write("google/unlink/", {}).status_code, 403)
        secondary = self.browser()
        self.assertEqual(self.google_session(secondary).status_code, 200)
        browser.write("reauthenticate/", {"password": PASSWORD})
        self.assertEqual(browser.write("google/unlink/", {}).status_code, 204)
        self.assertIsNone(secondary.refresh().json()["user"])
        self.assertFalse(browser.refresh().json()["user"]["googleLinked"])
        self.assertFalse(ExternalIdentity.objects.exists())
        self.assertTrue(User.objects.get(pk=user.pk).check_password(PASSWORD))

    def test_expired_fresh_password_proof_blocks_google_link(self):
        user = User.objects.create_user("client@example.test", PASSWORD, email_verified_at=timezone.now())
        browser = self.browser()
        browser.login(user.email)
        browser.write("reauthenticate/", {"password": PASSWORD})
        credential = self.credential(self.nonce(browser, "link"))
        session = browser.client.session
        session["identity_fresh_until"] = int(time.time()) - 1
        session.save()
        response = browser.write("google/link/", {"credential": credential, "confirm": True})
        self.assertEqual(response.json()["code"], "fresh_proof_required")
        self.assertFalse(ExternalIdentity.objects.exists())

    def test_third_party_email_and_password_addition_require_mailbox_proof(self):
        browser = self.browser()
        email = "athlete@example.test"
        self.assertEqual(self.google_session(browser, email=email, email_verified=False).status_code, 401)
        self.assertEqual(self.google_session(browser, email=email).json(), {"status": "verification_required"})
        self.assertFalse(User.objects.exists())
        proof = self.mail_token()["token"][0]
        verified = self.browser()
        forged = self.credential(self.nonce(verified, "verify_email"), sub="other-subject", email=email)
        self.assertEqual(verified.write("google/verify-email/", {"token": proof, "credential": forged}).status_code, 400)
        credential = self.credential(self.nonce(verified, "verify_email"), email=email)
        response = verified.write("google/verify-email/", {"token": proof, "credential": credential})
        self.assertEqual(response.status_code, 200)
        verified.csrf = response.json()["csrfToken"]
        self.assertEqual(EmailProof.objects.filter(consumed_at__isnull=False).count(), 1)
        self.assertEqual(verified.write("google/unlink/", {}).json()["code"], "password_required")
        add_credential = self.credential(self.nonce(verified, "add_password"), email=email)
        self.assertEqual(verified.write("password/add/start/", {"credential": add_credential}).status_code, 202)
        password_proof = self.mail_token()["passwordToken"][0]
        fields = {"token": password_proof, "newPassword": NEW_PASSWORD}
        other = User.objects.create_user("other@example.test", PASSWORD, email_verified_at=timezone.now())
        other_browser = self.browser()
        other_browser.login(other.email)
        self.assertEqual(other_browser.write("password/add/complete/", fields).json()["code"], "invalid_proof")
        self.assertEqual(verified.write("password/add/complete/", fields).status_code, 204)
        self.assertEqual(verified.write("password/add/complete/", fields).status_code, 400)
        self.assertTrue(User.objects.get(email=email).check_password(NEW_PASSWORD))
        self.assertEqual(verified.write("reauthenticate/", {"password": NEW_PASSWORD}).status_code, 204)
        self.assertEqual(verified.write("google/unlink/", {}).status_code, 204)
        self.assertEqual(self.browser().login(email, NEW_PASSWORD).status_code, 200)

    def test_config_origin_and_rate_limit(self):
        fallback = Browser()
        self.assertIsNone(fallback.refresh().json()["googleClientId"])
        self.assertEqual(fallback.write("google/challenge/", {"intent": "sign_in"}).status_code, 503)
        browser = self.browser()
        for _ in range(12):
            self.assertEqual(self.google_session(browser, email_verified=False).status_code, 401)
        response = self.google_session(browser, email_verified=False)
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response)

    def test_venue_staff_cannot_link_and_existing_subject_cannot_be_stolen(self):
        actor = User.objects.create_superuser("ops@example.test", PASSWORD, email_verified_at=timezone.now())
        user = User.objects.create_user("coach@example.test", PASSWORD, email_verified_at=timezone.now())
        venue = Venue.objects.create(name="East", slug="east")
        VenueRoleAssignment.objects.create(user=user, venue=venue, role="coach", granted_by=actor)
        ExternalIdentity.objects.create(user=actor, provider="google", subject="google-subject")
        browser = self.browser()
        browser.login(user.email)
        self.assertEqual(browser.write("google/challenge/", {"intent": "link"}).status_code, 403)
        browser.write("logout/", {})
        browser.refresh()
        client = User.objects.create_user("client@example.test", PASSWORD, email_verified_at=timezone.now())
        browser.login(client.email)
        browser.write("reauthenticate/", {"password": PASSWORD})
        token = self.credential(self.nonce(browser, "link"))
        self.assertEqual(browser.write("google/link/", {"credential": token, "confirm": True}).status_code, 409)
        self.assertEqual(ExternalIdentity.objects.get().user_id, actor.pk)


@override_settings(GOOGLE_DEV_CLIENT_ID=CLIENT_ID)
class GoogleConcurrencyTests(GoogleFixtures, TransactionTestCase):
    def race(self, callback, browsers):
        barrier = Barrier(2, timeout=10)

        def work(browser):
            try:
                barrier.wait()
                return callback(browser)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            return sorted(workers.map(work, browsers))

    def test_concurrent_enrolment_writes_one_account_and_identity(self):
        browsers = [self.browser(), self.browser()]
        tokens = {browser: self.credential(self.nonce(browser)) for browser in browsers}
        results = self.race(
            lambda browser: browser.write("google/sign-in/", {"credential": tokens[browser]}).status_code,
            browsers,
        )
        self.assertEqual(results, [200, 200])
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(ExternalIdentity.objects.count(), 1)

    def test_concurrent_links_cannot_assign_one_subject_to_two_accounts(self):
        tokens = {}
        for number in range(2):
            browser = self.browser()
            user = User.objects.create_user(f"client{number}@example.test", PASSWORD, email_verified_at=timezone.now())
            browser.login(user.email)
            browser.write("reauthenticate/", {"password": PASSWORD})
            tokens[browser] = self.credential(self.nonce(browser, "link"))
        results = self.race(
            lambda browser: browser.write("google/link/", {
                "credential": tokens[browser], "confirm": True,
            }).status_code, list(tokens),
        )
        self.assertEqual(results, [204, 409])
        self.assertEqual(ExternalIdentity.objects.count(), 1)

    def test_same_nonce_cannot_create_two_sessions(self):
        first, second = self.browser(), self.browser()
        token = self.credential(self.nonce(first))
        second.client.cookies = first.client.cookies.copy()
        second.csrf = first.csrf
        results = self.race(
            lambda browser: browser.write("google/sign-in/", {"credential": token}).status_code, [first, second]
        )
        self.assertEqual(results, [200, 401])
        self.assertEqual(User.objects.count(), 1)
