from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.crypto import salted_hmac
from django.utils import timezone
from uuid import uuid4


class UserManager(BaseUserManager):
    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email):
        return super().normalize_email(email.strip()).lower()

    def get_by_natural_key(self, username):
        email = self.normalize_email(username)
        return self.match_email(super().get_by_natural_key(email), email)

    async def aget_by_natural_key(self, username):
        email = self.normalize_email(username)
        return self.match_email(await super().aget_by_natural_key(email), email)

    def match_email(self, user, email):
        # MySQL's existing email index also equates some distinct mailbox spellings.
        if self.normalize_email(user.email) != email:
            raise self.model.DoesNotExist
        return user

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("A superuser must have staff and superuser access.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    session_version = models.PositiveIntegerField(default=0)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    def _get_session_auth_hash(self, secret=None):
        return salted_hmac(
            "sportsync.accounts.session",
            f"{self.password}:{self.session_version}",
            secret=secret,
            algorithm="sha256",
        ).hexdigest()


class ExternalIdentity(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="external_identities")
    provider = models.CharField(max_length=32)
    subject = models.CharField(max_length=255, db_collation="utf8mb4_0900_bin")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "subject"], name="identity_provider_subject"),
            models.UniqueConstraint(fields=["user", "provider"], name="identity_user_provider"),
        ]


class VenueRoleAssignment(models.Model):
    class Role(models.TextChoices):
        COACH = "coach", "Coach"
        SALES = "sales_executive", "Sales executive"
        RECEPTION = "receptionist", "Receptionist"
        ADMIN = "admin", "Admin"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="venue_roles")
    venue = models.ForeignKey("catalogue.Venue", on_delete=models.CASCADE)
    role = models.CharField(max_length=24, choices=Role)
    granted_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    granted_at = models.DateTimeField(default=timezone.now)
    revoked_by = models.ForeignKey(User, on_delete=models.PROTECT, null=True, related_name="+")
    revoked_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "venue", "role"], name="venue_user_role_unique"),
            models.CheckConstraint(condition=models.Q(role__in=["coach", "sales_executive", "receptionist", "admin"]), name="venue_role_valid"),
        ]
        indexes = [models.Index(fields=["venue", "role", "revoked_at"], name="venue_role_active_idx")]


class EmailProof(models.Model):
    class Purpose(models.TextChoices):
        VERIFY = "verify", "Verify"
        RESET = "reset", "Reset"
        GOOGLE_EMAIL = "g_email", "Google enrolment"
        ADD_PASSWORD = "add_pass", "Add password"

    digest = models.CharField(max_length=64, primary_key=True)
    purpose = models.CharField(max_length=8, choices=Purpose)
    email = models.EmailField()
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True)
    user_state = models.CharField(max_length=64, blank=True)
    expires_at = models.DateTimeField(db_index=True)
    consumed_at = models.DateTimeField(null=True)


class AuthRateBucket(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    count = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)


class PrivilegedFactor(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    encrypted_secret = models.CharField(max_length=256)
    last_step = models.BigIntegerField(default=-1)
    recovery_hashes = models.JSONField(default=list)


class GoogleChallenge(models.Model):
    class Intent(models.TextChoices):
        SIGN_IN = "sign_in", "Sign in"
        LINK = "link", "Link"
        VERIFY_EMAIL = "verify_email", "Verify email"
        ADD_PASSWORD = "add_password", "Add password"

    digest = models.CharField(max_length=64, primary_key=True)
    binding = models.CharField(max_length=64)
    intent = models.CharField(max_length=16, choices=Intent)
    expires_at = models.DateTimeField(db_index=True)


class ApiGrant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    session_binding = models.CharField(max_length=64, unique=True)
    user_state = models.CharField(max_length=64)
    refresh_digest = models.CharField(max_length=64)
    expires_at = models.DateTimeField(db_index=True)
