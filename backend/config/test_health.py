from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase


class HealthTests(TestCase):
    def test_ready_response_is_uncached(self):
        response = self.client.get("/healthz/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertIn("no-store", response["Cache-Control"])

    def test_unavailable_response_excludes_database_details(self):
        with patch("config.health.connection.cursor", side_effect=DatabaseError("private database details")):
            response = self.client.get("/healthz/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})
        self.assertIn("no-store", response["Cache-Control"])

    def test_health_is_read_only(self):
        self.assertEqual(self.client.post("/healthz/").status_code, 405)
