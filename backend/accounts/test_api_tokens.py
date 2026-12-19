import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import jwt
from django.db import close_old_connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from . import api_tokens as tokens
from .models import ApiGrant, User


PASSWORD = "phase09-local-test-A1!"
REFRESH = "/api/auth/token/refresh/"


def login(client, user):
    csrf = client.get("/api/v1/auth/session/").json()["csrfToken"]
    return client.post("/api/v1/auth/login/", {"email": user.email, "password": PASSWORD},
                       content_type="application/json", HTTP_X_CSRFTOKEN=csrf)


class ApiTokenTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("jwt-athlete@example.test", PASSWORD, email_verified_at=timezone.now())
        self.browser = Client(enforce_csrf_checks=True)
        self.login = login(self.browser, self.user)
        self.assertEqual(self.login.status_code, 200)
        self.access = self.login.json()["accessToken"]
        self.csrf = self.login.json()["csrfToken"]

    def refresh(self):
        return self.browser.post(REFRESH, {}, content_type="application/json", HTTP_X_CSRFTOKEN=self.csrf)

    def test_bearer_reads_and_session_only_writes(self):
        standalone = Client(enforce_csrf_checks=True)
        self.assertEqual(standalone.get("/api/auth/me/").status_code, 401)
        header = {"HTTP_AUTHORIZATION": f"Bearer {self.access}"}
        response = standalone.get("/api/auth/me/", **header)
        self.assertEqual(response.json()["user"]["id"], self.user.pk)
        self.assertEqual(standalone.get("/api/v1/reservations/", **header).status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(standalone.post("/api/v1/reservations/", {}, content_type="application/json", **header).status_code, 401)
        self.assertEqual(self.browser.post("/api/v1/reservations/", {}, content_type="application/json", **header).status_code, 403)

    def test_rotation_replay_logout_and_cookie_policy(self):
        cookie = self.login.cookies[tokens.COOKIE]
        original = cookie.value
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Strict")
        self.assertEqual(cookie["path"], "/api/")
        self.assertNotIn(original, self.login.content.decode())
        self.assertNotEqual(ApiGrant.objects.get(user=self.user).refresh_digest, original)
        self.assertEqual(self.browser.post(REFRESH, {}, content_type="application/json").status_code, 403)
        refreshed = self.refresh()
        self.assertEqual(refreshed.status_code, 200)
        current = refreshed.cookies[tokens.COOKIE].value
        self.assertNotEqual(current, original)
        self.browser.cookies[tokens.COOKIE] = original
        replay = self.refresh()
        self.assertEqual(replay.status_code, 409)
        self.assertNotIn(tokens.COOKIE, replay.cookies)
        self.browser.cookies[tokens.COOKIE] = current
        self.assertEqual(self.refresh().status_code, 200)
        response = self.browser.post("/api/auth/logout/", {}, content_type="application/json", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.cookies[tokens.COOKIE]["max-age"], 0)
        self.assertFalse(ApiGrant.objects.filter(user=self.user).exists())
        self.assertEqual(self.browser.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {self.access}").status_code, 401)
        self.assertIn(self.refresh().status_code, {401, 403})

    def test_verify_rejects_expiry_wrong_type_and_revoked_user_state(self):
        def verify(value):
            return Client().post("/api/auth/token/verify/", {"token": value}, content_type="application/json")

        self.assertEqual(verify(self.access).json(), {"valid": True})
        self.assertEqual(verify(self.login.cookies[tokens.COOKIE].value).status_code, 401)
        self.assertEqual(verify("invalid").status_code, 401)
        claims = tokens.decode(self.access, "access")
        claims["gid"] = str(claims["gid"])
        claims["iat"] = timezone.now() - timedelta(minutes=20)
        claims["exp"] = timezone.now() - timedelta(minutes=1)
        self.assertEqual(verify(jwt.encode(claims, tokens.signing_key(), algorithm="HS256")).status_code, 401)
        self.user.session_version += 1
        self.user.save(update_fields=["session_version"])
        self.assertEqual(verify(self.access).status_code, 401)

    def test_privileged_bearer_requires_same_live_session(self):
        user = User.objects.create_superuser("jwt-admin@example.test", PASSWORD, email_verified_at=timezone.now())
        browser = Client()
        access = login(browser, user).json()["accessToken"]
        header = {"HTTP_AUTHORIZATION": f"Bearer {access}"}
        self.assertEqual(Client().get("/api/auth/me/", **header).status_code, 401)
        self.assertEqual(self.browser.get("/api/auth/me/", **header).status_code, 401)
        self.assertEqual(browser.get("/api/auth/me/", **header).json()["user"]["id"], user.pk)

    @override_settings(IDENTITY_LOCAL_ENABLED=False)
    def test_release_gate_covers_academic_aliases(self):
        self.assertEqual(self.browser.get("/api/auth/me/").status_code, 503)
        self.assertEqual(self.browser.get("/api/health/").json(), {"status": "ok"})
        self.assertEqual(self.browser.get("/api/health/database/").json(), {"status": "ok"})


class ConcurrentRefreshTests(TransactionTestCase):
    def test_only_one_refresh_wins_without_clearing_its_cookie(self):
        user = User.objects.create_user("jwt-race@example.test", PASSWORD, email_verified_at=timezone.now())
        browser = Client(enforce_csrf_checks=True)
        signed = login(browser, user)
        csrf = signed.json()["csrfToken"]
        cookies = {key: value.value for key, value in browser.cookies.items()}
        gate = threading.Barrier(2, timeout=10)

        def attempt():
            close_old_connections()
            try:
                client = Client(enforce_csrf_checks=True)
                client.cookies.load(cookies)
                gate.wait()
                return client.post(REFRESH, {}, content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda _: attempt(), range(2)))
        self.assertEqual(sorted(response.status_code for response in results), [200, 409])
        winner = next(response for response in results if response.status_code == 200)
        loser = next(response for response in results if response.status_code == 409)
        self.assertNotIn(tokens.COOKIE, loser.cookies)
        browser.cookies[tokens.COOKIE] = winner.cookies[tokens.COOKIE].value
        self.assertEqual(browser.post(REFRESH, {}, content_type="application/json", HTTP_X_CSRFTOKEN=csrf).status_code, 200)
