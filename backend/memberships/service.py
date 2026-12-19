from django.conf import settings
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models, transaction
from django.utils import timezone

from config.mysql_transactions import mysql_transaction

from .models import MembershipPlan, MembershipPlanVersion


def can_manage_catalogue(user):
    return (settings.IDENTITY_LOCAL_ENABLED and user.is_authenticated and user.is_active
            and user.is_staff and user.is_superuser and user.email_verified_at is not None)


def lock_version(version_id):
    version = MembershipPlanVersion.objects.only("plan_id").get(pk=version_id)
    MembershipPlan.objects.select_for_update().get(pk=version.plan_id)
    return MembershipPlanVersion.objects.select_related("plan", "venue").get(pk=version_id)


def publish_locked(version):
    state = MembershipPlanVersion.State
    if version.state != state.DRAFT:
        raise ValidationError("Only drafts can be published.")
    if version.venue_id and not version.venue.is_published:
        raise ValidationError("Publish the scoped venue before publishing this version.")
    previous = version.plan.versions.exclude(state=state.DRAFT).order_by("-number").first()
    now = timezone.now()
    if previous:
        if previous.state == state.PUBLISHED:
            raise ValidationError("Retire the current version before publishing its replacement.")
        if version.number <= previous.number or now < previous.retired_at:
            raise ValidationError("Publish a higher version after the previous retirement.")
    if not version.prices.exists() or not version.benefits.exists():
        raise ValidationError("Add at least one price and one benefit before publication.")
    for term in [*version.prices.all(), *version.benefits.all()]:
        term.full_clean()
    version.state = state.PUBLISHED
    version.published_at = now
    # Lifecycle writes are separate from the public draft-only model save path.
    models.Model.save(version, update_fields=["state", "published_at"])


def audit_transition(actor, version, action):
    LogEntry.objects.create(
        user=actor, content_type=ContentType.objects.get_for_model(version),
        object_id=str(version.pk), object_repr=str(version), action_flag=CHANGE,
        change_message=action,
    )


def lock_catalogue_actor(actor):
    if not actor or not actor.is_authenticated:
        raise PermissionDenied
    current = get_user_model().objects.select_for_update().filter(pk=actor.pk).first()
    if current is None or not can_manage_catalogue(current):
        raise PermissionDenied
    return current


@mysql_transaction(lambda: ValidationError("Membership catalogue is busy. Try again."), durable=False)
def publish_version(version_id, actor):
    actor = lock_catalogue_actor(actor)
    version = lock_version(version_id)
    publish_locked(version)
    audit_transition(actor, version, "Published membership catalogue version.")
    return version


@mysql_transaction(lambda: ValidationError("Membership catalogue is busy. Try again."), durable=False)
def retire_version(version_id, actor):
    actor = lock_catalogue_actor(actor)
    version = lock_version(version_id)
    retire_locked(version)
    audit_transition(actor, version, "Retired membership catalogue version.")
    return version


def retire_locked(version):
    now = timezone.now()
    if version.state != MembershipPlanVersion.State.PUBLISHED or now < version.published_at:
        raise ValidationError("Only the current published version can be retired.")
    version.state = MembershipPlanVersion.State.RETIRED
    version.retired_at = now
    models.Model.save(version, update_fields=["state", "retired_at"])


@transaction.atomic
def publish_synthetic_fixture(version_id):
    version = lock_version(version_id)
    if not settings.IDENTITY_LOCAL_ENABLED or not version.plan.is_synthetic:
        raise PermissionDenied
    publish_locked(version)
    return version
