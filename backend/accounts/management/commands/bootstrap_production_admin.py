import sys
import warnings
from getpass import GetPassWarning

from django.conf import settings
from django.core.management.base import CommandError
from django.db import connection

from .provision_identity import Command as LocalProvisioningCommand


class Command(LocalProvisioningCommand):
    help = "Create a dedicated production administrator after independent operator verification."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--expected-host", required=True)
        parser.add_argument("--expected-schema", required=True)
        parser.add_argument("--confirm-verified-identity", action="store_true", required=True)

    def handle(self, *args, **options):
        if (settings.DEBUG or not settings.IDENTITY_PRODUCTION_ENABLED
                or not settings.PRODUCTION_ADMIN_HOST or not settings.PRIVILEGED_MFA_REQUIRED
                or not settings.MFA_ENCRYPTION_KEY or not options["confirm_verified_identity"]):
            raise CommandError("An approved production Admin and independently verified operator identity are required.")
        self.validate_target(options["expected_host"], options["expected_schema"])
        if not sys.stdin.isatty():
            raise CommandError("Use a private interactive terminal for password entry.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            try:
                self.create_superadmin(options["email"], environment="production")
            except GetPassWarning:
                raise CommandError("Secure password entry is unavailable.") from None

    @staticmethod
    def validate_target(host, schema):
        profile = connection.settings_dict
        if (connection.vendor != "mysql" or (profile["HOST"], profile["NAME"]) != (host, schema)
                or profile["OPTIONS"].get("ssl_mode") != "VERIFY_IDENTITY"):
            raise CommandError("The configured MySQL target does not match the approved TLS profile.")
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE(), VERSION(), @@version_comment")
            actual_schema, version, vendor = cursor.fetchone()
            cursor.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
            cipher = cursor.fetchone()
        if (actual_schema != schema or not version.startswith("8.4.")
                or "MySQL" not in vendor or not cipher or not cipher[1]):
            raise CommandError("The connected database is not the approved encrypted MySQL 8.4 target.")
