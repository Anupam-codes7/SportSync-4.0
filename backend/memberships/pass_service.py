import hashlib
from uuid import uuid4

from config.workflow_policy import synthetic_data_visible
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import salted_hmac

from accounts.models import VenueRoleAssignment
from accounts.security import lock_accounts, venue_is_allowed
from catalogue.models import Venue

from .models import AthletePass, Subscription
from .service import can_manage_catalogue
from .subscription_service import committed_subscription_op, customer_eligible
from .validity import active_subscriptions_filter, is_subscription_active, resolve_subscription_status


STAFF_VERIFIER_ROLES = [
    VenueRoleAssignment.Role.RECEPTION,
    VenueRoleAssignment.Role.ADMIN,
    VenueRoleAssignment.Role.COACH,
    VenueRoleAssignment.Role.SALES,
]


class AthletePassError(Exception):
    def __init__(self, code, message, status):
        super().__init__(message)
        self.code = code
        self.status = status


def compute_pass_token(reference, issued_at):
    return salted_hmac(
        "sportsync.memberships.athlete_pass",
        f"{reference}:{issued_at.isoformat()}",
        algorithm="sha256",
    ).hexdigest()[:40]


def digest_pass_token(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def build_token_preview(raw_token):
    return f"...{raw_token[-6:]}"


def audit_pass_action(actor, athlete_pass, message):
    if actor is None:
        return
    LogEntry.objects.create(
        user=actor,
        content_type=ContentType.objects.get_for_model(athlete_pass),
        object_id=str(athlete_pass.pk),
        object_repr=str(athlete_pass),
        action_flag=CHANGE,
        change_message=message,
    )


def athlete_display_name(user):
    full = f"{user.first_name} {user.last_name}".strip()
    return full if full else "Verified Athlete"


def create_pass_record(subscription, *, now, rotated_from=None):
    reference = "PASS-" + uuid4().hex[:30].upper()
    raw_token = compute_pass_token(reference, now)
    athlete_pass = AthletePass(
        reference=reference,
        subscription=subscription,
        customer=subscription.customer,
        venue=subscription.venue,
        token_digest=digest_pass_token(raw_token),
        token_preview=build_token_preview(raw_token),
        status=AthletePass.Status.ACTIVE,
        issued_at=now,
        rotated_from=rotated_from,
    )
    athlete_pass.full_clean()
    athlete_pass.save(force_insert=True)
    return athlete_pass, raw_token


@committed_subscription_op
def issue_athlete_pass(*, customer_id, subscription_reference=None, venue_slug=None):
    customer = get_user_model().objects.select_for_update().filter(pk=customer_id).first()
    if customer is None:
        raise AthletePassError("customer_not_found", "Customer account unavailable.", 404)
    if not customer_eligible(customer):
        raise AthletePassError(
            "customer_required",
            "An active, email-verified customer account is required.",
            403,
        )

    now = timezone.now()
    sub_qs = (
        Subscription.objects.select_for_update().filter(customer=customer)
    )
    if subscription_reference:
        subscription = sub_qs.filter(reference=subscription_reference).first()
        if subscription is None:
            raise AthletePassError("subscription_not_found", "Subscription unavailable.", 404)
    else:
        if venue_slug:
            venue = Venue.objects.filter(slug=venue_slug, is_published=True).first()
            if venue is None or (venue.is_synthetic and not synthetic_data_visible()):
                raise AthletePassError("venue_not_found", "Venue unavailable.", 404)
            sub_qs = sub_qs.filter(venue=venue) | sub_qs.filter(venue__isnull=True)
        subscription = sub_qs.filter(active_subscriptions_filter(now)).order_by("-ends_at", "-pk").first()
        if subscription is None:
            raise AthletePassError(
                "active_membership_required",
                "An active membership subscription is required for an athlete pass.",
                409,
            )

    return issue_athlete_pass_in_tx(subscription=subscription, now=now)


def issue_athlete_pass_in_tx(*, subscription, now):
    if not connection.in_atomic_block:
        raise RuntimeError("Pass issuance requires an active transaction.")
    if not customer_eligible(subscription.customer) or not is_subscription_active(subscription, at=now):
        raise AthletePassError(
            "active_membership_required",
            "An active membership subscription is required for an athlete pass.",
            409,
        )

    existing = (
        AthletePass.objects.select_for_update()
        .filter(subscription=subscription, status=AthletePass.Status.ACTIVE)
        .order_by("-issued_at", "-pk")
        .first()
    )
    if existing is not None:
        return existing, compute_pass_token(existing.reference, existing.issued_at), False

    created, raw_token = create_pass_record(subscription, now=now)
    return created, raw_token, True


@committed_subscription_op
def rotate_athlete_pass(*, customer_id, pass_reference):
    customer = get_user_model().objects.select_for_update().filter(pk=customer_id).first()
    if customer is None:
        raise AthletePassError("customer_not_found", "Customer account unavailable.", 404)
    if not customer_eligible(customer):
        raise AthletePassError(
            "customer_required",
            "An active, email-verified customer account is required.",
            403,
        )

    meta = AthletePass.objects.only("subscription_id").filter(customer=customer, reference=pass_reference).first()
    if meta is None:
        raise AthletePassError("pass_not_found", "Athlete pass unavailable.", 404)
    subscription = Subscription.objects.select_for_update().get(pk=meta.subscription_id)
    current = AthletePass.objects.select_for_update().get(pk=meta.pk)

    if current.status != AthletePass.Status.ACTIVE:
        raise AthletePassError(
            "pass_not_active",
            "Only an active athlete pass can be rotated.",
            409,
        )

    now = timezone.now()
    if not is_subscription_active(subscription, at=now):
        raise AthletePassError(
            "active_membership_required",
            "Your membership subscription is no longer active.",
            409,
        )

    current.status = AthletePass.Status.REVOKED
    current.revoked_at = now
    current.revoked_by = customer
    current.revocation_reason = "Rotated by athlete"
    current.save(update_fields=["status", "revoked_at", "revoked_by", "revocation_reason", "updated_at"])

    replacement, raw_token = create_pass_record(subscription, now=now, rotated_from=current)
    return replacement, raw_token


@committed_subscription_op
def revoke_athlete_pass(*, pass_reference, reason, actor):
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise AthletePassError("reason_required", "Enter a revocation reason.", 400)

    meta = AthletePass.objects.only("customer_id", "subscription_id").filter(reference=pass_reference).first()
    if meta is None:
        raise AthletePassError("pass_not_found", "Athlete pass unavailable.", 404)
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("Authorized superadmin or scoped venue admin authority is required.")
    actor = lock_accounts(actor.pk, meta.customer_id).get(actor.pk)
    if actor is None:
        raise PermissionDenied("Authorized superadmin or scoped venue admin authority is required.")
    Subscription.objects.select_for_update().get(pk=meta.subscription_id)
    athlete_pass = AthletePass.objects.select_for_update().get(pk=meta.pk)

    allowed = can_manage_catalogue(actor) or (
        athlete_pass.venue is not None
        and venue_is_allowed(actor, athlete_pass.venue, [VenueRoleAssignment.Role.ADMIN])
    )
    if not allowed:
        raise PermissionDenied("Authorized superadmin or scoped venue admin authority is required.")

    if athlete_pass.status == AthletePass.Status.REVOKED:
        raise AthletePassError("pass_already_revoked", "This athlete pass is already revoked.", 409)

    now = timezone.now()
    athlete_pass.status = AthletePass.Status.REVOKED
    athlete_pass.revoked_at = now
    athlete_pass.revoked_by = actor
    athlete_pass.revocation_reason = clean_reason[:200]
    athlete_pass.save(
        update_fields=["status", "revoked_at", "revoked_by", "revocation_reason", "updated_at"]
    )
    audit_pass_action(actor, athlete_pass, f"Revoked athlete pass {athlete_pass.reference}: {athlete_pass.revocation_reason}")
    return athlete_pass


@committed_subscription_op
def verify_athlete_pass(*, token, venue_slug, verifier, identity_only=False):
    clean_token = (token or "").strip()
    if not clean_token or len(clean_token) > 128:
        raise AthletePassError("invalid_token", "Provide a valid athlete pass verification token.", 400)

    visible_venues = Venue.objects.filter(is_published=True)
    if not synthetic_data_visible():
        visible_venues = visible_venues.filter(is_synthetic=False)
    venue = visible_venues.filter(slug=venue_slug).first()
    if venue is None or not venue_is_allowed(verifier, venue, STAFF_VERIFIER_ROLES):
        raise AthletePassError("venue_not_found", "Venue unavailable.", 404)

    token_hash = digest_pass_token(clean_token)
    meta = AthletePass.objects.only("customer_id", "subscription_id").filter(token_digest=token_hash).first()
    if meta is None:
        return {
            "valid": False,
            "reason": "pass_not_found",
            "message": "No digital athlete pass matches this verification code.",
            "venue": {"slug": venue.slug, "name": venue.name},
        }
    accounts = lock_accounts(verifier.pk, meta.customer_id)
    current_verifier = accounts.get(verifier.pk)
    if current_verifier is None or not venue_is_allowed(current_verifier, venue, STAFF_VERIFIER_ROLES):
        raise AthletePassError("venue_not_found", "Venue unavailable.", 404)
    subscription = Subscription.objects.select_for_update().get(pk=meta.subscription_id)
    athlete_pass = AthletePass.objects.select_for_update().get(pk=meta.pk)

    now = timezone.now()
    snapshot = subscription.terms_snapshot or {}
    sub_effective = resolve_subscription_status(subscription, at=now)
    pass_effective = athlete_pass.effective_status(at=now)
    scope_allowed = athlete_pass.venue_id is None or athlete_pass.venue_id == venue.pk

    if athlete_pass.status == AthletePass.Status.REVOKED:
        valid = False
        reason = "pass_revoked"
        message = "This athlete pass has been revoked or replaced by a newer code."
    elif not athlete_pass.customer.is_active or athlete_pass.customer.email_verified_at is None:
        valid = False
        reason = "account_inactive"
        message = "The athlete account associated with this pass is inactive."
    elif sub_effective != Subscription.Status.ACTIVE or not is_subscription_active(subscription, at=now):
        valid = False
        reason = f"subscription_{sub_effective}"
        message = f"Membership subscription is currently {sub_effective}."
    elif not scope_allowed:
        valid = False
        reason = "venue_scope_mismatch"
        message = "This membership pass is scoped to a different venue."
    else:
        valid = True
        reason = "valid"
        message = "Active membership verified for venue entry."
        if not identity_only:
            AthletePass.objects.filter(pk=athlete_pass.pk).update(
                last_verified_at=now,
                last_verified_venue=venue,
                verification_count=F("verification_count") + 1,
                updated_at=now,
            )
            athlete_pass.refresh_from_db(fields=["last_verified_at", "last_verified_venue", "verification_count"])

    if identity_only:
        return {"valid": valid, "customerId": meta.customer_id if valid else None}

    return {
        "valid": valid,
        "reason": reason,
        "message": message,
        "venue": {"slug": venue.slug, "name": venue.name},
        "pass": {
            "reference": athlete_pass.reference,
            "status": pass_effective,
            "tokenPreview": athlete_pass.token_preview,
            "athleteName": athlete_display_name(athlete_pass.customer),
            "plan": {
                "slug": snapshot.get("planSlug", subscription.plan.slug),
                "version": snapshot.get("versionNumber", subscription.plan_version.number),
                "name": snapshot.get("name", subscription.plan_version.name),
                "tier": snapshot.get("tier", subscription.plan_version.tier),
            },
            "scope": (
                {"type": "venue", "venue": {"slug": athlete_pass.venue.slug, "name": athlete_pass.venue.name}}
                if athlete_pass.venue is not None
                else {"type": "global", "venue": None}
            ),
            "validUntil": subscription.ends_at.isoformat(),
            "verificationCount": athlete_pass.verification_count,
            "lastVerifiedAt": athlete_pass.last_verified_at.isoformat() if athlete_pass.last_verified_at else None,
        },
    }
