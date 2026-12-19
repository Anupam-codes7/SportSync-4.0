import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event
from time import monotonic
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import OperationalError, connection, connections, transaction
from django.http import JsonResponse
from django.test import Client, TransactionTestCase
from django.urls import reverse
from zoneinfo import ZoneInfo

from accounts.tests import Browser
from catalogue.models import Facility, OperatingPeriod

from .models import Reservation, ReservationRequest
from .service import committed_operation
from .tests import FEED, FIRST, NOW, book, cancel, inventory


class ReservationConcurrencyAudit(TransactionTestCase):
    def setUp(self):
        self.assertEqual(connection.vendor, "mysql")
        self.facility = inventory()
        self.clock = self.enterContext(patch("reservations.service.timezone"))
        self.clock.now.return_value = NOW
        self.feed_clock = self.enterContext(patch("catalogue.facility_views.timezone"))
        self.feed_clock.now.return_value = NOW

    def clients(self, count, *, same_account=False):
        user_model = get_user_model()
        account_count = 1 if same_account else count
        accounts = [user_model.objects.create(email=f"race{index}@example.test", email_verified_at=NOW)
                    for index in range(account_count)]
        browsers = []
        for index in range(count):
            browser = Browser()
            browser.client.defaults["REMOTE_ADDR"] = f"192.0.2.{index + 1}"
            browser.client.force_login(accounts[0 if same_account else index])
            browser.client.get("/api/v1/auth/session/")
            browser.csrf = browser.client.cookies["csrftoken"].value
            browsers.append(browser)
        return browsers

    def race(self, label, operations, *, gate_table=None, ordered=False, after_write=None, before_follower=None):
        workers = len(operations)
        barrier = Barrier(workers, timeout=8)
        database_gate = Barrier(workers, timeout=8) if gate_table and not ordered else None
        leader_locked, follower_ready = Event(), Event()

        def request(index, operation):
            lock_errors = Counter()
            waiting = bool(gate_table)

            def observe(execute, sql, params, many, context):
                nonlocal waiting
                matches = sql.startswith(after_write) if ordered and index == 0 and after_write else (
                    gate_table and gate_table in sql and "FOR UPDATE" in sql
                )
                try:
                    if waiting and matches:
                        waiting = False
                        if database_gate:
                            database_gate.wait()
                        elif index == 0:
                            result = execute(sql, params, many, context)
                            leader_locked.set()
                            self.assertTrue(follower_ready.wait(5), "Follower did not reach the contested lock.")
                            return result
                        else:
                            try:
                                self.assertTrue(leader_locked.wait(5), "Leader did not acquire the contested lock.")
                                if before_follower:
                                    before_follower()
                            finally:
                                follower_ready.set()
                    return execute(sql, params, many, context)
                except OperationalError as error:
                    lock_errors[error.args[0]] += 1
                    raise

            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT CONNECTION_ID()")
                    connection_id = cursor.fetchone()[0]
                barrier.wait()
                with connection.execute_wrapper(observe):
                    response = operation()
                self.assertFalse(waiting, "Request did not reach its expected database lock.")
                return response, connection_id, lock_errors
            finally:
                connections.close_all()

        start = monotonic()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(request, index, operation) for index, operation in enumerate(operations)]
            results = [future.result(timeout=20) for future in futures]
        self.assertEqual(len({connection_id for _, connection_id, _ in results}), workers)
        outcomes = Counter()
        errors = Counter()
        for response, _, lock_errors in results:
            code = json.loads(response.content).get("code", "") if response.get("Content-Type") == "application/json" else ""
            outcomes[f"{response.status_code}:{code or 'ok'}"] += 1
            errors.update(lock_errors)
        self.mysql_errors = errors
        print("RESERVATION_AUDIT", json.dumps({
            "scenario": label, "workers": workers, "attempts": workers, "outcomes": dict(outcomes),
            "replays": sum(response.get("Idempotent-Replay") == "true" for response, _, _ in results),
            "mysql_errors": dict(errors), "confirmed": Reservation.objects.filter(status="confirmed").count(),
            "history": Reservation.objects.count(), "duration_ms": round((monotonic() - start) * 1000),
        }, sort_keys=True))
        return [response for response, _, _ in results]

    def test_contested_slot_matrix(self):
        browsers = self.clients(20)
        for workers in (2, 5, 10, 20):
            with self.subTest(workers=workers):
                # Spread rounds across published opening hours.
                start = FIRST + timedelta(days=workers % 5, minutes=workers % 8 * 30)
                responses = self.race(f"contested-{workers}", [
                    lambda client=client: book(client, start, key=f"contested-{workers}")
                    for client in browsers[:workers]
                ], gate_table="catalogue_facility")
                winners = [response for response in responses if response.status_code == 201]
                losers = [response for response in responses if response.status_code != 201]
                self.assertEqual(len(winners), 1)
                self.assertEqual([response.json()["code"] for response in losers], ["slot_occupied"] * (workers - 1))
                self.assertEqual(Reservation.objects.filter(starts_at=start, status="confirmed").count(), 1)
                self.assertEqual(ReservationRequest.objects.filter(reservation__starts_at=start).count(), 1)

    def new_court(self, slug):
        item = Facility.objects.create(
            venue=self.facility.venue, slug=slug, name=slug, facility_type="court",
            participant_capacity=4, slot_minutes=30, is_published=True,
        )
        OperatingPeriod.objects.bulk_create([
            OperatingPeriod(facility=item, weekday=day, opens_minute=360, closes_minute=660) for day in range(6)
        ])
        return item

    def test_independent_reservations_on_same_and_different_resources(self):
        browsers = self.clients(4)
        other_court = self.new_court("other-court")
        responses = self.race("independent-resources-and-intervals", [
            lambda: book(browsers[0], FIRST, key="same-key-separate-accounts"),
            lambda: book(browsers[1], FIRST + timedelta(minutes=30)),
            lambda: book(browsers[2], FIRST + timedelta(minutes=120)),
            lambda: book(browsers[3], FIRST, key="same-key-separate-accounts", facilitySlug=other_court.slug),
        ], gate_table="catalogue_facility")
        self.assertEqual([response.status_code for response in responses], [201] * 4)
        self.assertEqual(len({response.json()["reference"] for response in responses}), 4)
        self.assertEqual(Reservation.objects.count(), 4)

        same_user = Reservation.objects.get(reference=responses[0].json()["reference"]).customer
        second_session = Browser()
        second_session.client.force_login(same_user)
        second_session.refresh()
        separate = self.race("same-account-different-slots", [
            lambda: book(browsers[0], FIRST + timedelta(minutes=150), key="first-extra-slot"),
            lambda: book(second_session, FIRST + timedelta(minutes=180), key="next-extra-slot"),
        ], gate_table="accounts_user")
        self.assertEqual([response.status_code for response in separate], [201, 201])
        self.assertEqual(Reservation.objects.filter(customer=same_user).count(), 3)
        self.assertEqual(Reservation.objects.count(), 6)

    def test_same_customer_cannot_book_overlapping_times_at_different_facilities(self):
        first, second = self.clients(2, same_account=True)
        other_court = self.new_court("other-court")
        responses = self.race("same-account-overlapping-facilities", [
            lambda: book(first, key="same-user-first-court"),
            lambda: book(second, key="same-user-second-court", facilitySlug=other_court.slug),
        ], gate_table="accounts_user")
        self.assertEqual(sorted(response.status_code for response in responses), [201, 409])
        self.assertEqual(next(response.json()["code"] for response in responses if response.status_code == 409),
                         "reservation_conflict")
        self.assertEqual(Reservation.objects.count(), 1)
        self.assertEqual(ReservationRequest.objects.count(), 1)

    def test_duplicate_and_mismatched_keys_on_simultaneous_requests(self):
        first, second = self.clients(2, same_account=True)
        identical = self.race("same-account-identical-key-and-payload", [
            lambda: book(first, key="concurrent-replay"),
            lambda: book(second, key="concurrent-replay"),
        ], gate_table="accounts_user")
        self.assertEqual(sorted(response.status_code for response in identical), [200, 201])
        self.assertEqual(identical[0].json(), identical[1].json())
        self.assertEqual(sum(response.get("Idempotent-Replay") == "true" for response in identical), 1)
        mismatched = self.race("same-account-identical-key-different-payload", [
            lambda: book(first, FIRST + timedelta(minutes=30), key="concurrent-mismatch"),
            lambda: book(second, FIRST + timedelta(minutes=60), key="concurrent-mismatch"),
        ], gate_table="accounts_user")
        self.assertEqual(sorted(response.status_code for response in mismatched), [201, 409])
        self.assertEqual(next(response for response in mismatched if response.status_code == 409).json()["code"],
                         "idempotency_conflict")
        self.assertEqual(Reservation.objects.count(), 2)
        self.assertEqual(ReservationRequest.objects.count(), 2)

    def test_simultaneous_cancellation_preserves_first_state(self):
        owner, second = self.clients(2, same_account=True)
        result = book(owner, FIRST + timedelta(hours=3))
        self.assertEqual(result.status_code, 201)
        reference = result.json()["reference"]
        responses = self.race("simultaneous-cancellation", [
            lambda: cancel(owner, reference, "cancel-race-key", reason="Fixture"),
            lambda: cancel(second, reference, "cancel-race-key", reason="Fixture"),
        ], gate_table="accounts_user")
        self.assertEqual([response.status_code for response in responses], [200, 200])
        self.assertEqual(responses[0].json(), responses[1].json())
        self.assertEqual(sum(response.get("Idempotent-Replay") == "true" for response in responses), 1)
        self.assertEqual(Reservation.objects.get(reference=reference).status, "cancelled")
        self.assertEqual(ReservationRequest.objects.filter(operation="cancel").count(), 1)

    def test_cancellation_racing_rebooking_in_both_commit_orders(self):
        owner, other = self.clients(2)
        for cancellation_first in (False, True):
            with self.subTest(cancellation_first=cancellation_first):
                start = FIRST + timedelta(hours=3, minutes=30 * cancellation_first)
                original = book(owner, start, key=f"first-booking-{cancellation_first}")
                self.assertEqual(original.status_code, 201)
                previous_ref = original.json()["reference"]

                def cancellation():
                    return cancel(owner, previous_ref, f"cancel-original-{cancellation_first}")

                def rebooking():
                    return book(other, start, key=f"next-booking-{cancellation_first}")

                def still_occupied():
                    public = Client().get(FEED, {"date": start.date()}).json()
                    slot = next(slot for slot in public["slots"] if slot["startsAt"] == start.isoformat())
                    self.assertTrue(slot["occupied"])

                responses = self.race(
                    f"cancellation-first-{cancellation_first}",
                    [cancellation, rebooking] if cancellation_first else [rebooking, cancellation],
                    gate_table="catalogue_facility", ordered=True,
                    after_write="UPDATE `reservations_reservation`" if cancellation_first else None,
                    before_follower=still_occupied if cancellation_first else None,
                )
                self.assertEqual([response.status_code for response in responses], [200, 201] if cancellation_first else [409, 200])
                if not cancellation_first:
                    self.assertEqual(responses[0].json()["code"], "slot_occupied")
                self.assertEqual(Reservation.objects.get(reference=previous_ref).status, "cancelled")
                self.assertEqual(Reservation.objects.filter(starts_at=start, status="confirmed").count(), int(cancellation_first))

    def test_real_lock_timeout_returns_a_bounded_safe_response(self):
        browser, = self.clients(1)
        with transaction.atomic():
            Facility.objects.select_for_update().get(pk=self.facility.pk)
            response, = self.race("held-facility-lock", [lambda: book(browser)])
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["code"], "reservation_busy")
            self.assertEqual(response["Retry-After"], "1")
            self.assertEqual(self.mysql_errors, {1205: 3})
        self.assertFalse(Reservation.objects.exists())
        self.assertFalse(ReservationRequest.objects.exists())
        self.assertEqual(book(browser).status_code, 201)

    def test_customer_can_rebook_after_concurrent_cancellation_commits(self):
        owner, other_session = self.clients(2, same_account=True)
        start = FIRST + timedelta(hours=3)
        initial = book(owner, start)
        self.assertEqual(initial.status_code, 201)
        reference = initial.json()["reference"]
        cancelled, replacement = self.race("same-customer-cancel-and-rebook", [
            lambda: cancel(owner, reference, "same-owner-cancel"),
            lambda: book(other_session, start, key="same-owner-rebook"),
        ], gate_table="accounts_user", ordered=True, after_write="UPDATE `reservations_reservation`")
        self.assertEqual([cancelled.status_code, replacement.status_code], [200, 201])
        self.assertEqual(cancelled.json()["reference"], reference)
        self.assertNotEqual(replacement.json()["reference"], reference)
        self.assertEqual(sorted(Reservation.objects.values_list("status", flat=True)), ["cancelled", "confirmed"])

    def test_admin_lock_timeout_rolls_back_and_reports_controlled_retry(self):
        user = get_user_model().objects.create(
            email="operator@example.test", is_staff=True, is_superuser=True, email_verified_at=NOW,
        )
        admin = Client()
        admin.force_login(user)
        venue = self.facility.venue
        url = reverse("admin:catalogue_venue_change", args=[venue.pk])
        form = {"name": "Proposed name", "slug": venue.slug, "time_zone": venue.time_zone, "is_published": "on"}
        with transaction.atomic():
            Facility.objects.select_for_update().get(pk=self.facility.pk)
            edit, = self.race("held-admin-lock", [lambda: admin.post(url, form, follow=True)])
            self.assertContains(edit, "Inventory is busy.")
            self.assertEqual(self.mysql_errors, {1205: 1})
        venue.refresh_from_db()
        self.assertEqual(venue.name, "Arena")

    def test_real_mysql_deadlock_is_rolled_back_and_retried(self):
        other = self.new_court("second-lock")
        barrier = Barrier(2, timeout=8)

        def operation(first_id, second_id):
            attempts = 0

            @committed_operation
            def lock_in_opposite_order():
                nonlocal attempts
                attempts += 1
                Facility.objects.select_for_update().get(pk=first_id)
                if attempts == 1:
                    barrier.wait()
                Facility.objects.select_for_update().get(pk=second_id)
                return JsonResponse({"attempts": attempts})

            return lock_in_opposite_order

        results = self.race("forced-mysql-deadlock-recovery", [
            operation(self.facility.pk, other.pk), operation(other.pk, self.facility.pk),
        ])
        self.assertEqual(sorted(json.loads(response.content)["attempts"] for response in results), [1, 2])
        self.assertEqual(self.mysql_errors, {1213: 1})

    def test_lost_response_after_commit_recovers_original_reference(self):
        browser, = self.clients(1)
        with patch("reservations.views.JsonResponse", side_effect=RuntimeError):
            lost = book(browser, key="lost-after-commit")
        self.assertEqual(lost.status_code, 503)
        self.assertEqual(lost.json()["code"], "identity_unavailable")
        persisted = Reservation.objects.get()
        self.assertEqual(ReservationRequest.objects.get().reservation_id, persisted.pk)
        replay = book(browser, key="lost-after-commit")
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay["Idempotent-Replay"], "true")
        self.assertEqual(replay.json()["reference"], persisted.reference)
        self.assertEqual(Reservation.objects.count(), 1)

    def test_each_conflicting_admin_mutation_races_booking_in_both_lock_orders(self):
        cases = ("deactivate", "unpublish", "hours", "exception", "closure", "maintenance", "duration")
        browsers = self.clients(len(cases))
        user = get_user_model().objects.create(
            email="operator@example.test", is_staff=True, is_superuser=True, email_verified_at=NOW,
        )
        admin = Client()
        admin.force_login(user)
        for index, (case, browser) in enumerate(zip(cases, browsers, strict=True)):
            for booking_first in (False, True):
                with self.subTest(case=case, booking_first=booking_first):
                    start = FIRST + timedelta(minutes=30) if case == "duration" else FIRST
                    resource = self.new_court(f"court-{index}-{int(booking_first)}")
                    url = reverse("admin:catalogue_facility_change", args=[resource.pk])
                    periods = list(resource.operating_periods.all())
                    form = {
                        "slug": resource.slug, "name": resource.name, "facility_type": "court", "participant_capacity": 4,
                        "slot_minutes": 60 if case == "duration" else 30, "amenities": "[]",
                        "operating_periods-TOTAL_FORMS": len(periods), "operating_periods-INITIAL_FORMS": len(periods),
                        "schedule_exceptions-TOTAL_FORMS": int(case == "exception"), "schedule_exceptions-INITIAL_FORMS": 0,
                        "blocks-TOTAL_FORMS": int(case in {"closure", "maintenance"}), "blocks-INITIAL_FORMS": 0,
                    }
                    if case != "deactivate":
                        form["is_active"] = "on"
                    if case != "unpublish":
                        form["is_published"] = "on"
                    if case == "exception":
                        form["schedule_exceptions-0-date"] = start.date().isoformat()
                    if case in {"closure", "maintenance"}:
                        form["blocks-0-kind"] = case
                        for field, instant in [("starts_at", start), ("ends_at", start + timedelta(minutes=30))]:
                            local = instant.astimezone(ZoneInfo("Asia/Kolkata"))
                            form[f"blocks-0-{field}_0"] = local.date().isoformat()
                            form[f"blocks-0-{field}_1"] = local.time().isoformat()
                    for position, period in enumerate(periods):
                        for field in ("id", "weekday", "opens_minute", "closes_minute"):
                            form[f"operating_periods-{position}-{field}"] = getattr(period, field)
                        if case == "hours" and period.weekday == start.weekday():
                            form[f"operating_periods-{position}-opens_minute"] = 390

                    def mutation():
                        return admin.post(url, form, follow=True)

                    def booking():
                        return book(browser, start, facilitySlug=resource.slug, key=f"race-admin-{resource.slug}")

                    results = self.race(f"admin-{case}-booking-first-{booking_first}",
                                        [booking, mutation] if booking_first else [mutation, booking],
                                        gate_table="catalogue_facility", ordered=True)
                    response, edit = results if booking_first else reversed(results)
                    resource.refresh_from_db()
                    hides_facility = case in {"deactivate", "unpublish"}
                    if booking_first:
                        self.assertContains(edit, "with confirmed reservations" if hides_facility else "a confirmed reservation")
                        self.assertEqual(response.status_code, 201)
                    else:
                        self.assertContains(edit, "changed successfully")
                        self.assertEqual(response.json()["code"], "facility_not_found" if hides_facility else "slot_ineligible")
                        self.assertEqual(response.status_code, 404 if hides_facility else 409)
                    self.assertEqual(Reservation.objects.filter(facility=resource).count(), int(booking_first))
                    self.assertEqual(resource.is_active, booking_first or case != "deactivate")
                    self.assertEqual(resource.is_published, booking_first or case != "unpublish")
                    self.assertEqual(resource.slot_minutes, 60 if case == "duration" and not booking_first else 30)
                    self.assertEqual(resource.schedule_exceptions.count(), int(case == "exception" and not booking_first))
                    self.assertEqual(resource.blocks.count(), int(case in {"closure", "maintenance"} and not booking_first))
                    self.assertEqual(resource.operating_periods.get(weekday=0).opens_minute,
                                     390 if case == "hours" and not booking_first else 360)
