from django.core.management.base import BaseCommand
from django.utils import timezone

from coaching.enrolment_state import Seat, close_waitlist
from coaching.models import TrainingSession
from config.mysql_transactions import mysql_transaction


@mysql_transaction(lambda: RuntimeError("Training inventory is busy. Retry expiry."))
def expire(session_id):
    session = TrainingSession.objects.select_for_update().get(pk=session_id)
    if session.starts_at <= timezone.now():
        close_waitlist(session)


class Command(BaseCommand):
    help = "Record expiry of unpromoted waitlist places after training sessions start."

    def handle(self, *args, **options):
        sessions = list(TrainingSession.objects.filter(
            starts_at__lte=timezone.now(), enrolments__status=Seat.WAITLISTED,
        ).order_by("pk").values_list("pk", flat=True).distinct())
        for session_id in sessions:
            expire(session_id)
        self.stdout.write(f"Checked {len(sessions)} started training sessions for waitlist expiry.")
