from django.core.management.base import BaseCommand

from commerce.service import expire_overdue_orders


class Command(BaseCommand):
    help = "Transition overdue pending-payment membership orders to terminal expired status."

    def handle(self, *args, **options):
        count = expire_overdue_orders()
        self.stdout.write(f"Expired {count} overdue pending order(s).")
