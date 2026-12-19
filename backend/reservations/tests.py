from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from io import StringIO
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import OperationalError, close_old_connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from accounts.tests import Browser
from catalogue.models import Facility, FacilityBlock, OperatingPeriod, ScheduleException, Venue

from .models import Reservation, ReservationRequest
from .service import ReservationError, create_reservation


NOW = datetime(2027, 1, 4, 0, tzinfo=UTC)
FIRST = NOW + timedelta(minutes=30)
PATH = "/api/v1/reservations/"
FEED = "/api/v1/venues/arena/facilities/court/booking-availability/"


def inventory():
    venue = Venue.objects.create(slug="arena", name="Arena", is_published=True)
    facility = Facility.objects.create(
        venue=venue, slug="court", name="Court", facility_type="court",
        participant_capacity=4, slot_minutes=30, is_published=True,
    )
    OperatingPeriod.objects.bulk_create([
        OperatingPeriod(facility=facility, weekday=day, opens_minute=360, closes_minute=660)
        for day in range(6)
    ])
    return facility


def create_customer(name, **kwargs):
    return get_user_model().objects.create_user(
        f"{name}@example.test", "Sample-Passphrase!", **({"email_verified_at": NOW} | kwargs),
    )


def book(browser, start=FIRST, key="booking-fixture-1", **payload):
    headers = {"HTTP_IDEMPOTENCY_KEY": key} if key is not None else {}
    return browser.client.post(PATH, {
        "venueSlug": "arena", "facilitySlug": "court", "startsAt": start.isoformat(), **payload,
    }, content_type="application/json", HTTP_X_CSRFTOKEN=browser.csrf, **headers)


def cancel(browser, reference, key=None, **payload):
    headers = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
    return browser.client.post(f"{PATH}{reference}/cancel/", payload, content_type="application/json",
                               HTTP_X_CSRFTOKEN=browser.csrf, **headers)


def sign_in(customer):
    browser = Browser()
    assert browser.login(customer.email, "Sample-Passphrase!").status_code == 200
    return browser


class ReservationsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.facility = inventory()
        cls.customer = create_customer("customer")
        cls.other = create_customer("other")

    def setUp(self):
        self.browser = sign_in(self.customer)
        self.clock = self.enterContext(patch("reservations.service.timezone"))
        self.clock.now.return_value = NOW
        self.feed_clock = self.enterContext(patch("catalogue.facility_views.timezone"))
        self.feed_clock.now.return_value = NOW

    def test_create_committed_confirmation_and_owner_scoped_history(self):
        response = book(self.browser)
        self.assertEqual(response.status_code, 201)
        result = response.json()
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["endsAt"], (FIRST + timedelta(minutes=30)).isoformat())
        self.assertEqual(result["localStartsAt"], "2027-01-04T06:00:00+05:30")
        self.assertEqual(result["facility"]["name"], "Court")
        self.assertRegex(result["reference"], r"^SS-[0-9A-F]{32}$")
        self.assertIn("no-store", response["Cache-Control"])
        Facility.objects.filter(pk=self.facility.pk).update(name="Changed")
        detail = f"{PATH}{result['reference']}/"
        self.assertEqual(self.browser.client.get(detail).json(), result)
        self.assertEqual(self.browser.client.get(PATH, {"status": "confirmed", "limit": 1}).json()["count"], 1)
        stranger = sign_in(self.other)
        self.assertEqual(stranger.client.get(PATH).json()["count"], 0)
        self.assertEqual(stranger.client.get(detail).status_code, 404)
        self.assertEqual(cancel(stranger, result["reference"]).status_code, 404)
        self.assertEqual(self.browser.client.get(PATH, {"limit": 51}).status_code, 400)

    def test_identity_csrf_and_input_protection(self):
        self.assertEqual(book(Browser()).status_code, 401)
        self.assertEqual(book(sign_in(create_customer("pending", email_verified_at=None))).status_code, 403)
        self.assertEqual(book(sign_in(create_customer("staff", is_staff=True))).status_code, 403)
        response = self.browser.client.post(PATH, {}, content_type="application/json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "csrf_failed")
        for payload in ({"customerId": self.other.pk}, {"endsAt": FIRST.isoformat()}, {"status": "confirmed"},
                        {"startsAt": "2027-01-04T06:00:00+05:30"}):
            self.assertEqual(book(self.browser, **payload).status_code, 400)
        self.assertEqual(book(self.browser, key=None).status_code, 400)
        self.assertEqual(book(self.browser, venueSlug="other-arena").status_code, 404)
        self.assertEqual(book(self.browser, facilitySlug="anything").status_code, 404)
        get_user_model().objects.filter(pk=self.customer.pk).update(is_active=False)
        self.assertEqual(book(self.browser).status_code, 401)
        self.assertFalse(Reservation.objects.exists())

    def test_upcoming_history_filters_before_pagination_and_keeps_owner_scope(self):
        early = book(self.browser).json()["reference"]
        later = book(self.browser, FIRST + timedelta(minutes=30), key="second-history-slot").json()["reference"]
        self.assertEqual(book(sign_in(self.other), FIRST + timedelta(minutes=60)).status_code, 201)
        with patch("reservations.views.now", return_value=NOW):
            page = self.browser.client.get(PATH, {"period": "upcoming", "limit": 1}).json()
            self.assertEqual(page["count"], 2)
            self.assertEqual(page["nextOffset"], 1)
            self.assertEqual(page["reservations"][0]["reference"], early)
        with patch("reservations.views.now", return_value=FIRST + timedelta(minutes=30)):
            page = self.browser.client.get(PATH, {"period": "past"}).json()
            self.assertEqual([row["reference"] for row in page["reservations"]], [early])
            page = self.browser.client.get(PATH, {"period": "upcoming"}).json()
            self.assertEqual([row["reference"] for row in page["reservations"]], [later])
        self.assertEqual(self.browser.client.get(PATH, {"period": "other"}).status_code, 400)

    def test_window_notice_and_exact_slot_boundaries(self):
        self.assertEqual(book(self.browser, FIRST - timedelta(seconds=1)).json()["code"], "booking_window")
        self.assertEqual(book(self.browser, FIRST + timedelta(minutes=1)).json()["code"], "slot_ineligible")
        self.assertEqual(book(self.browser, FIRST + timedelta(days=31)).json()["code"], "booking_window")
        self.assertEqual(book(self.browser, FIRST + timedelta(days=30), key="last-day-key").status_code, 201)
        self.assertEqual(book(self.browser).status_code, 201)

    def test_schedule_closure_exception_and_maintenance(self):
        self.assertEqual(book(self.browser, FIRST + timedelta(days=6)).json()["code"], "slot_ineligible")
        ScheduleException.objects.create(facility=self.facility, date=FIRST.date(), opens_minute=390, closes_minute=480)
        self.assertEqual(book(self.browser).json()["code"], "slot_ineligible")
        FacilityBlock.objects.create(
            facility=self.facility, kind="maintenance", starts_at=FIRST + timedelta(minutes=60),
            ends_at=FIRST + timedelta(minutes=90),
        )
        self.assertEqual(book(self.browser, FIRST + timedelta(minutes=60)).json()["code"], "slot_ineligible")
        self.assertEqual(book(self.browser, FIRST + timedelta(minutes=90), key="after-block").status_code, 201)

    def test_occupied_feed_and_adjacent_slots(self):
        result = book(self.browser)
        self.assertEqual(result.status_code, 201)
        stranger = sign_in(self.other)
        self.assertEqual(book(stranger).json()["code"], "slot_occupied")
        next_start = FIRST + timedelta(minutes=30)
        self.assertEqual(book(stranger, next_start, key="adjacent-booking").status_code, 201)
        value = self.browser.client.get(FEED, {"date": FIRST.date()}).json()
        self.assertEqual(value["mode"], "reservation_aware")
        self.assertFalse(value["slots"][0]["bookable"])
        self.assertTrue(value["slots"][0]["scheduleEligible"] and value["slots"][0]["occupied"])
        self.assertTrue(value["slots"][2]["bookable"])
        self.assertNotIn(result.json()["reference"], str(value))
        self.assertNotIn(self.customer.email, str(value))
        self.feed_clock.now.return_value = NOW + timedelta(minutes=10)
        self.assertFalse(self.browser.client.get(FEED, {"date": FIRST.date()}).json()["slots"][0]["policyEligible"])

    def test_cancellation_cutoff_idempotency_and_open_slot(self):
        start = NOW + timedelta(hours=2, minutes=30)
        original = book(self.browser, start).json()
        reference = original["reference"]
        self.clock.now.return_value = NOW + timedelta(minutes=30, seconds=1)
        self.assertEqual(cancel(self.browser, reference).json()["code"], "cancellation_cutoff")
        self.clock.now.return_value = NOW + timedelta(minutes=30)
        first = cancel(self.browser, reference, key="cancel-fixture-1", reason="Rescheduled")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["status"], "cancelled")
        self.assertEqual(cancel(self.browser, reference, reason="New reason").json(), first.json())
        replay = cancel(self.browser, reference, key="cancel-fixture-1", reason="Rescheduled")
        self.assertEqual(replay["Idempotent-Replay"], "true")
        self.assertEqual(cancel(self.browser, reference, key="cancel-fixture-1", reason="Other").status_code, 409)
        self.assertEqual(book(self.browser, start).json(), original)
        self.assertEqual(book(self.browser, start + timedelta(minutes=30)).json()["code"], "idempotency_conflict")
        availability = self.browser.client.get(FEED, {"date": FIRST.date()}).json()
        slot = next(value for value in availability["slots"] if value["startsAt"] == start.isoformat())
        self.assertTrue(slot["bookable"])
        self.assertEqual(book(sign_in(self.other), start).status_code, 201)
        self.assertEqual(self.browser.client.get(PATH, {"status": "cancelled"}).json()["count"], 1)

    def test_overlap_is_rejected_even_when_occupied_start_differs(self):
        self.assertEqual(book(self.browser, FIRST + timedelta(minutes=30)).status_code, 201)
        # Insert a historical interval from a different grid to exercise interval overlap.
        Reservation.objects.update(starts_at=FIRST + timedelta(minutes=15), ends_at=FIRST + timedelta(minutes=45))
        self.assertEqual(book(sign_in(self.other)).json()["code"], "slot_occupied")
        feed = self.browser.client.get(FEED, {"date": FIRST.date()}).json()
        self.assertTrue(feed["slots"][0]["occupied"])
        self.assertTrue(feed["slots"][1]["occupied"])
        self.assertFalse(feed["slots"][2]["occupied"])

    def test_rate_limits_bound_reservation_mutations(self):
        with patch("accounts.security.time") as clock:
            clock.time.return_value = datetime.now(UTC).timestamp()
            for _ in range(24):
                self.assertEqual(book(self.browser, key=None).status_code, 400)
            response = book(self.browser)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["code"], "rate_limited")
        self.assertGreater(int(response["Retry-After"]), 0)
        self.assertFalse(Reservation.objects.exists())

    def test_create_rollback_and_bounded_database_retry(self):
        with patch("reservations.service.ReservationRequest.objects.create", side_effect=RuntimeError):
            self.assertEqual(book(self.browser).status_code, 503)
        self.assertFalse(Reservation.objects.exists())
        with patch("reservations.service.Facility.objects.select_for_update", side_effect=OperationalError(1205, "busy")):
            response = book(self.browser)
        self.assertEqual(response.json()["code"], "reservation_busy")
        self.assertEqual(response.headers["Retry-After"], "1")
        self.assertEqual(book(self.browser).status_code, 201)
        self.assertEqual(Reservation.objects.count(), 1)

    def test_idempotency_retention_does_not_remove_reservation_history(self):
        self.assertEqual(book(self.browser).status_code, 201)
        with patch("reservations.management.commands.prune_reservation_requests.timezone") as clock:
            clock.now.return_value = ReservationRequest.objects.get().created_at + timedelta(days=7)
            call_command("prune_reservation_requests", stdout=StringIO())
            self.assertEqual(ReservationRequest.objects.count(), 1)
            clock.now.return_value += timedelta(seconds=1)
            call_command("prune_reservation_requests", stdout=StringIO())
        self.assertFalse(ReservationRequest.objects.exists())
        self.assertEqual(Reservation.objects.count(), 1)

    def test_admin_rejects_schedule_change_and_unpublishing_that_break_existing_reservation(self):
        self.assertEqual(book(self.browser).status_code, 201)
        administrator = create_customer("admin", is_staff=True, is_superuser=True)
        self.client.force_login(administrator)
        facility_url = reverse("admin:catalogue_facility_change", args=[self.facility.pk])
        form = {
            "slug": self.facility.slug, "name": self.facility.name, "description": "", "facility_type": "court",
            "participant_capacity": 4, "slot_minutes": 60, "amenities": "[]", "is_published": "on", "is_active": "on",
            "operating_periods-TOTAL_FORMS": 6, "operating_periods-INITIAL_FORMS": 6,
            "schedule_exceptions-TOTAL_FORMS": 0, "schedule_exceptions-INITIAL_FORMS": 0,
            "blocks-TOTAL_FORMS": 0, "blocks-INITIAL_FORMS": 0,
        }
        for index, period in enumerate(self.facility.operating_periods.all()):
            for field in ("id", "weekday", "opens_minute", "closes_minute"):
                form[f"operating_periods-{index}-{field}"] = getattr(period, field)
        result = self.client.post(facility_url, form, follow=True)
        self.assertContains(result, "would invalidate a confirmed reservation")
        self.facility.refresh_from_db()
        self.assertEqual(self.facility.slot_minutes, 30)
        form["slot_minutes"] = 30
        form["schedule_exceptions-TOTAL_FORMS"] = 1
        form["schedule_exceptions-0-date"] = FIRST.date().isoformat()
        result = self.client.post(facility_url, form, follow=True)
        self.assertContains(result, "would invalidate a confirmed reservation")
        self.assertFalse(ScheduleException.objects.exists())
        venue = self.facility.venue
        venue_url = reverse("admin:catalogue_venue_change", args=[venue.pk])
        result = self.client.post(venue_url, {"slug": venue.slug, "name": venue.name, "time_zone": venue.time_zone},
                                  follow=True)
        self.assertContains(result, "would hide a facility with confirmed reservations")
        venue.refresh_from_db()
        self.assertTrue(venue.is_published)
        self.assertEqual(Reservation.objects.count(), 1)

    @override_settings(IDENTITY_LOCAL_ENABLED=False)
    def test_production_booking_remains_gated(self):
        self.assertEqual(self.browser.client.get(PATH).status_code, 503)


class ReservationConcurrencyTests(TransactionTestCase):
    def race(self, accounts, keys):
        barrier = Barrier(2, timeout=5)

        def create(user, key):
            close_old_connections()
            try:
                barrier.wait()
                data, replay = create_reservation(user, "arena", "court", FIRST, key)
                return (200 if replay else 201, data["reference"])
            except ReservationError as error:
                return (error.status, error.code)
            finally:
                close_old_connections()

        with patch("reservations.service.timezone") as clock:
            clock.now.return_value = NOW
            with ThreadPoolExecutor(max_workers=2) as pool:
                return sorted(pool.map(create, accounts, keys))

    def test_two_customers_competing_for_same_slot_have_one_committed_winner(self):
        inventory()
        outcomes = self.race([create_customer("one"), create_customer("two")], ["first-customer", "second-customer"])
        self.assertEqual([status for status, _ in outcomes], [201, 409])
        self.assertEqual(outcomes[1][1], "slot_occupied")
        self.assertEqual(Reservation.objects.count(), 1)

    def test_concurrent_identical_keys_share_original_confirmation(self):
        inventory()
        customer = create_customer("one")
        outcomes = self.race([customer, customer], ["same-booking-key", "same-booking-key"])
        self.assertEqual([status for status, _ in outcomes], [200, 201])
        self.assertEqual(outcomes[0][1], outcomes[1][1])
        self.assertEqual(Reservation.objects.count(), 1)
        self.assertEqual(ReservationRequest.objects.count(), 1)
