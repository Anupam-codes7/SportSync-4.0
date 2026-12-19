from getpass import getpass

from django.conf import settings
from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth.password_validation import validate_password
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone

from catalogue.models import Venue
from config.mysql_transactions import mysql_transaction

from accounts.models import User, VenueRoleAssignment
from accounts.security import lock_accounts


class Command(BaseCommand):
    help = "Provision local privileged accounts and manage venue grants or account suspension."

    def add_arguments(self, parser):
        commands = parser.add_subparsers(dest="action", required=True)
        new = commands.add_parser("create-superadmin")
        new.add_argument("--email", required=True)
        new.add_argument("--confirm-identity", action="store_true", required=True)
        for action in ("grant", "revoke", "suspend", "reactivate"):
            operation = commands.add_parser(action)
            operation.add_argument("--actor", required=True, type=int)
            operation.add_argument("--user", required=True, type=int)
            if action in {"grant", "revoke"}:
                operation.add_argument("--venue", required=True)
                operation.add_argument("--role", required=True, choices=VenueRoleAssignment.Role.values)
            if action in {"grant", "reactivate"}:
                operation.add_argument("--confirm-identity", action="store_true", required=True)

    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED:
            raise CommandError("Privileged provisioning requires the local identity environment.")
        action = options["action"]
        if action == "create-superadmin":
            self.create_superadmin(options["email"])
        else:
            self.change_account(action, options)

    def create_superadmin(self, email, *, environment="local"):
        email = User.objects.normalize_email(email)
        candidate = User(email=email)
        try:
            validate_email(email)
            if User.objects.filter(email=email).exists():
                raise CommandError("Use a separate, unused email for the superadmin.")
            password = getpass("Password: ")
            if password != getpass("Confirm password: "):
                raise CommandError("Passwords do not match.")
            validate_password(password, candidate)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None
        try:
            with transaction.atomic():
                user = User.objects.create_superuser(email, password, email_verified_at=timezone.now())
                self.audit(user, user, ADDITION, "Superadmin created with operator-confirmed identity.")
        except IntegrityError:
            raise CommandError("Could not create the superadmin. Check for an existing email.") from None
        self.stdout.write(f"Created {environment} superadmin #{user.pk}.")

    @mysql_transaction(lambda: CommandError("Account provisioning is busy. Try again."), durable=False)
    def change_account(self, action, options):
        accounts = lock_accounts(options["actor"], options["user"])
        actor = accounts.get(options["actor"])
        user = accounts.get(options["user"])
        if not actor or not actor.is_active or not actor.is_superuser or not actor.email_verified_at:
            raise CommandError("An active verified superadmin actor is required.")
        if not user or user == actor:
            raise CommandError("A separate existing target account is required.")
        if action in {"grant", "revoke"}:
            self.change_role(action, actor, user, options)
        else:
            user.is_active = action == "reactivate"
            user.save(update_fields=["is_active"])
            self.audit(actor, user, CHANGE, f"Account action: {action}.")
        user.session_version += 1
        user.save(update_fields=["session_version"])
        self.stdout.write(f"Completed {action} for user #{user.pk}.")

    def change_role(self, action, actor, user, options):
        venue = Venue.objects.filter(slug=options["venue"]).first()
        if venue is None:
            raise CommandError("Venue does not exist.")
        role = options["role"]
        filters = {"user": user, "venue": venue, "role": role}
        if action == "grant":
            if not user.is_active or not user.email_verified_at or user.is_staff or user.is_superuser:
                raise CommandError("Venue grants require an active verified account without Django admin access.")
            if user.external_identities.exists():
                raise CommandError("Venue grants require a separate account without provider identities.")
            VenueRoleAssignment.objects.update_or_create(
                **filters,
                defaults={"granted_by": actor, "granted_at": timezone.now(), "revoked_at": None, "revoked_by": None},
            )
        else:
            changed = VenueRoleAssignment.objects.filter(**filters, revoked_at__isnull=True).update(
                revoked_at=timezone.now(), revoked_by=actor
            )
            if not changed:
                raise CommandError("No active matching grant exists.")
        self.audit(actor, user, CHANGE, f"Venue role {action}: {role} at {venue.slug}.")

    @staticmethod
    def audit(actor, target, flag, message):
        LogEntry.objects.create(
            user=actor, content_type=ContentType.objects.get_for_model(target),
            object_id=str(target.pk), object_repr=f"Account #{target.pk}", action_flag=flag, change_message=message,
        )
