from uuid import uuid4

from django.conf import settings
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.utils import timezone

from catalogue.models import Venue
from config.mysql_transactions import mysql_transaction
from memberships.service import lock_catalogue_actor

from .models import TaxProfile


class TaxConfigurationError(Exception):
    def __init__(self, code, message, status=409):
        super().__init__(message)
        self.code = code
        self.status = status


def calculate_inclusive_tax(gross_amount_minor, tax_profile, *, plan_is_synthetic=False):
    if type(gross_amount_minor) is not int or gross_amount_minor < 0:
        raise TaxConfigurationError("invalid_amount", "Gross amount must be a non-negative integer in paise.", 400)

    if tax_profile is None or tax_profile.state != TaxProfile.State.PUBLISHED:
        raise TaxConfigurationError(
            "tax_profile_unavailable",
            "No published tax configuration is available for this membership offer.",
            409,
        )

    if tax_profile.tax_treatment == TaxProfile.Treatment.UNKNOWN:
        raise TaxConfigurationError(
            "tax_treatment_unverified",
            "Tax treatment for this offer has not been verified.",
            409,
        )

    is_demo_allowed = (
        bool(settings.IDENTITY_LOCAL_ENABLED)
        and bool(plan_is_synthetic)
        and bool(tax_profile.is_synthetic)
    )
    if not is_demo_allowed:
        live_tax_enabled = bool(getattr(settings, "COMMERCE_LIVE_TAX_ENABLED", False))
        if tax_profile.is_synthetic or not tax_profile.is_verified_for_production or not live_tax_enabled:
            raise TaxConfigurationError(
                "tax_profile_not_verified_for_live",
                "Verified operational tax configuration is required before accepting live commercial orders.",
                409,
            )

    total_bps = int(tax_profile.total_tax_bps)
    if tax_profile.tax_treatment != TaxProfile.Treatment.TAXABLE or total_bps == 0:
        base_amount_minor = gross_amount_minor
        tax_amount_minor = 0
        components = []
    else:
        divisor = 10_000 + total_bps
        base_amount_minor = (gross_amount_minor * 10_000 + (divisor // 2)) // divisor
        tax_amount_minor = gross_amount_minor - base_amount_minor

        raw_specs = list(tax_profile.components_spec or [])
        components = []
        allocated = 0
        largest_idx = 0
        largest_bps = -1
        for idx, spec in enumerate(raw_specs):
            bps = int(spec["bps"])
            if bps > largest_bps:
                largest_bps = bps
                largest_idx = idx
            amount = (tax_amount_minor * bps + (total_bps // 2)) // total_bps
            allocated += amount
            components.append(
                {
                    "code": spec["code"],
                    "label": spec["label"],
                    "bps": bps,
                    "amountMinor": amount,
                }
            )
        if components and allocated != tax_amount_minor:
            components[largest_idx]["amountMinor"] += tax_amount_minor - allocated

    snapshot = {
        "profileReference": tax_profile.reference,
        "profileName": tax_profile.name,
        "scopeType": "venue" if tax_profile.venue_id else "global",
        "venueSlug": tax_profile.venue.slug if tax_profile.venue_id else None,
        "treatment": tax_profile.tax_treatment,
        "taxLabel": tax_profile.tax_label,
        "totalTaxBps": total_bps,
        "taxCode": tax_profile.tax_code,
        "issuerRegistration": tax_profile.issuer_registration,
        "isSynthetic": bool(tax_profile.is_synthetic),
        "isVerifiedForProduction": bool(tax_profile.is_verified_for_production),
        "grossAmountMinor": gross_amount_minor,
        "baseAmountMinor": base_amount_minor,
        "taxAmountMinor": tax_amount_minor,
        "totalAmountMinor": gross_amount_minor,
        "components": components,
    }
    return base_amount_minor, tax_amount_minor, gross_amount_minor, snapshot


def resolve_and_lock_tax_profile(venue):
    if venue is not None:
        Venue.objects.select_for_update().get(pk=venue.pk)
        venue_profile = (
            TaxProfile.objects.select_for_update()
            .filter(venue=venue, state=TaxProfile.State.PUBLISHED)
            .first()
        )
        if venue_profile is not None:
            return venue_profile

    global_profile = (
        TaxProfile.objects.select_for_update()
        .filter(venue__isnull=True, state=TaxProfile.State.PUBLISHED)
        .first()
    )
    if global_profile is None:
        raise TaxConfigurationError(
            "tax_profile_unavailable",
            "No published tax configuration is available for this membership offer.",
            409,
        )
    return global_profile


def _audit_tax_action(actor, profile, message):
    LogEntry.objects.create(
        user=actor,
        content_type=ContentType.objects.get_for_model(profile),
        object_id=str(profile.pk),
        object_repr=str(profile),
        action_flag=CHANGE,
        change_message=message,
    )


def create_tax_profile_draft(
    *,
    name,
    tax_treatment,
    total_tax_bps=0,
    components_spec=None,
    venue=None,
    tax_label="Inclusive of all applicable taxes (including GST)",
    tax_code="",
    issuer_registration="",
    is_synthetic=False,
    is_verified_for_production=False,
):
    profile = TaxProfile(
        reference="TAX-" + uuid4().hex[:30].upper(),
        name=name,
        tax_treatment=tax_treatment,
        venue=venue,
        tax_label=tax_label,
        total_tax_bps=total_tax_bps,
        components_spec=list(components_spec or []),
        tax_code=tax_code,
        issuer_registration=issuer_registration,
        is_synthetic=is_synthetic,
        is_verified_for_production=is_verified_for_production,
    )
    profile.save()
    return profile


def _lock_profile_for_transition(profile_id, actor):
    actor = lock_catalogue_actor(actor)
    venue_id = TaxProfile.objects.values_list("venue_id", flat=True).get(pk=profile_id)
    if venue_id:
        Venue.objects.select_for_update().get(pk=venue_id)
    return TaxProfile.objects.select_for_update().get(pk=profile_id), actor


@mysql_transaction(lambda: ValidationError("Tax configuration is busy. Try again."), durable=False)
def publish_tax_profile(profile_id, actor):
    profile, actor = _lock_profile_for_transition(profile_id, actor)
    return _publish_locked(profile, actor)


def _publish_locked(profile, actor):
    if profile.state != TaxProfile.State.DRAFT:
        raise ValidationError("Only draft tax profiles can be published.")
    if profile.tax_treatment == TaxProfile.Treatment.UNKNOWN:
        raise ValidationError("Cannot publish a tax profile with unknown tax treatment.")
    if profile.venue_id and not profile.venue.is_published:
        raise ValidationError("Publish the scoped venue before publishing its tax profile.")

    conflict_exists = TaxProfile.objects.filter(
        venue_id=profile.venue_id,
        state=TaxProfile.State.PUBLISHED,
    ).exists()
    if conflict_exists:
        raise ValidationError("Retire the current published tax profile for this scope before publishing another.")

    now = timezone.now()
    profile.state = TaxProfile.State.PUBLISHED
    profile.published_at = now
    profile.published_by = actor
    profile.full_clean()
    try:
        with transaction.atomic():
            models.Model.save(profile, update_fields=["state", "published_at", "published_by", "updated_at"])
    except IntegrityError:
        if TaxProfile.objects.filter(venue_id=profile.venue_id, state=TaxProfile.State.PUBLISHED).exists():
            raise ValidationError("Another tax profile is already published for this scope.") from None
        raise
    if actor is not None:
        _audit_tax_action(actor, profile, "Published tax profile.")
    return profile


@mysql_transaction(lambda: ValidationError("Tax configuration is busy. Try again."), durable=False)
def seed_demo_checkout_profile():
    if not settings.IDENTITY_LOCAL_ENABLED:
        raise ValidationError("Checkout fixtures require the isolated development environment.")
    name = "SportSync checkout demonstration · no tax allocated"
    existing = TaxProfile.objects.select_for_update().filter(venue__isnull=True)
    if existing.filter(state=TaxProfile.State.PUBLISHED).exists() or existing.filter(name=name).exists():
        return False
    profile = create_tax_profile_draft(name=name, tax_treatment=TaxProfile.Treatment.UNREGISTERED, is_synthetic=True)
    _publish_locked(profile, None)
    return True


@mysql_transaction(lambda: ValidationError("Tax configuration is busy. Try again."), durable=False)
def retire_tax_profile(profile_id, actor):
    profile, actor = _lock_profile_for_transition(profile_id, actor)
    now = timezone.now()
    if profile.state != TaxProfile.State.PUBLISHED or now < profile.published_at:
        raise ValidationError("Only a currently published tax profile can be retired.")
    profile.state = TaxProfile.State.RETIRED
    profile.retired_at = now
    models.Model.save(profile, update_fields=["state", "retired_at", "updated_at"])
    _audit_tax_action(actor, profile, "Retired tax profile.")
    return profile
