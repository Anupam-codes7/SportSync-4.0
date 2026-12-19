import itertools
import json
from datetime import UTC, datetime, timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from accounts.security import CUSTOMER_AGE
from catalogue.models import OperatingPeriod, Venue

from .models import Reservation, ReservationRequest
from .service import confirmed_intervals
from .tests import FEED, FIRST, NOW, PATH, book, cancel, create_customer, inventory, sign_in


class ReservationIntegrityAudit(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.facility = inventory()
        cls.customer = create_customer("audit-owner")

    def setUp(self):
        self.browser = sign_in(self.customer)
        self.clock = self.enterContext(patch("reservations.service.timezone"))
        self.clock.now.return_value = NOW
        self.feed_clock = self.enterContext(patch("catalogue.facility_views.timezone"))
        self.feed_clock.now.return_value = NOW

    def test_http_validation_visibility_and_private_error_shape(self):
        csrf = {"HTTP_X_CSRFTOKEN": self.browser.csrf, "HTTP_IDEMPOTENCY_KEY": "audit-header"}
        client = self.browser.client
        for method, body, content_type, status, code in (
            ("post", "{", "application/json", 400, "invalid_request"),
            ("post", "[]", "application/json", 400, "invalid_request"),
            ("post", json.dumps({"value": "x" * 8250}), "application/json", 413, "invalid_request"),
            ("post", "{}", "text/plain", 415, "unsupported_media_type"),
            ("patch", "{}", "application/json", 405, "method_not_allowed"),
        ):
            with self.subTest(code=code):
                response = getattr(client, method)(PATH, body, content_type=content_type, **csrf)
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()["code"], code)
                self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response["Allow"], "GET, POST")
        for value in ("2027-02-29T01:00:00Z", "2027-01-04T24:00:00Z", "2027-01-04", "2027-01-04T01:00:00-05:00"):
            self.assertEqual(book(self.browser, startsAt=value).json()["code"], "validation_error")
        self.assertEqual(book(self.browser, NOW - timedelta(seconds=1)).json()["code"], "booking_window")
        self.assertEqual(client.get(PATH, {"offset": 100001}).status_code, 400)
        self.assertEqual(client.get(PATH, {"offset": 100000, "limit": 50}).json()["reservations"], [])
        response = client.post(PATH, {}, content_type="application/json", HTTP_X_CSRFTOKEN="invalid")
        self.assertEqual(response.json()["code"], "csrf_failed")
        self.assertEqual(client.get(PATH + "SS-UNRECOGNIZED/").json()["code"], "reservation_not_found")
        self.facility.is_published = False
        self.facility.save(update_fields=["is_published"])
        self.assertEqual(book(self.browser).json()["code"], "facility_not_found")
        self.assertEqual(client.get(FEED, {"date": FIRST.date()}).status_code, 404)
        self.assertFalse(Reservation.objects.exists())

    def test_shared_ip_limit_cannot_be_bypassed_by_switching_customer_or_forwarded_ip(self):
        clients = [self.browser] + [sign_in(create_customer(f"audit-ip-{index}")) for index in (1, 2)]
        with patch("accounts.security.time") as clock:
            clock.time.return_value = datetime.now(UTC).timestamp()
            for index, browser in enumerate(itertools.islice(itertools.cycle(clients), 60)):
                browser.client.defaults["HTTP_X_FORWARDED_FOR"] = f"192.0.2.{index + 1}"
                self.assertEqual(book(browser, key=None).status_code, 400)
            limited = book(clients[2])
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited.json()["code"], "rate_limited")
        self.assertGreater(int(limited["Retry-After"]), 0)
        self.assertFalse(Reservation.objects.exists())

    def test_replay_uses_current_session_and_suspension_state(self):
        created = book(self.browser)
        self.assertEqual(created.status_code, 201)
        original = created.json()
        session = self.browser.client.session
        session["identity_started_at"] -= CUSTOMER_AGE
        session.save()
        self.assertEqual(book(self.browser).status_code, 401)
        self.assertEqual(self.browser.client.get(PATH + original["reference"] + "/").status_code, 401)

        signed_in = sign_in(self.customer)
        actor = get_user_model().objects.create(email="audit-admin@example.test", is_superuser=True, email_verified_at=NOW)
        call_command("provision_identity", "suspend", actor=actor.pk, user=self.customer.pk, stdout=StringIO())
        self.assertEqual(book(signed_in).status_code, 401)
        self.assertEqual(Reservation.objects.count(), 1)
        self.assertEqual(ReservationRequest.objects.count(), 1)

    def test_exact_notice_and_window_cross_venue_midnight(self):
        zone_now = datetime(2027, 1, 3, 18, 25, tzinfo=UTC)
        self.clock.now.return_value = zone_now
        start = zone_now + timedelta(minutes=30)
        self.facility.operating_periods.all().delete()
        OperatingPeriod.objects.bulk_create([
            OperatingPeriod(facility=self.facility, weekday=day, opens_minute=25, closes_minute=145) for day in range(7)
        ])
        early = book(self.browser, start - timedelta(seconds=1))
        self.assertEqual(early.json()["code"], "booking_window")
        result = book(self.browser, start).json()
        self.assertEqual(result["date"], "2027-01-04")
        self.assertEqual(result["startsAt"], "2027-01-03T18:55:00+00:00")
        self.assertEqual(result["localStartsAt"], "2027-01-04T00:25:00+05:30")
        self.assertEqual(Reservation.objects.get().ends_at - start, timedelta(minutes=30))
        self.assertEqual(book(self.browser, start + timedelta(days=29), key="as-local-day-thirty").status_code, 201)
        self.assertEqual(book(self.browser, start + timedelta(days=30), key="as-local-day-thirty-one").json()["code"],
                         "booking_window")

    def test_dst_repeated_times_are_distinct_and_missing_boundaries_are_rejected(self):
        Venue.objects.filter(pk=self.facility.venue_id).update(time_zone="America/New_York")
        OperatingPeriod.objects.create(facility=self.facility, weekday=6, opens_minute=60, closes_minute=240)
        spring = datetime(2027, 3, 14, 6, 30, tzinfo=UTC)
        self.clock.now.return_value = spring - timedelta(days=1)
        self.assertEqual(book(self.browser, spring).json()["code"], "slot_ineligible")
        self.assertEqual(book(self.browser, spring + timedelta(minutes=30), key="spring-after-gap").status_code, 201)
        fall = datetime(2027, 11, 7, 5, tzinfo=UTC)
        self.clock.now.return_value = fall - timedelta(days=1)
        early = book(self.browser, fall, key="first-local-fold").json()
        late = book(self.browser, fall + timedelta(hours=1), key="second-local-fold").json()
        self.assertEqual(early["localStartsAt"], "2027-11-07T01:00:00-04:00")
        self.assertEqual(late["localStartsAt"], "2027-11-07T01:00:00-05:00")
        self.assertNotEqual(early["reference"], late["reference"])

    def test_invalid_zone_and_private_operational_data_fail_safely(self):
        Venue.objects.filter(pk=self.facility.venue_id).update(time_zone="Invalid/Audit")
        response = book(self.browser)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["code"], "schedule_unavailable")
        self.assertNotIn("Invalid/Audit", response.content.decode())
        public = self.browser.client.get(FEED, {"date": FIRST.date()})
        self.assertEqual(public.status_code, 503)
        self.assertNotIn("Invalid/Audit", public.content.decode())
        self.assertFalse(Reservation.objects.exists())
        self.assertFalse(ReservationRequest.objects.exists())

    def test_pre_insert_and_post_idempotency_failure_roll_back_fully(self):
        for boundary in ("confirmed_intervals", "reservation_payload"):
            with self.subTest(boundary=boundary), patch("reservations.service." + boundary, side_effect=RuntimeError):
                response = book(self.browser)
                self.assertEqual(response.status_code, 503)
                self.assertFalse(Reservation.objects.exists())
                self.assertFalse(ReservationRequest.objects.exists())
        self.assertEqual(book(self.browser).status_code, 201)

    def test_cancellation_rolls_back_after_state_write(self):
        start = FIRST + timedelta(hours=3)
        result = book(self.browser, start).json()
        reference = result["reference"]
        with patch("reservations.service.ReservationRequest.objects.create", side_effect=RuntimeError):
            response = cancel(self.browser, reference, "cancel-failure", reason="Fixture")
        self.assertEqual(response.status_code, 503)
        record = Reservation.objects.get()
        self.assertEqual(record.status, "confirmed")
        self.assertIsNone(record.cancelled_at)
        self.assertFalse(record.cancellation_reason)
        self.assertFalse(ReservationRequest.objects.filter(operation="cancel").exists())
        feed = self.browser.client.get(FEED, {"date": start.date()}).json()
        self.assertTrue(next(slot for slot in feed["slots"] if slot["startsAt"] == start.isoformat())["occupied"])
        self.assertEqual(cancel(self.browser, reference, "cancel-failure", reason="Fixture").status_code, 200)

    def test_mysql_enforces_reservation_constraints_and_uses_supporting_indexes(self):
        self.assertEqual(connection.vendor, "mysql")
        self.assertEqual(book(self.browser).status_code, 201)
        row = Reservation.objects.get()
        request = ReservationRequest.objects.get()
        fields = {
            "customer": row.customer, "facility": row.facility, "starts_at": row.starts_at,
            "ends_at": row.ends_at, "cancel_until": row.cancel_until, "confirmation": row.confirmation,
        }
        for index, invalid in enumerate((
            {"reference": row.reference}, {"ends_at": row.starts_at}, {"status": "cancelled"},
            {"cancelled_at": NOW}, {"customer_id": 99999999}, {"facility_id": 99999999},
        )):
            candidate = fields | {"reference": f"SS-{index:032X}"} | invalid
            for field in ("customer", "facility"):
                if field + "_id" in candidate:
                    candidate.pop(field)
            with self.subTest(invalid=invalid), self.assertRaises(IntegrityError), transaction.atomic():
                Reservation.objects.create(**candidate)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ReservationRequest.objects.create(customer=row.customer, reservation=row, operation=request.operation,
                                              key_digest=request.key_digest, payload_digest=request.payload_digest)
        with self.assertRaises(ProtectedError):
            row.customer.delete()
        with self.assertRaises(ProtectedError):
            row.facility.delete()
        self.assertEqual(Reservation.objects.count(), 1)

        other = get_user_model().objects.create(email="audit-history-fixture@example.test")
        fixtures = []
        for index in range(1, 401):
            offset = timedelta(hours=index)
            fixtures.append(Reservation(**(fields | {
                "reference": f"SS-{index:032X}", "customer": row.customer if index <= 29 else other,
                "starts_at": row.starts_at + offset,
                "ends_at": row.ends_at + offset, "cancel_until": row.cancel_until + offset,
            })))
        Reservation.objects.bulk_create(fixtures)
        occupancy = confirmed_intervals(row.facility, row.starts_at, row.ends_at)
        history = Reservation.objects.filter(customer=row.customer).order_by("-starts_at", "-pk")[:24]
        self.assertEqual(list(occupancy), [row])
        self.assertEqual(len(list(history)), 24)
        self.assertIn("reservation_occupancy_idx", occupancy.explain())
        self.assertIn("reservation_history_idx", history.explain())
        with connection.cursor() as cursor:
            cursor.execute("SELECT @@SESSION.transaction_isolation")
            self.assertEqual(cursor.fetchone()[0], "READ-COMMITTED")
            cursor.execute("""
                SELECT COUNT(*) FROM reservations_reservation left_row
                JOIN reservations_reservation right_row
                  ON left_row.facility_id = right_row.facility_id AND left_row.id < right_row.id
                 AND left_row.starts_at < right_row.ends_at AND left_row.ends_at > right_row.starts_at
                WHERE left_row.status = 'confirmed' AND right_row.status = 'confirmed'
            """)
            self.assertEqual(cursor.fetchone()[0], 0)
