import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from unittest.mock import patch

from django.conf import settings
from django.contrib.admin.models import LogEntry
from django.contrib.sessions.models import Session
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, close_old_connections, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from catalogue.models import Venue

from .models import EmailProof, ExternalIdentity, User, VenueRoleAssignment
from .proofs import proof_digest
from .security import CUSTOMER_AGE, FRESH_PROOF_AGE, PRIVILEGED_AGE, PRIVILEGED_IDLE


PASSWORD = "Stadium-lantern-v3"
NEW_PASSWORD = "Different-pavilion-82"
PREFIX = "/api/v1/auth/"


class Browser:
    def __init__(self, **defaults):
        self.client = Client(enforce_csrf_checks=True, **defaults)
        self.refresh()

    def refresh(self):
        response = self.client.get(PREFIX + "session/")
        self.csrf = response.json()["csrfToken"]
        return response

    def write(self, route, data, *, method="post", csrf=True, **extra):
        headers = {"HTTP_X_CSRFTOKEN": self.csrf} if csrf else {}
        return getattr(self.client, method)(
            PREFIX + route, json.dumps(data), content_type="application/json", **(headers | extra)
        )

    def login(self, email, password=PASSWORD):
        response = self.write("login/", {"email": email, "password": password})
        if response.status_code == 200:
            self.csrf = response.json()["csrfToken"]
        return response


def latest_token():
    return re.search(r"token=([\w-]+)", mail.outbox[-1].body)[1]


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class IdentityTests(TestCase):
    def setUp(self):
        self.browser = Browser()
        self.customer = User.objects.create_user(
            "client@example.test", PASSWORD, email_verified_at=timezone.now()
        )

    def test_registration_is_email_first_and_duplicate_responses_are_generic(self):
        new_email = "new@example.test"
        first = self.browser.write("register/", {"email": " NEW@Example.Test "})
        self.assertEqual(first.status_code, 202)
        self.assertFalse(User.objects.filter(email=new_email).exists())
        token = latest_token()
        proof = EmailProof.objects.get()
        self.assertEqual(proof.pk, proof_digest(token))
        self.assertNotIn(token, repr(proof.__dict__))
        self.assertEqual(proof.email, new_email)
        self.assertGreater(proof.expires_at - timezone.now(), timedelta(hours=23))
        self.assertEqual(self.browser.write("email/verify/", {"token": token, "password": "123"}).status_code, 400)
        payload = {"token": token, "password": PASSWORD, "firstName": " Ada "}
        self.assertEqual(self.browser.write("email/verify/", payload).status_code, 204)
        self.assertEqual(self.browser.write("email/verify/", payload).json()["code"], "invalid_proof")
        duplicate = self.browser.write("register/", {"email": new_email})
        self.assertEqual((duplicate.status_code, duplicate.content), (first.status_code, first.content))
        self.assertEqual(len(mail.outbox), 1)
        user = User.objects.get(email=new_email)
        self.assertTrue(user.email_verified_at)
        self.assertEqual(user.first_name, "Ada")
        self.assertFalse(user.is_staff or user.is_superuser or user.venue_roles.exists())

    def test_expired_verification_and_legacy_verification_requires_both_proofs(self):
        user = User.objects.create_user("legacy@example.test", PASSWORD)
        self.assertFalse(user.email_verified_at)
        self.browser.write("email/resend/", {"email": user.email})
        old_token = latest_token()
        EmailProof.objects.filter(pk=proof_digest(old_token)).update(expires_at=timezone.now())
        self.assertEqual(self.browser.write("email/verify/", {"token": old_token, "password": PASSWORD}).status_code, 400)
        self.assertEqual(self.browser.login(user.email).json()["user"]["status"], "pending_verification")
        self.assertEqual(self.browser.client.get(PREFIX + "profile/").status_code, 403)
        self.browser.write("email/resend/", {"email": user.email})
        token = latest_token()
        self.assertEqual(self.browser.write("email/verify/", {"token": token, "password": "wrong"}).status_code, 401)
        self.assertEqual(self.browser.write("email/verify/", {"token": token, "password": PASSWORD}).status_code, 204)
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))
        self.assertTrue(user.email_verified_at)

    def test_mysql_collation_cannot_login_or_deliver_to_an_equivalent_other_address(self):
        user = User.objects.create_user("café@example.test", PASSWORD, email_verified_at=timezone.now())
        self.assertEqual(User.objects.get(email="cafe@example.test").pk, user.pk)
        self.assertEqual(self.browser.login("cafe@example.test").status_code, 401)
        self.assertEqual(self.browser.write("register/", {"email": "cafe@example.test"}).status_code, 202)
        self.assertEqual(self.browser.write("password/forgot/", {"email": "cafe@example.test"}).status_code, 202)
        self.assertEqual(len(mail.outbox), 0)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("cafe@example.test", PASSWORD)

    def test_session_rotation_logout_and_csrf(self):
        client = self.browser.client
        original_session = client.session
        original_session["anonymous"] = True
        original_session.save()
        client.cookies[settings.SESSION_COOKIE_NAME] = original_session.session_key
        data = {"email": self.customer.email, "password": PASSWORD}
        missing = self.browser.write("login/", data, csrf=False)
        self.assertEqual(missing.json()["code"], "csrf_failed")
        self.assertEqual(self.browser.write("login/", data, HTTP_X_CSRFTOKEN="invalid").status_code, 403)
        self.assertEqual(self.browser.write("login/", data, HTTP_ORIGIN="https://other.example").status_code, 403)
        old_csrf = self.browser.csrf
        logged_in = self.browser.login(" Client@Example.Test ")
        self.assertEqual(logged_in.status_code, 200)
        self.assertNotEqual(self.browser.csrf, old_csrf)
        self.assertNotEqual(client.session.session_key, original_session.session_key)
        self.assertFalse(Session.objects.filter(pk=original_session.session_key).exists())
        self.assertTrue(logged_in.cookies[settings.SESSION_COOKIE_NAME]["httponly"])
        self.assertEqual(logged_in.cookies[settings.SESSION_COOKIE_NAME]["samesite"], "Lax")
        self.assertIn("no-store", logged_in["Cache-Control"])
        self.assertEqual(self.browser.write("logout/", {}, HTTP_X_CSRFTOKEN=old_csrf).status_code, 403)
        authenticated_session = client.session.session_key
        self.assertEqual(self.browser.login(self.customer.email).status_code, 200)
        self.assertFalse(Session.objects.filter(pk=authenticated_session).exists())
        current = client.session.session_key
        self.assertEqual(self.browser.write("logout/", {}).status_code, 204)
        self.assertFalse(Session.objects.filter(pk=current).exists())
        self.assertIsNone(self.browser.refresh().json()["user"])

    def test_profile_is_self_only_and_exposes_no_auth_secrets(self):
        self.assertEqual(self.browser.client.get(PREFIX + "profile/").status_code, 401)
        self.assertEqual(self.browser.login(self.customer.email, "wrong").json()["code"], "invalid_credentials")
        unknown = self.browser.login("unknown@example.test")
        suspended = User.objects.create_user("suspended@example.test", PASSWORD, is_active=False)
        self.assertEqual(self.browser.login(suspended.email).json(), unknown.json())
        self.browser.login(self.customer.email)
        response = self.browser.write("profile/", {"firstName": "Asha"}, method="patch")
        self.assertEqual(response.json()["user"]["firstName"], "Asha")
        self.assertEqual(set(response.json()["user"]), {
            "id", "email", "firstName", "lastName", "emailVerified", "status", "venueRoles", "isPlatformSuperadmin",
            "googleLinked", "canActAsAthlete", "hasClubWorkspace",
        })
        self.assertTrue(response.json()["user"]["canActAsAthlete"])
        self.assertFalse(response.json()["user"]["hasClubWorkspace"])
        for update in ({"isStaff": True}, {"email": "other@example.test"}, {"venueRoles": ["admin"]}):
            self.assertEqual(self.browser.write("profile/", update, method="patch").status_code, 400)
        self.assertEqual(self.browser.write("register/", {"email": "evil@example.test", "role": "admin"}).status_code, 400)
        User.objects.filter(pk=self.customer.pk).update(is_active=False)
        self.assertEqual(self.browser.client.get(PREFIX + "profile/").status_code, 401)

    def test_password_reset_expiry_replay_and_session_invalidation(self):
        self.browser.login(self.customer.email)
        self.assertEqual(self.browser.write("password/forgot/", {"email": "nobody@example.test"}).status_code, 202)
        self.assertEqual(len(mail.outbox), 0)
        self.browser.write("password/forgot/", {"email": self.customer.email})
        old_token = latest_token()
        proof = EmailProof.objects.get(pk=proof_digest(old_token))
        self.assertGreater(proof.expires_at - timezone.now(), timedelta(minutes=29))
        EmailProof.objects.filter(pk=proof.pk).update(expires_at=timezone.now())
        payload = {"uid": str(self.customer.pk), "token": old_token, "newPassword": NEW_PASSWORD}
        self.assertEqual(self.browser.write("password/reset/", payload).json()["code"], "invalid_proof")
        self.browser.write("password/forgot/", {"email": self.customer.email})
        payload["token"] = latest_token()
        self.browser.write("password/forgot/", {"email": self.customer.email})
        another_token = latest_token()
        resetter = Browser()
        self.assertEqual(resetter.write("password/reset/", payload).status_code, 204)
        self.assertEqual(resetter.write("password/reset/", payload).json()["code"], "invalid_proof")
        self.assertEqual(resetter.write("password/reset/", payload | {"token": another_token}).status_code, 400)
        self.assertEqual(self.browser.client.get(PREFIX + "profile/").status_code, 401)
        self.assertEqual(resetter.login(self.customer.email, NEW_PASSWORD).status_code, 200)

    def test_rate_limits_apply_per_account_and_ip_even_for_unknown_accounts(self):
        for _ in range(8):
            self.assertEqual(self.browser.login("nobody@example.test", "wrong").status_code, 401)
        result = self.browser.write("login/", {"email": "NOBODY@example.test", "password": "wrong"}, REMOTE_ADDR="192.0.2.13")
        self.assertEqual(result.status_code, 429)
        self.assertGreater(int(result["Retry-After"]), 0)
        for index in range(30):
            self.assertEqual(self.browser.write("password/forgot/", {"email": f"x{index}@example.test"}).status_code, 202)
        self.assertEqual(self.browser.write("password/forgot/", {"email": "another@example.test"}).status_code, 429)
        self.assertEqual(len(mail.outbox), 0)

    def test_mail_failure_preserves_generic_response_and_discards_proof(self):
        with patch("accounts.proofs.send_mail", side_effect=OSError("private delivery details")):
            with self.assertLogs("accounts.proofs", level="WARNING") as captured:
                response = self.browser.write("password/forgot/", {"email": self.customer.email})
        self.assertEqual((response.status_code, response.content), (202, b""))
        self.assertEqual(captured.output, ["WARNING:accounts.proofs:Identity email could not be delivered."])
        self.assertFalse(EmailProof.objects.exists())

    @override_settings(DEBUG=True)
    def test_unexpected_auth_failure_has_no_debug_details(self):
        with patch("accounts.views.authenticate", side_effect=RuntimeError("private failure detail")):
            with self.assertLogs("accounts.security", level="ERROR") as captured:
                response = self.browser.login(self.customer.email, "fixture-sensitive-password")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["code"], "identity_unavailable")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(captured.output, ["ERROR:accounts.security:Identity request failed (RuntimeError)."])
        self.assertNotContains(response, "fixture-sensitive-password", status_code=503)
        self.assertNotContains(response, "private failure detail", status_code=503)

    def test_profile_changes_require_csrf_and_reject_unverified_accounts(self):
        unverified = User.objects.create_user("pending@example.test", PASSWORD)
        self.browser.login(unverified.email)
        result = self.browser.write("profile/", {"firstName": "Changed"}, method="patch")
        self.assertEqual(result.json()["code"], "verification_required")
        self.browser.login(self.customer.email)
        result = self.browser.write("profile/", {"firstName": "Changed"}, method="patch", csrf=False)
        self.assertEqual(result.json()["code"], "csrf_failed")
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.first_name, "")

    def test_venue_scope_grant_revoke_and_controlled_provisioning(self):
        venue = Venue.objects.create(name="East", slug="east")
        Venue.objects.create(name="West", slug="west")
        actor = User.objects.create_superuser("operator@example.test", PASSWORD, email_verified_at=timezone.now())
        output = StringIO()
        options = {"user": self.customer.pk, "venue": venue.slug, "role": "coach", "stdout": output}
        self.browser.login(self.customer.email)
        with self.assertRaises(CommandError):
            call_command("provision_identity", "grant", actor=self.customer.pk, confirm_identity=True, **options)
        call_command("provision_identity", "grant", actor=actor.pk, confirm_identity=True, **options)
        self.assertIsNone(self.browser.refresh().json()["user"])
        response = self.browser.login(self.customer.email)
        self.assertEqual(response.json()["user"]["venueRoles"], [{"venueSlug": "east", "role": "coach"}])
        self.assertFalse(response.json()["user"]["isPlatformSuperadmin"])
        client = self.browser.client
        self.assertEqual(client.get(PREFIX + "venues/east/access/").json()["roles"], ["coach"])
        self.assertEqual(client.get(PREFIX + "venues/west/access/").status_code, 404)
        self.assertEqual(client.get("/admin/").status_code, 302)
        self.browser.write("password/forgot/", {"email": self.customer.email})
        self.assertEqual(len(mail.outbox), 0)
        call_command("provision_identity", "revoke", actor=actor.pk, **options)
        self.assertEqual(client.get(PREFIX + "venues/east/access/").status_code, 401)
        grant = VenueRoleAssignment.objects.get(user=self.customer)
        self.assertEqual(grant.revoked_by, actor)
        self.assertEqual(LogEntry.objects.filter(user=actor).count(), 2)
        call_command("provision_identity", "suspend", actor=actor.pk, user=self.customer.pk, stdout=output)
        self.assertEqual(self.browser.login(self.customer.email).status_code, 401)

    def test_privileged_provisioning_creates_separate_verified_operator(self):
        with patch("accounts.management.commands.provision_identity.getpass", return_value=PASSWORD):
            call_command(
                "provision_identity", "create-superadmin", email="NEW-OPERATOR@example.test",
                confirm_identity=True, stdout=StringIO(),
            )
        user = User.objects.get(email="new-operator@example.test")
        self.assertTrue(user.is_superuser and user.is_staff and user.email_verified_at)
        self.assertTrue(LogEntry.objects.filter(user=user).exists())

    def test_session_lifetimes_and_fresh_password_proof(self):
        client = self.browser.client
        self.browser.login(self.customer.email)
        self.assertLessEqual(client.session.get_expiry_age(), CUSTOMER_AGE)
        self.assertEqual(self.browser.write("reauthenticate/", {"password": PASSWORD}).status_code, 204)
        self.assertLessEqual(client.session["identity_fresh_until"] - time.time(), FRESH_PROOF_AGE)
        with patch("accounts.security.time.time", return_value=time.time() + CUSTOMER_AGE):
            self.assertIsNone(self.browser.refresh().json()["user"])
        user = User.objects.create_superuser("ops@example.test", PASSWORD, email_verified_at=timezone.now())
        self.browser.login(user.email)
        self.assertLessEqual(client.session.get_expiry_age(), PRIVILEGED_AGE)
        with patch("accounts.security.time.time", return_value=time.time() + PRIVILEGED_IDLE):
            self.assertIsNone(self.browser.refresh().json()["user"])
        self.browser.login(user.email)
        with patch("accounts.security.time.time", return_value=time.time() + PRIVILEGED_AGE):
            self.assertIsNone(self.browser.refresh().json()["user"])

    def test_external_identity_constraints_are_case_sensitive_and_unique(self):
        other = User.objects.create_user("other@example.test", PASSWORD)
        ExternalIdentity.objects.create(user=self.customer, provider="google", subject="Subject")
        with self.assertRaises(IntegrityError), transaction.atomic():
            ExternalIdentity.objects.create(user=other, provider="google", subject="Subject")
        with self.assertRaises(IntegrityError), transaction.atomic():
            ExternalIdentity.objects.create(user=self.customer, provider="google", subject="Second")
        ExternalIdentity.objects.create(user=other, provider="google", subject="subject")
        self.assertEqual(self.browser.write("google/sign-in/", {"credential": "unused"}).status_code, 503)
        self.assertIsNone(self.browser.refresh().json()["googleClientId"])

    @override_settings(IDENTITY_LOCAL_ENABLED=False)
    def test_deployment_gate_leaves_public_api_available(self):
        self.assertEqual(self.browser.client.get(PREFIX + "session/").status_code, 503)
        self.assertEqual(self.browser.client.get("/admin/").status_code, 503)
        self.assertEqual(self.browser.client.get("/api/v1/sports/").status_code, 200)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class ConcurrentProofTests(TransactionTestCase):
    def race(self, submit, tokens):
        barrier = Barrier(2, timeout=10)

        def worker(token):
            close_old_connections()
            try:
                browser = Browser()
                barrier.wait()
                return submit(browser, token)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertEqual(sorted(workers.map(worker, tokens)), [204, 400])

    def test_concurrent_registration_for_same_email_creates_one_customer(self):
        email = "signup-race@example.test"
        issuer = Browser()
        tokens = []
        for _ in range(2):
            issuer.write("register/", {"email": email})
            tokens.append(latest_token())

        def verify(browser, token):
            return browser.write("email/verify/", {"token": token, "password": PASSWORD}).status_code

        self.race(verify, tokens)
        self.assertEqual(User.objects.filter(email=email).count(), 1)
        self.assertEqual(EmailProof.objects.filter(consumed_at__isnull=False).count(), 1)

    def test_two_valid_reset_links_can_change_a_password_only_once(self):
        user = User.objects.create_user("race@example.test", PASSWORD, email_verified_at=timezone.now())
        issuer = Browser()
        tokens = []
        for _ in range(2):
            issuer.write("password/forgot/", {"email": user.email})
            tokens.append(latest_token())
        def reset(browser, token):
            return browser.write("password/reset/", {
                "uid": str(user.pk), "token": token, "newPassword": NEW_PASSWORD,
            }).status_code

        self.race(reset, tokens)
        self.assertEqual(EmailProof.objects.filter(consumed_at__isnull=False).count(), 1)
