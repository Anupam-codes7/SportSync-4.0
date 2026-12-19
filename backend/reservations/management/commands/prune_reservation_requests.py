from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from reservations.models import ReservationRequest


class Command(BaseCommand):
    help = "Prune expired reservation idempotency records without deleting reservations."

    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED:
            raise CommandError("This command is limited to the approved local environment.")
        cutoff = timezone.now() - timedelta(days=max(7, settings.RESERVATION_IDEMPOTENCY_DAYS))
        expired = ReservationRequest.objects.filter(created_at__lt=cutoff)
        count = 0
        while ids := list(expired.order_by("pk").values_list("pk", flat=True)[:500]):
            removed, _ = expired.filter(pk__in=ids).delete()
            count += removed
        self.stdout.write(f"Pruned {count} expired idempotency records.")
