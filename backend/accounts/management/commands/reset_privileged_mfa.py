from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import ApiGrant, PrivilegedFactor, User
from accounts.security import is_privileged


class Command(BaseCommand):
    help = "Clear a privileged factor after independently verifying the account holder."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--confirm-verified-owner", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        if not options["confirm_verified_owner"]:
            raise CommandError("Independently verify the account holder and record authorization before confirming.")
        try:
            email = User.objects.normalize_email(options["email"])
            account = User.objects.match_email(User.objects.select_for_update().get(email=email), email)
        except User.DoesNotExist:
            raise CommandError("No matching privileged account.") from None
        if not is_privileged(account):
            raise CommandError("No matching privileged account.")
        PrivilegedFactor.objects.filter(user=account).delete()
        ApiGrant.objects.filter(user=account).delete()
        account.session_version += 1
        account.save(update_fields=["session_version"])
        self.stdout.write("Factor cleared and sessions revoked. Fresh sign-in and enrollment are required.")
