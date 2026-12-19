from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from accounts.security import lock_accounts
from catalogue.models import Facility
from coaching.enrolment_service import EnrolmentError, admit, cancel
from coaching.models import EnrolmentRequest, TrainingSession
from reservations.service import digest

from .seed_demo_training import reference


SCENARIOS = (
    ("First Touch Under Pressure", "Weekday", 4, ()),
    ("Freestyle Efficiency", "Weekday", 3, ("enrol", "enrol")),
    ("Rally Foundations", "Weekend", 2, ("enrol", "enrol", "waitlist")),
    ("Track Movement Lab", "Weekend", 1, ("enrol", "waitlist")),
)


class Command(BaseCommand):
    help = "Seed synthetic capacities, confirmed seats, waitlists, a cancellation and a promotion."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED:
            raise CommandError("Enrolment fixtures require the isolated local environment.")
        configured = created = 0
        for index, (name, day, limit, actions) in enumerate(SCENARIOS, start=1):
            # Select the Phase 4B seed's exact reference. Browser and staff-created sessions are independent.
            fixture = TrainingSession.objects.filter(batch__programme__name=name, batch__is_synthetic=True,
                                                     batch__programme__venue__slug="demo-velocity-arena").first()
            if fixture is None:
                raise CommandError("Seed the synthetic training batches and sessions first.")
            occurrence = "Midweek practice" if day == "Weekday" else "Weekend practice"
            session_ref = reference(f"{fixture.batch.programme.reference}/{occurrence}")
            initial = TrainingSession.objects.get(reference=session_ref)
            if (initial.status != TrainingSession.Status.SCHEDULED or initial.starts_at <= timezone.now()
                    or initial.enrolment_capacity not in (None, limit)
                    or initial.enrolments.filter(is_synthetic=False).exists()):
                continue
            users = []
            for person, action in enumerate(actions, start=1):
                key = f"demo-enrolment-{index}-{person}-{session_ref}"
                email = f"group-{index}-athlete-{person}@enrolment.sportsync.test"
                user = User.objects.filter(email=email).first()
                if user is None:
                    user = User.objects.create_user(email, first_name="Demo Athlete", last_name=f"{index}.{person}",
                                                    email_verified_at=timezone.now())
                elif not EnrolmentRequest.objects.filter(actor=user, key_digest=digest(key), enrolment__is_synthetic=True).exists():
                    raise CommandError("A synthetic enrolment account address is already in use.")
                users.append((user, key, action))
            lock_accounts(*(user.pk for user, _, _ in users))
            session = TrainingSession.objects.select_for_update().get(reference=session_ref)
            if session.status != TrainingSession.Status.SCHEDULED or session.starts_at <= timezone.now():
                raise CommandError("The synthetic session changed during seeding.")
            if session.enrolment_capacity is None:
                facility = Facility.objects.select_for_update().get(pk=session.facility_id)
                if limit > facility.participant_capacity or session.enrolments.exists():
                    raise CommandError("The synthetic session's capacity or enrolments changed during seeding.")
                session.enrolment_capacity = limit
                session.save(update_fields=["enrolment_capacity"])
                configured += 1
            elif session.enrolment_capacity != limit or session.enrolments.filter(is_synthetic=False).exists():
                raise CommandError("The synthetic session's capacity or enrolments changed during seeding.")
            tickets = []
            for user, key, action in users:
                ticket, repeated = admit(user, session.pk, user.pk, action, key, synthetic=True)
                if isinstance(ticket, EnrolmentError):
                    raise CommandError(str(ticket))
                created += int(not repeated)
                tickets.append(ticket)
            if index == len(SCENARIOS) and tickets:
                cancel(tickets[0].customer, tickets[0], "Synthetic example cancellation.", f"demo-cancel-{session.reference}")
        self.stdout.write(f"Configured {configured} synthetic capacities and created {created} synthetic enrolments.")
