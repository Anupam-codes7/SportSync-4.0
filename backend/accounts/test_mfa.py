import base64
import re
import time
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from .mfa import MFA_PATH, code_at
from .models import ApiGrant, PrivilegedFactor, User
from .tests import Browser, PASSWORD


@override_settings(PRIVILEGED_MFA_REQUIRED=True, MFA_ENCRYPTION_KEY=Fernet.generate_key().decode())
class PrivilegedMfaTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser("mfa@example.test", PASSWORD, email_verified_at=timezone.now())
        self.browser = Browser()

    def start(self):
        result = self.browser.login(self.user.email)
        self.assertEqual(result.json()["code"], "mfa_required")
        self.assertFalse(ApiGrant.objects.filter(user=self.user).exists())
        self.assertEqual(self.browser.client.get("/api/auth/me/").status_code, 403)
        self.assertRedirects(self.browser.client.get("/admin/"), MFA_PATH, fetch_redirect_response=False)

    def post(self, code, password=""):
        return self.browser.client.post(MFA_PATH, {"code": code, "password": password,
            "csrfmiddlewaretoken": self.browser.client.cookies["csrftoken"].value})

    def enroll(self):
        self.start()
        page = self.browser.client.get(MFA_PATH)
        self.assertIn("no-store", page.headers["Cache-Control"])
        seed = re.search(r"<code>([A-Z2-7]+)</code>", page.content.decode())[1]
        code = code_at(base64.b32decode(seed), int(time.time()) // 30)
        self.assertEqual(self.browser.client.post(MFA_PATH, {"code": code, "password": PASSWORD}).status_code, 403)
        self.assertEqual(self.post(code, "incorrect").status_code, 400)
        response = self.post(code, PASSWORD)
        self.assertEqual(response.status_code, 200)
        factor = PrivilegedFactor.objects.get(user=self.user)
        self.assertNotIn(seed, factor.encrypted_secret)
        codes = re.findall(r"<code>([0-9a-f]{24})</code>", response.content.decode())
        self.assertEqual(len(codes), 10)
        self.assertNotIn(codes[0], factor.recovery_hashes)
        self.assertEqual(self.browser.client.get("/admin/").status_code, 200)
        return code, codes[0]

    def sign_in_again(self):
        ApiGrant.objects.filter(user=self.user).delete()
        self.browser = Browser()
        self.start()

    def test_enroll_and_reject_totp_and_recovery_replays(self):
        code, recovery = self.enroll()
        self.sign_in_again()
        self.assertEqual(self.post(code).status_code, 400)
        self.assertEqual(self.post(recovery).status_code, 302)
        self.sign_in_again()
        self.assertEqual(self.post(recovery).status_code, 400)

    def test_pending_flow_throttles_attempts(self):
        self.start()
        self.browser.client.get(MFA_PATH)
        for _ in range(8):
            self.assertEqual(self.post("000000").status_code, 400)
        self.assertEqual(self.post("000000").status_code, 429)

    def test_athlete_requires_no_factor(self):
        athlete = User.objects.create_user("athlete@example.test", PASSWORD, email_verified_at=timezone.now())
        self.assertEqual(self.browser.login(athlete.email).status_code, 200)
        self.assertEqual(self.browser.client.get(MFA_PATH).status_code, 403)

    def test_native_admin_login_redirects_to_factor(self):
        client = self.browser.client
        client.get("/admin/login/")
        response = client.post("/admin/login/", {"username": self.user.email, "password": PASSWORD,
            "next": "/admin/", "csrfmiddlewaretoken": client.cookies["csrftoken"].value})
        self.assertRedirects(response, "/admin/", fetch_redirect_response=False)
        self.assertRedirects(client.get("/admin/"), MFA_PATH, fetch_redirect_response=False)
        self.assertFalse(ApiGrant.objects.exists())

    def test_next_totp_succeeds_and_operator_reset_revokes_sessions(self):
        self.enroll()
        self.sign_in_again()
        factor = PrivilegedFactor.objects.get(user=self.user)
        secret = Fernet(settings.MFA_ENCRYPTION_KEY).decrypt(factor.encrypted_secret)
        with patch("accounts.mfa.time.time", return_value=(factor.last_step + 1) * 30):
            result = self.post(code_at(secret, factor.last_step + 1))
        self.assertEqual(result.status_code, 302)
        self.assertTrue(ApiGrant.objects.filter(user=self.user).exists())
        call_command("reset_privileged_mfa", self.user.email, confirm_verified_owner=True)
        self.assertFalse(ApiGrant.objects.filter(user=self.user).exists())
        self.assertFalse(PrivilegedFactor.objects.filter(user=self.user).exists())
        self.assertIn(self.browser.client.get("/api/auth/me/").status_code, {401, 403})
