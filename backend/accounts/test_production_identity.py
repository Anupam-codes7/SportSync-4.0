import json
import os
import runpy
from ipaddress import ip_network
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from .models import EmailProof, User
from .tests import PASSWORD


API = "api.example.test"
ADMIN = "admin.example.test"
ORIGIN = "https://app.example.test"
SESSION = "/api/v1/auth/session/"


class ProductionSettingsTests(SimpleTestCase):
    def test_activation_configuration(self):
        environment = {
            "SPORTSYNC_SECRET_KEY": "fixture-" * 8,
            "SPORTSYNC_ALLOWED_HOSTS": API,
            "SPORTSYNC_IDENTITY_APP_ORIGIN": ORIGIN,
            "SPORTSYNC_CSRF_TRUSTED_ORIGINS": ORIGIN,
            "SPORTSYNC_DB_HOST": "127.0.0.1",
            "SPORTSYNC_DB_PORT": "33084",
            "SPORTSYNC_DB_NAME": "sportsync4_test",
            "SPORTSYNC_DB_USER": "fixture",
            "SPORTSYNC_DB_PASSWORD": "fixture",
        }
        with patch.dict(os.environ, environment, clear=True):
            self.assertFalse(runpy.run_module("config.settings")["IDENTITY_PRODUCTION_ENABLED"])
            os.environ["SPORTSYNC_PRODUCTION_IDENTITY"] = "1"
            with self.assertRaises(ImproperlyConfigured):
                runpy.run_module("config.settings")
            os.environ["SPORTSYNC_MFA_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
            os.environ["SPORTSYNC_PRODUCTION_API_HOST"] = API
            self.assertTrue(runpy.run_module("config.settings")["IDENTITY_PRODUCTION_ENABLED"])
            for invalid in (
                {"SPORTSYNC_DEBUG": "1"},
                {"SPORTSYNC_CSRF_TRUSTED_ORIGINS": f"https://{API}"},
                {"SPORTSYNC_GOOGLE_PROD_CLIENT_ID": "malformed"},
                {"SPORTSYNC_PRODUCTION_IDENTITY": "yes"},
                {"SPORTSYNC_TRUSTED_HTTPS_PROXY_NETWORKS": "0.0.0.0/0"},
            ):
                with self.subTest(keys=tuple(invalid)), patch.dict(os.environ, invalid):
                    with self.assertRaises(ImproperlyConfigured):
                        runpy.run_module("config.settings")


@override_settings(
    DEBUG=False,
    ALLOWED_HOSTS=[API, ADMIN],
    CSRF_TRUSTED_ORIGINS=[ORIGIN],
    IDENTITY_LOCAL_ENABLED=False,
    IDENTITY_PRODUCTION_ENABLED=True,
    IDENTITY_APP_ORIGIN=ORIGIN,
    PRODUCTION_API_HOST=API,
    PRODUCTION_ADMIN_HOST=ADMIN,
    GOOGLE_PROD_CLIENT_ID="",
    PRIVILEGED_MFA_REQUIRED=True,
    SECURE_SSL_REDIRECT=True,
    SESSION_COOKIE_SECURE=True,
    CSRF_COOKIE_SECURE=True,
    CSRF_COOKIE_HTTPONLY=True,
    TRUSTED_HTTPS_PROXY_NETWORKS=(ip_network("192.0.2.7/32"),),
)
class ProductionIdentityTests(TestCase):
    def setUp(self):
        self.browser = Client(enforce_csrf_checks=True, headers={"Host": API})

    def post(self, path, payload, *, origin=ORIGIN, csrf=True):
        headers = {"Origin": origin}
        if csrf:
            headers["X-CSRFToken"] = self.browser.get(SESSION, secure=True).json()["csrfToken"]
        return self.browser.post(path, json.dumps(payload), "application/json", secure=True, headers=headers)

    @override_settings(IDENTITY_PRODUCTION_ENABLED=False)
    def test_default_closed(self):
        self.assertEqual(self.browser.get(SESSION, secure=True).status_code, 503)

    def test_ingress_trusts_only_configured_peer_and_exact_protocol(self):
        for peer, proto, expected in (
            ("192.0.2.8", "https", 301),
            ("192.0.2.7", "https,http", 301),
            ("192.0.2.7", "https", 200),
        ):
            with self.subTest(peer=peer, proto=proto):
                response = self.browser.get(SESSION, REMOTE_ADDR=peer, HTTP_X_FORWARDED_PROTO=proto)
                self.assertEqual(response.status_code, expected)
        self.assertEqual(self.browser.get(SESSION, secure=True, headers={"Host": "evil.example.test"}).status_code, 400)
        self.assertEqual(self.browser.get("/admin/", secure=True).status_code, 404)
        self.assertEqual(self.browser.get(SESSION, secure=True, headers={"Host": ADMIN}).status_code, 404)

    def test_password_login_without_google_and_session_protection(self):
        user = User.objects.create_user("production-fixture@example.test", PASSWORD, email_verified_at=timezone.now())
        payload = {"email": user.email, "password": PASSWORD}
        path = "/api/v1/auth/login/"
        self.assertEqual(self.post(path, payload, origin=f"https://{API}").status_code, 403)
        self.assertEqual(self.post(path, payload, csrf=False).status_code, 403)
        response = self.post(path, payload)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["googleClientId"])
        self.assertIn("no-store", response["Cache-Control"])
        for name in ("sessionid", "csrftoken"):
            self.assertTrue(response.cookies[name]["secure"])
            self.assertTrue(response.cookies[name]["httponly"])
        self.assertEqual(self.browser.get(SESSION, secure=True).json()["user"]["email"], user.email)
        self.assertEqual(self.browser.get("/api/v1/dashboard/", secure=True).status_code, 503)

    @override_settings(GOOGLE_PROD_CLIENT_ID="fixture.apps.googleusercontent.com")
    def test_google_configuration_and_email_gate(self):
        self.assertEqual(self.browser.get(SESSION, secure=True).json()["googleClientId"],
                         "fixture.apps.googleusercontent.com")
        response = self.post("/api/v1/auth/register/", {"email": "fixture@example.test"})
        self.assertEqual(response.json()["code"], "email_unavailable")
        self.assertFalse(EmailProof.objects.exists())

    @override_settings(MFA_ENCRYPTION_KEY="fixture")
    def test_operator_rejects_mismatched_database(self):
        with patch("accounts.management.commands.provision_identity.getpass") as prompt:
            with self.assertRaisesMessage(CommandError, "does not match"):
                call_command("bootstrap_production_admin", email="fixture@example.test",
                             expected_host="wrong.example.test", expected_schema="unapproved",
                             confirm_verified_identity=True)
        prompt.assert_not_called()

    @override_settings(MFA_ENCRYPTION_KEY="fixture")
    def test_operator_creates_verified_account_that_requires_mfa(self):
        email = "fixture-admin@example.test"
        command = "accounts.management.commands.bootstrap_production_admin"
        # The isolated fixture database does not stand in for hosted TLS validation.
        with (patch(f"{command}.Command.validate_target"),
              patch(f"{command}.sys.stdin.isatty", return_value=True),
              patch("accounts.management.commands.provision_identity.getpass", return_value=PASSWORD)):
            call_command("bootstrap_production_admin", email=email, expected_host="127.0.0.1",
                         expected_schema="sportsync4_test", confirm_verified_identity=True)
        account = User.objects.get(email=email)
        self.assertTrue(account.is_superuser and account.email_verified_at)
        response = self.post("/api/v1/auth/login/", {"email": email, "password": PASSWORD})
        self.assertEqual(response.json()["code"], "mfa_required")
