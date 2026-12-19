from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from commerce.tax import seed_demo_checkout_profile


class Command(BaseCommand):
    help = "Enable synthetic checkout locally without changing existing tax profiles."

    def handle(self, *args, **options):
        try:
            created = seed_demo_checkout_profile()
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None
        self.stdout.write("Published a synthetic checkout tax fixture." if created else "Kept the existing tax profiles.")
