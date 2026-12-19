import time
from datetime import timedelta
from io import StringIO
from types import SimpleNamespace

from django.core.management import call_command
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from coaching import test_scheduling
from coaching.attendance import Method, correct, finalize, write_decision
from coaching.models import AttendanceFinalization
from coaching.test_attendance import client_for, setup_attendance
from .models import Achievement, Award, AwardEvent
from .service import evaluate, summarize

BASE = "/api/v1/progress/me/"


def complete(case):
    end = timezone.now() - timedelta(hours=1)
    case.session.starts_at = end - timedelta(hours=1)
    case.session.ends_at = end
    case.session.status = "completed"
    case.session.completed_at = end
    case.session.save()
    write_decision(case.confirmed, "present", Method.ROSTER, case.admin, checked_at=case.session.starts_at)
    write_decision(case.another, "late", Method.ROSTER, case.admin, checked_at=case.session.starts_at)


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class ProgressTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_attendance(cls)
        complete(cls)
        call_command("seed_achievements", stdout=StringIO())

    def test_finalization_and_ownership(self):
        self.assertEqual(client_for(self.customer).get(BASE).json()["statistics"]["attended"], 0)
        with self.captureOnCommitCallbacks(execute=True):
            finalize(self.admin, self.session.pk, "", "", time.time() + 60)
        first = client_for(self.customer).get(BASE).json()
        self.assertEqual(first["statistics"]["attendance"], {"present": 1, "late": 0, "absent": 0, "excused": 0})
        self.assertEqual(first["statistics"]["attended"], 1)
        self.assertEqual(client_for(self.second_customer).get(BASE).json()["statistics"]["attendance"]["late"], 1)
        self.assertEqual(client_for(self.third_customer).get(BASE).json()["statistics"]["attended"], 0)
        self.assertEqual(client_for(self.reception).get(BASE).status_code, 403)
        self.assertEqual(client_for(self.third_customer).get(BASE + "achievements/first-move/").json()["history"], [])
        self.assertEqual(client_for(self.customer).get(BASE + "timeline/").json()["results"][0]["status"], "present")

    def test_correction_invalidation_and_requalification_keep_original_award(self):
        AttendanceFinalization.objects.create(session=self.session, actor=self.admin)
        evaluate(self.customer.pk)
        award = Award.objects.get(customer=self.customer)
        first = award.earned_at
        for revision, status in enumerate(("excused", "late"), 1):
            with self.captureOnCommitCallbacks(execute=True):
                correct(self.admin, self.session.pk, self.confirmed.reference, status, "Reviewed attendance evidence",
                        revision, time.time() + 60, amend_finalized=True)
        award.refresh_from_db()
        self.assertTrue(award.eligible)
        self.assertEqual(award.earned_at, first)
        self.assertEqual(list(award.history.values_list("kind", flat=True)), ["earned", "invalidated", "requalified"])
        self.assertEqual(award.history.first().evidence["sessions"][0]["revision"], 1)
        evaluate(self.customer.pk)
        self.assertEqual(award.history.count(), 3)

    def test_seed_and_thresholds(self):
        output = StringIO()
        call_command("seed_achievements", stdout=output)
        self.assertIn("Created 0", output.getvalue())
        self.assertEqual(Achievement.objects.count(), 10)
        day = self.session.local_date
        records = []
        for index in range(5):
            sport = SimpleNamespace(name=f"Sport {index % 3}")
            programme = SimpleNamespace(pk=index, sport_id=index % 3, sport=sport, name="Training")
            session = SimpleNamespace(reference=index, local_date=day + timedelta(weeks=index + (index == 4)),
                                      batch=SimpleNamespace(programme=programme))
            records.append(SimpleNamespace(pk=index, revision=1, status="present",
                                           enrolment=SimpleNamespace(session=session)))
        stats, witnesses = summarize(records)
        self.assertEqual(stats["longestStreak"], 4)
        self.assertEqual(len(witnesses["sports"]), 3)
        self.assertEqual(len(witnesses["present"]), 5)

    def test_cancelled_session_cannot_support_active_award(self):
        AttendanceFinalization.objects.create(session=self.session, actor=self.admin)
        evaluate(self.customer.pk)
        type(self.session).objects.filter(pk=self.session.pk).update(
            status="cancelled", cancellation_reason="Synthetic correction", completed_at=None,
            cancelled_at=timezone.now(), allocation_key=None,
        )
        stats, _ = evaluate(self.customer.pk)
        self.assertEqual(stats["attended"], 0)
        self.assertFalse(Award.objects.get(customer=self.customer).eligible)


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class AwardConcurrencyTests(TransactionTestCase):
    compete = test_scheduling.SchedulingConcurrencyTests.compete

    def test_parallel_evaluations_create_one_award_and_event(self):
        if connection.vendor != "mysql":
            self.skipTest("Requires independent MySQL connections")
        setup_attendance(self)
        complete(self)
        call_command("seed_achievements", stdout=StringIO())
        AttendanceFinalization.objects.create(session=self.session, actor=self.admin)

        def run():
            _, rows = evaluate(self.customer.pk)
            return 200 if rows[0]["state"] == "earned" else 409

        self.assertEqual(self.compete([run, run], "accounts_user", self.customer), [200, 200])
        self.assertEqual(Award.objects.count(), 1)
        self.assertEqual(AwardEvent.objects.count(), 1)
