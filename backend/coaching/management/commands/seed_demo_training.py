from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from coaching.models import TrainingBatch, TrainingProgramme, TrainingSession
from coaching.records import programme_records
from coaching.scheduling import (
    Status, assignment, interval_conflicts, lock_resources, occurrence_times, store_occurrence, terminate_session, venue_zone,
)
from reservations.service import confirmed_intervals, training_intervals
from catalogue.availability import interval_schedule_issue


def reference(key):
    return uuid5(NAMESPACE_URL, "sportsync.local/training/" + key)


class Command(BaseCommand):
    help = "Create local training batches and representative, conflict-checked demonstration sessions."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED:
            raise CommandError("Training fixtures require the isolated local environment.")
        self.seed_training()

    def seed_training(self):
        programmes = list(programme_records().filter(
            is_synthetic=True, status="published", venue__slug="demo-velocity-arena", venue__is_synthetic=True,
        ))
        if not programmes:
            raise CommandError("Seed the local coaching catalogue before adding training sessions.")
        created_batches = created_sessions = 0
        labels = ("Weekend practice", "Midweek practice", "Previous practice")
        for programme in programmes:
            TrainingProgramme.objects.select_for_update().get(pk=programme.pk)
            coaches = list(programme.coaches.all())
            facilities = list(programme.facilities.all())
            if not coaches or not facilities:
                continue
            actor = coaches[0].user  # Fixture provenance belongs to a synthetic local account.
            coach_ids = {coach.pk for coach in coaches}
            facility = lock_resources({facilities[0].pk}, coach_ids)[facilities[0].pk]
            zone = venue_zone(programme.venue)
            assignment(programme, facility, coach_ids, publishing=True)
            batch, created = TrainingBatch.objects.get_or_create(reference=reference(str(programme.reference)), defaults={
                "programme": programme, "name": programme.name + " · Demo group",
                "created_by": actor, "updated_by": actor, "is_synthetic": True,
            })
            if not batch.is_synthetic or batch.programme_id != programme.pk:
                raise CommandError("The demonstration batch reference is already in use.")
            created_batches += created
            today = timezone.localdate(timezone=zone)
            for kind in labels:
                session_ref = reference(f"{programme.reference}/{kind}")
                existing = TrainingSession.objects.filter(reference=session_ref).first()
                if existing:
                    if existing.batch_id != batch.pk:
                        raise CommandError("The demonstration session reference is already in use.")
                    continue
                past = kind == "Previous practice"
                weekday = 5 if kind == "Weekend practice" else 2
                offset = (weekday - today.weekday()) % 7 or 7
                if past:
                    offset = -((today.weekday() - weekday) % 7 or 7)
                for week in range(8):
                    day = today + timedelta(days=offset + week * (-7 if past else 7))
                    occurrence = occurrence_times({"dates": [day.isoformat()], "startTime": "10:00", "endTime": "11:00"}, zone)[0]
                    _, start, end = occurrence
                    if past:
                        if (interval_schedule_issue(facility, start, end, zone)
                                or confirmed_intervals(facility, start, end).exists()
                                or training_intervals(facility, start, end).exists()
                                or TrainingSession.objects.filter(coaches__in=coach_ids, starts_at__lt=end, ends_at__gt=start)
                                .exclude(status=Status.CANCELLED).exists()):
                            continue
                    elif interval_conflicts(batch, facility, coach_ids, [occurrence], zone)[0]["message"]:
                        continue
                    session = store_occurrence(batch, facility, coaches, occurrence, zone, Status.SCHEDULED, actor, reference=session_ref)
                    if past:
                        terminate_session(session, actor, "complete")
                    created_sessions += 1
                    break
                else:
                    raise CommandError("No suitable interval was found for a demonstration occurrence.")
        self.stdout.write(f"Created {created_batches} synthetic training batches and {created_sessions} sessions.")
