from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, time, timedelta
from threading import Event
from zoneinfo import ZoneInfo

from django.db import IntegrityError, close_old_connections, connection, connections, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from accounts.models import User, VenueRoleAssignment
from accounts.views import InvalidInput
from catalogue.models import Facility, FacilityBlock, OperatingPeriod, ScheduleException, Sport, Venue
from reservations.models import Reservation
from reservations.service import InventoryConflict, ReservationError, create_reservation, ensure_inventory_preserves_reservations

from .models import CoachProfile, SessionChange, TrainingBatch, TrainingProgramme, TrainingSession
from .scheduling import occurrence_times


BASE = "/api/v1/coaching/staff/schedule/"
ZONE = ZoneInfo("Asia/Kolkata")


def setup_schedule(case):
    def user(name):
        return User.objects.create_user(name + "@training.test", email_verified_at=timezone.now())

    case.admin = user("admin")
    case.second_admin = user("second-admin")
    case.reception = user("reception")
    case.trainer = user("coach")
    case.other = user("coach-two")
    case.customer = user("customer")
    case.sport = Sport.objects.create(slug="football", name="Football", is_published=True)
    base = dict(is_published=True, time_zone=ZONE.key)
    case.first = Venue.objects.create(slug="first", name="First venue", **base)
    case.second = Venue.objects.create(slug="second", name="Second venue", **base)
    case.first.sports.add(case.sport)
    case.second.sports.add(case.sport)
    for account, venue, role in (
        (case.admin, case.first, "admin"), (case.second_admin, case.second, "admin"),
        (case.trainer, case.first, "coach"), (case.trainer, case.second, "coach"), (case.other, case.first, "coach"),
        (case.reception, case.first, "receptionist"),
    ):
        VenueRoleAssignment.objects.create(user=account, venue=venue, role=role, granted_by=case.admin)
    case.coach = CoachProfile.objects.create(user=case.trainer, display_name="Primary trainer", primary_sport=case.sport,
                                            experience_years=7, status="published")
    case.other_coach = CoachProfile.objects.create(user=case.other, display_name="Second trainer", primary_sport=case.sport,
                                                  experience_years=5, status="published")
    case.coach.venues.add(case.first, case.second)
    case.other_coach.venues.add(case.first)

    def facility(venue, slug):
        result = Facility.objects.create(venue=venue, slug=slug, name=slug.capitalize(), facility_type="pitch",
                                         participant_capacity=24, is_published=True)
        result.sports.add(case.sport)
        OperatingPeriod.objects.bulk_create([
            OperatingPeriod(facility=result, weekday=weekday, opens_minute=360, closes_minute=1320)
            for weekday in range(7)
        ])
        return result

    case.pitch = facility(case.first, "pitch")
    case.backup = facility(case.first, "backup")
    case.remote = facility(case.second, "remote")

    def batch(venue, actor, coaches, name):
        programme = TrainingProgramme.objects.create(name=name, venue=venue, sport=case.sport, status="published", level="beginner")
        programme.coaches.set(coaches)
        return TrainingBatch.objects.create(programme=programme, name=name + " batch", created_by=actor, updated_by=actor)

    case.batch = batch(case.first, case.admin, [case.coach, case.other_coach], "First programme")
    case.remote_batch = batch(case.second, case.second_admin, [case.coach], "Second programme")
    case.day = timezone.localdate(timezone=ZONE) + timedelta(days=3)
    case.start = datetime.combine(case.day, time(10), tzinfo=ZONE).astimezone(UTC)


def proposal(case, **overrides):
    return {
        "batch": case.batch.pk, "facility": case.pitch.pk, "coaches": [case.coach.pk],
        "dates": [case.day.isoformat()], "startTime": "10:00", "endTime": "11:00", "action": "publish", **overrides,
    }


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class SchedulingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_schedule(cls)

    def setUp(self):
        self.client.force_login(self.admin)

    def create(self, expected=201, **overrides):
        response = self.client.post(BASE + "sessions/", proposal(self, **overrides), content_type="application/json")
        self.assertEqual(response.status_code, expected, response.content)
        return response.json()

    def update(self, reference, action, revision=1, expected=200, **changes):
        response = self.client.patch(BASE + f"sessions/{reference}/", {"action": action, "revision": revision, **changes},
                                     content_type="application/json")
        self.assertEqual(response.status_code, expected, response.content)
        return response.json()

    def test_batch_scope_and_programme_integrity(self):
        response = self.client.post(BASE + "batches/", {"name": "Midweek", "programme": self.batch.programme_id},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        reference = response.json()["batch"]["reference"]
        self.assertEqual(self.client.patch(BASE + f"batches/{reference}/", {"name": "Evening"}, content_type="application/json").status_code, 200)
        self.assertEqual(TrainingBatch.objects.get(reference=reference).programme, self.batch.programme)
        self.assertEqual(self.client.post(BASE + "batches/", {"name": "Outside", "programme": self.remote_batch.programme_id},
                                          content_type="application/json").status_code, 404)
        self.create()
        path = f"/api/v1/coaching/staff/programmes/{self.batch.programme.reference}/"
        for edit in ({"status": "draft"}, {"coaches": [self.other_coach.pk]}, {"facilities": [self.backup.pk]}):
            self.assertEqual(self.client.patch(path, edit, content_type="application/json").status_code, 400)

    def test_local_conversion_day_boundary_and_dst(self):
        made = self.create()["results"][0]
        self.assertEqual(made["startsAt"], self.start.isoformat())
        self.assertTrue(made["localStartsAt"].endswith("10:00:00+05:30"))
        self.assertEqual(made["durationMinutes"], 60)
        self.assertEqual(made["timeZone"], "Asia/Kolkata")
        payload = proposal(self, startTime="01:30", endTime="04:00", dates=["2026-11-01"])
        with self.assertRaises(InvalidInput):
            occurrence_times(payload, ZoneInfo("America/New_York"))
        with self.assertRaises(InvalidInput):
            occurrence_times({**payload, "dates": ["2026-03-08"], "startTime": "02:30"}, ZoneInfo("America/New_York"))
        self.create(400, dates=["2026-02-30"])
        self.create(400, startTime="21:00", endTime="07:00")
        self.create(409, startTime="21:00", endTime="07:00", endNextDay=True)
        OperatingPeriod.objects.filter(facility=self.pitch, weekday=self.day.weekday()).update(closes_minute=1440)
        OperatingPeriod.objects.filter(facility=self.pitch, weekday=(self.day.weekday() + 1) % 7).update(opens_minute=0)
        overnight = self.create(startTime="23:00", endTime="01:00", endNextDay=True)["results"][0]
        self.assertEqual(overnight["durationMinutes"], 120)
        self.assertTrue(overnight["localEndsAt"].startswith((self.day + timedelta(days=1)).isoformat()))
        self.create(409, dates=[(self.day - timedelta(days=5)).isoformat()])

    def test_facility_hours_closures_and_inventory_guard(self):
        self.create(409, startTime="05:50", endTime="06:10")
        block = FacilityBlock.objects.create(facility=self.pitch, kind="maintenance",
                                              starts_at=self.start + timedelta(minutes=10), ends_at=self.start + timedelta(minutes=30))
        self.assertIn("maintenance", self.create(409)["message"])
        block.delete()
        self.create()
        with self.assertRaises(InventoryConflict):
            with transaction.atomic():
                ScheduleException.objects.create(facility=self.pitch, date=self.day)
                ensure_inventory_preserves_reservations(self.pitch)
        self.assertFalse(ScheduleException.objects.filter(facility=self.pitch).exists())

    def test_facility_and_cross_venue_coach_conflicts_allow_adjacency(self):
        self.create(coaches=[self.coach.pk, self.other_coach.pk])
        self.assertIn("coach", self.create(409, facility=self.backup.pk, coaches=[self.other_coach.pk])["message"])
        self.assertIn("facility", self.create(409, coaches=[self.other_coach.pk], startTime="10:15")["message"])
        self.create(startTime="11:00", endTime="12:00")
        self.client.force_login(self.second_admin)
        self.assertIn("coach", self.create(409, batch=self.remote_batch.pk, facility=self.remote.pk, startTime="10:15")["message"])
        self.create(400, batch=self.remote_batch.pk, facility=self.remote.pk, coaches=[self.other_coach.pk])
        self.create(400, batch=self.remote_batch.pk, facility=self.pitch.pk)

    def test_booking_blocks_training_and_training_blocks_booking(self):
        create_reservation(self.customer, self.first.slug, self.pitch.slug, self.start, "existing-booking")
        visitor = User.objects.create_user("visitor@training.test", email_verified_at=timezone.now())
        self.assertIn("reservation", self.create(409)["message"])
        training = self.create(facility=self.backup.pk)["results"][0]
        booking = self.client.get(f"/api/v1/venues/{self.first.slug}/facilities/{self.backup.slug}/booking-availability/?date={self.day}")
        self.assertEqual(booking.status_code, 200, booking.content)
        slot = next(item for item in booking.json()["slots"] if item["startsAt"] == self.start.isoformat())
        self.assertTrue(slot["occupied"])
        self.assertNotIn("training", str(slot))
        with self.assertRaises(ReservationError) as error:
            create_reservation(visitor, self.first.slug, self.backup.slug, self.start, "cannot-book")
        self.assertEqual(error.exception.code, "slot_occupied")
        self.update(training["reference"], "cancel", reason="Fixture cancellation")
        saved, _ = create_reservation(visitor, self.first.slug, self.backup.slug, self.start, "can-book-after-cancel")
        self.assertEqual(saved["status"], "confirmed")

    def test_previews_drafts_and_rescheduling_recheck_and_archive_history(self):
        draft = self.create(action="draft")["results"][0]
        blocker = self.create(facility=self.backup.pk)["results"][0]
        self.update(draft["reference"], "publish", expected=409)
        self.update(blocker["reference"], "cancel", reason="Coach unavailable")
        published = self.update(draft["reference"], "publish")["session"]
        self.assertEqual(published["status"], "scheduled")
        self.create(facility=self.backup.pk, startTime="11:00", endTime="12:00", coaches=[self.other_coach.pk])
        edit = {key: value for key, value in proposal(self, facility=self.backup.pk, startTime="11:00", endTime="12:00").items()
                if key not in ("batch", "action")}
        self.update(draft["reference"], "edit", revision=2, expected=409, **edit)
        self.update(draft["reference"], "cancel", expected=409, reason="Stale revision")
        self.update(draft["reference"], "complete", revision=2, expected=400)
        self.update(draft["reference"], "cancel", revision=2, reason="Staff cancellation")
        session = TrainingSession.objects.get(reference=draft["reference"])
        self.assertEqual(session.status, "cancelled")
        self.assertEqual(session.facility, self.pitch)
        self.assertEqual(session.cancellation_reason, "Staff cancellation")
        self.assertIsNone(session.allocation_key)
        self.assertEqual(list(session.changes.values_list("snapshot__status", flat=True)), ["draft", "scheduled", "cancelled"])
        self.update(draft["reference"], "publish", revision=3, expected=400)
        self.create()

    def test_recurring_preview_is_read_only_and_conflicting_series_is_atomic(self):
        second = self.day + timedelta(days=2)
        ScheduleException.objects.create(facility=self.pitch, date=second)
        days = [self.day.isoformat(), second.isoformat()]
        preview = self.create(200, dates=days, action="preview")
        self.assertEqual(len(preview["occurrences"]), 2)
        self.assertFalse(preview["occurrences"][0]["message"])
        self.assertIn("closed", preview["occurrences"][1]["message"])
        self.create(409, dates=days)
        self.assertFalse(TrainingSession.objects.exists())
        self.assertFalse(SessionChange.objects.exists())
        self.create(400, dates=[days[0], days[0]])
        ScheduleException.objects.filter(facility=self.pitch).delete()
        self.assertEqual(len(self.create(dates=days)["results"]), 2)
        self.create(409, dates=days)
        self.assertEqual(TrainingSession.objects.count(), 2)

    def test_public_and_private_schedule_visibility_and_elapsed_completion(self):
        session = self.create()["results"][0]
        draft = self.create(action="draft", startTime="15:00", endTime="16:00")["results"][0]
        cancelled = self.create(startTime="16:00", endTime="17:00")["results"][0]
        self.update(cancelled["reference"], "cancel", reason="Internal operations note")
        detail = f"/api/v1/coaching/programmes/{self.batch.programme.reference}/schedule/"
        response = self.client.get(detail).json()
        self.assertEqual([item["reference"] for item in response["results"]], [session["reference"]])
        self.assertNotIn("cancellationReason", response["results"][0])
        self.assertEqual(self.client.get(f"/api/v1/coaching/coaches/{self.other_coach.reference}/schedule/").json()["results"], [])
        elapsed = timezone.now() - timedelta(hours=1)
        stored = TrainingSession.objects.get(reference=session["reference"])
        TrainingSession.objects.filter(pk=stored.pk).update(starts_at=elapsed - timedelta(hours=1), ends_at=elapsed)
        self.assertEqual(self.client.get(BASE + f"sessions/{stored.reference}/").json()["session"]["timing"], "elapsed")
        self.assertEqual(TrainingSession.objects.get(pk=stored.pk).status, "scheduled")
        self.update(stored.reference, "complete")
        self.client.force_login(self.trainer)
        response = self.client.get("/api/v1/coaching/me/sessions/").json()
        self.assertEqual({item["reference"] for item in response["history"]}, {str(stored.reference), cancelled["reference"]})
        self.assertNotIn("Internal operations note", str(response))
        self.assertNotIn(draft["reference"], str(response))
        self.client.force_login(self.other)
        self.assertEqual(self.client.get("/api/v1/coaching/me/sessions/").json(), {"upcoming": [], "history": []})

    def test_session_constraints_and_authorization(self):
        session = self.create()["results"][0]
        for values in ({"ends_at": self.start}, {"status": "cancelled"}, {"status": "completed"}, {"revision": 0}):
            with self.assertRaises(IntegrityError), transaction.atomic():
                TrainingSession.objects.filter(reference=session["reference"]).update(**values)
        for role in (self.trainer, self.reception, self.customer):
            self.client.force_login(role)
            self.assertEqual(self.client.get(BASE + "options/").status_code, 403)
            self.create(403)
        self.client.force_login(self.second_admin)
        self.assertEqual(self.client.get(BASE + f"sessions/{session['reference']}/").status_code, 404)
        self.update(session["reference"], "cancel", expected=404, reason="Out of scope")
        calendar = self.client.get(BASE + f"calendar/?date={self.day}").json()
        self.assertEqual(calendar["results"], [])
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.post(BASE + "sessions/", proposal(self), content_type="application/json").status_code, 403)


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class SchedulingConcurrencyTests(TransactionTestCase):
    def setUp(self):
        setup_schedule(self)

    def compete(self, operations, model_table, held_row):
        ready = [Event(), Event()]

        def runner(index, operation):
            close_old_connections()
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT CONNECTION_ID()")
                    connection_id = cursor.fetchone()[0]

                def observe(execute, sql, params, many, context):
                    if model_table in sql and "FOR UPDATE" in sql:
                        ready[index].set()
                    return execute(sql, params, many, context)

                with connection.execute_wrapper(observe):
                    return connection_id, operation()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            with transaction.atomic():
                type(held_row).objects.select_for_update().get(pk=held_row.pk)
                futures = [executor.submit(runner, index, operation) for index, operation in enumerate(operations)]
                for event in ready:
                    self.assertTrue(event.wait(5), "Independent transaction did not reach the contested lock.")
            results = [future.result(timeout=15) for future in futures]
        self.assertEqual(len({key for key, _ in results}), 2)
        return sorted(status for _, status in results)

    def client_for(self, user):
        client = Client()
        client.force_login(user)
        return client

    def schedule(self, client, **changes):
        return client.post(BASE + "sessions/", proposal(self, **changes), content_type="application/json").status_code

    def test_same_facility_reservation_and_training_cannot_both_commit(self):
        admin_client = self.client_for(self.admin)

        def reservation():
            try:
                create_reservation(self.customer, self.first.slug, self.pitch.slug, self.start, "competing-booking")
            except ReservationError as error:
                self.assertEqual(error.code, "slot_occupied")
                return error.status
            return 201

        statuses = self.compete([lambda: self.schedule(admin_client), reservation], "catalogue_facility", self.pitch)
        self.assertEqual(statuses, [201, 409])
        self.assertEqual(Reservation.objects.filter(status="confirmed").count() + TrainingSession.objects.filter(status="scheduled").count(), 1)

    def test_cross_venue_coach_lock_serializes_multiple_coach_assignments(self):
        first = self.client_for(self.admin)
        second = self.client_for(self.second_admin)
        # Holding the shared coach account matches the scheduling lock order and lets both requests reach that lock.
        statuses = self.compete([
            lambda: self.schedule(first, coaches=[self.coach.pk, self.other_coach.pk]),
            lambda: self.schedule(second, batch=self.remote_batch.pk, facility=self.remote.pk),
        ], "accounts_user", self.trainer)
        self.assertEqual(statuses, [201, 409])
        self.assertEqual(TrainingSession.objects.filter(status="scheduled", coaches=self.coach).count(), 1)

    def test_stale_parallel_publish_allows_one_session_revision(self):
        first = self.client_for(self.admin)
        second = self.client_for(self.admin)
        draft = first.post(BASE + "sessions/", proposal(self, action="draft"), content_type="application/json").json()["results"][0]
        path = BASE + f"sessions/{draft['reference']}/"
        def publish(client):
            return client.patch(path, {"action": "publish", "revision": 1}, content_type="application/json").status_code
        statuses = self.compete([lambda: publish(first), lambda: publish(second)], "accounts_user", self.admin)
        self.assertEqual(statuses, [200, 409])
        self.assertEqual(SessionChange.objects.count(), 2)

    def test_two_reschedules_to_one_facility_preserve_the_losing_session(self):
        VenueRoleAssignment.objects.create(user=self.second_admin, venue=self.first, role="admin", granted_by=self.admin)
        programme = TrainingProgramme.objects.create(name="Other local programme", venue=self.first, sport=self.sport,
                                                      status="published", level="intermediate")
        programme.coaches.add(self.other_coach)
        batch = TrainingBatch.objects.create(programme=programme, name="Other local batch",
                                             created_by=self.second_admin, updated_by=self.second_admin)
        first = self.client_for(self.admin)
        second = self.client_for(self.second_admin)
        first_session = first.post(BASE + "sessions/", proposal(self), content_type="application/json").json()["results"][0]
        second_session = second.post(BASE + "sessions/", proposal(
            self, batch=batch.pk, facility=self.backup.pk, coaches=[self.other_coach.pk], startTime="11:00", endTime="12:00",
        ), content_type="application/json").json()["results"][0]

        def reschedule(client, session, coach):
            return client.patch(BASE + f"sessions/{session['reference']}/", {
                "action": "edit", "revision": 1, "facility": self.pitch.pk, "coaches": [coach.pk],
                "dates": [self.day.isoformat()], "startTime": "12:00", "endTime": "13:00",
            }, content_type="application/json").status_code

        statuses = self.compete([
            lambda: reschedule(first, first_session, self.coach),
            lambda: reschedule(second, second_session, self.other_coach),
        ], "catalogue_facility", self.pitch)
        self.assertEqual(statuses, [200, 409])
        self.assertEqual(sorted(TrainingSession.objects.values_list("revision", flat=True)), [1, 2])
        self.assertEqual(TrainingSession.objects.filter(facility=self.pitch, starts_at=self.start + timedelta(hours=2)).count(), 1)

    def test_cancellation_and_competing_customer_booking_release_only_after_commit(self):
        admin_client = self.client_for(self.admin)
        original = admin_client.post(BASE + "sessions/", proposal(self), content_type="application/json").json()["results"][0]
        def cancel():
            return admin_client.patch(BASE + f"sessions/{original['reference']}/", {
                "action": "cancel", "revision": 1, "reason": "Fixture closure",
            }, content_type="application/json").status_code

        def book():
            try:
                create_reservation(self.customer, self.first.slug, self.pitch.slug, self.start, "replacement-booking")
            except ReservationError as error:
                self.assertEqual(error.code, "slot_occupied")
                return error.status
            return 201

        statuses = self.compete([cancel, book], "catalogue_facility", self.pitch)
        self.assertIn(statuses, ([200, 201], [200, 409]))
        self.assertEqual(TrainingSession.objects.get(reference=original["reference"]).status, "cancelled")
        self.assertEqual(book(), 201)
        self.assertEqual(Reservation.objects.filter(status="confirmed").count(), 1)
