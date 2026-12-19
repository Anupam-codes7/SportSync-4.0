import time
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User, VenueRoleAssignment
from accounts.security import lock_accounts
from coaching.attendance import Method, Status, finalize, write_decision
from coaching.enrolment_state import Seat, transition
from coaching.models import AttendanceFinalization, TrainingEnrolment, TrainingProgramme, TrainingSession
from reservations.models import Reservation

from .seed_demo_training import reference


class Command(BaseCommand):
    help = "Add a finalized historical attendance example using existing local synthetic participants."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED:
            raise CommandError("Attendance fixtures require the isolated local environment.")
        programme = TrainingProgramme.objects.filter(name="First Touch Under Pressure", is_synthetic=True,
                                                     venue__slug="demo-velocity-arena", venue__is_synthetic=True).first()
        if programme is None:
            raise CommandError("Seed the local training and enrolment fixtures first.")
        ref = reference(f"{programme.reference}/Previous practice")
        historical = TrainingSession.objects.filter(reference=ref, batch__is_synthetic=True,
                                                    status=TrainingSession.Status.COMPLETED).first()
        if historical is None:
            raise CommandError("The completed demonstration session is unavailable.")
        if AttendanceFinalization.objects.filter(session=historical).exists():
            self.stdout.write("Created 0 synthetic attendance decisions. The historical fixture already exists.")
            return

        candidates = User.objects.filter(
            email__endswith="@enrolment.sportsync.test", training_enrolments__is_synthetic=True,
            is_active=True, email_verified_at__isnull=False,
        ).order_by("pk").distinct()
        participant_ids = []
        for customer in candidates:
            if customer.has_usable_password() or customer.venue_roles.exists():
                continue
            if (Reservation.objects.filter(customer=customer, status=Reservation.Status.CONFIRMED, starts_at__lt=historical.ends_at,
                                           ends_at__gt=historical.starts_at).exists()
                    or customer.training_enrolments.filter(status=Seat.CONFIRMED, session__starts_at__lt=historical.ends_at,
                                                           session__ends_at__gt=historical.starts_at).exists()):
                continue
            participant_ids.append(customer.pk)
            if len(participant_ids) == 5:
                break
        if len(participant_ids) < 5:
            raise CommandError("Five eligible synthetic customers are required. Run seed_demo_enrolments first.")
        admin = User.objects.filter(email="attendance-seed@coaching.sportsync.test").first()
        if admin is None:
            admin = User.objects.create_user("attendance-seed@coaching.sportsync.test", first_name="Demo Attendance",
                                             last_name="Administrator", email_verified_at=timezone.now())
            VenueRoleAssignment.objects.create(user=admin, venue=programme.venue, role=VenueRoleAssignment.Role.ADMIN, granted_by=admin)
        elif admin.has_usable_password() or not admin.venue_roles.filter(
            venue=programme.venue, role=VenueRoleAssignment.Role.ADMIN, revoked_at__isnull=True,
        ).exists():
            raise CommandError("The attendance fixture actor address is already in use.")

        accounts = lock_accounts(admin.pk, *participant_ids)
        session = TrainingSession.objects.select_for_update().get(pk=historical.pk)
        if session.enrolments.exists() or session.facility.participant_capacity < 5 or session.enrolment_capacity not in (None, 5):
            raise CommandError("The historical fixture session has an existing roster or incompatible capacity.")
        session.enrolment_capacity = 5
        session.save(update_fields=["enrolment_capacity"])
        coach = session.coaches.get().user
        scenarios = ((Status.PRESENT, -12), (Status.LATE, 14), (Status.ABSENT, None), (Status.EXCUSED, None), (Status.LATE, 16))
        for customer_id, (status, offset) in zip(participant_ids, scenarios, strict=True):
            enrolment = transition(TrainingEnrolment(session=session, customer=accounts[customer_id], is_synthetic=True),
                                   Seat.CONFIRMED, admin, at=session.starts_at - timedelta(days=1))
            record = write_decision(enrolment, status, Method.ROSTER, coach,
                                    checked_at=session.starts_at + timedelta(minutes=offset) if offset is not None else None)
        write_decision(enrolment, Status.EXCUSED, Method.CORRECTION, admin, record=record,
                       reason="Synthetic example: authorized early departure with a retained original check-in.")
        finalize(admin, session.pk, "", "Synthetic historical roster reviewed.", time.time() + 60)
        self.stdout.write("Created 5 synthetic attendance records, 1 correction and 1 historical finalization.")
