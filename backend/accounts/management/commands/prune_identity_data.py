from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import ApiGrant, AuthRateBucket, EmailProof, GoogleChallenge


class Command(BaseCommand):
    help = "Delete expired identity proofs, API grants and rate-limit buckets."

    def handle(self, *args, **options):
        now = timezone.now()
        for model in (AuthRateBucket, EmailProof, GoogleChallenge, ApiGrant):
            count, _ = model.objects.filter(expires_at__lte=now).delete()
            self.stdout.write(f"{model._meta.verbose_name_plural}: {count} expired rows removed.")
