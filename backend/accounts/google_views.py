import secrets
import time
from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.conf import settings
from django.contrib.auth import update_session_auth_hash
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.debug import sensitive_variables

from . import api_tokens as tokens
from .google_credentials import GoogleUnavailable, InvalidGoogleCredential, google_client_id, verify_google_credential
from .models import EmailProof, ExternalIdentity, GoogleChallenge, User
from .proofs import consume_proof, issue_email_proof, lock_proof, proof_digest
from .security import api_error, is_privileged
from .views import InvalidInput, endpoint, invalid_proof, start_session, text_field, throttled, valid_password


Intent = GoogleChallenge.Intent
PROVIDER = "google"


class FlowError(Exception):
    def __init__(self, response):
        self.response = response


def denied(code, message, status):
    return FlowError(api_error(code, message, status))


def google_endpoint(*fields, verified=False, needs_client=True):
    def decorate(view):
        @endpoint("POST", fields=fields, verified=verified)
        @wraps(view)
        @sensitive_variables("payload")
        def wrapped(request, payload):
            if needs_client and not google_client_id(request):
                return api_error("google_unavailable", "Google Sign-In is unavailable.", 503)
            try:
                return view(request, payload)
            except FlowError as error:
                return error.response
            except InvalidGoogleCredential:
                return api_error("invalid_google_credential", "Google could not verify this sign-in. Try again.", 401)
            except GoogleUnavailable:
                return api_error("google_unavailable", "Google Sign-In is temporarily unavailable.", 503)
        return wrapped
    return decorate


def check_actor(request, intent):
    user = request.user
    if intent in {Intent.SIGN_IN, Intent.VERIFY_EMAIL}:
        if user.is_authenticated:
            raise denied("sign_out_required", "Sign out before starting a Google sign-in.", 409)
        return
    if not user.is_authenticated:
        raise denied("authentication_required", "Sign in to continue.", 401)
    if not user.email_verified_at or is_privileged(user):
        raise denied("google_not_allowed", "Google is unavailable for this account.", 403)
    if intent == Intent.LINK:
        require_fresh_password(request, user)


def require_fresh_password(request, user):
    if not user.has_usable_password() or time.time() >= request.session.get("identity_fresh_until", 0):
        raise denied("fresh_proof_required", "Confirm your password to continue.", 403)


def session_binding(request):
    return salted_hmac(
        "sportsync.accounts.google.challenge", request.session.session_key, algorithm="sha256"
    ).hexdigest()


def enforce_limit(request, action, account="", **limits):
    response = throttled(request, action, account, **limits)
    if response is not None:
        raise FlowError(response)


@google_endpoint("intent")
def challenge(request, payload):
    intent = text_field(payload, "intent", maximum=16)
    if intent not in Intent.values:
        raise InvalidInput({"intent": ["Choose a supported Google operation."]})
    check_actor(request, intent)
    account = str(request.user.pk) if request.user.is_authenticated else ""
    enforce_limit(request, "google_challenge", account, account_limit=15, ip_limit=60)
    if request.session.session_key is None:
        request.session.create()
    nonce = secrets.token_urlsafe(32)
    expires = timezone.now() + timedelta(minutes=5)
    GoogleChallenge.objects.create(
        digest=proof_digest(nonce), binding=session_binding(request), intent=intent, expires_at=expires,
    )
    return JsonResponse({"nonce": nonce, "expiresAt": expires.isoformat()})


@sensitive_variables("payload", "credential", "claims")
def verified_claims(request, payload, intent):
    check_actor(request, intent)
    enforce_limit(request, "google_verify_ip", ip_limit=60)
    if not request.session.session_key:
        raise InvalidGoogleCredential
    challenges = GoogleChallenge.objects.filter(binding=session_binding(request), intent=intent)
    if not challenges.filter(expires_at__gt=timezone.now()).exists():
        raise InvalidGoogleCredential
    credential = text_field(payload, "credential", maximum=7500, trim=False)
    claims = verify_google_credential(credential, google_client_id(request))
    deleted, _ = challenges.filter(
        pk=proof_digest(claims["nonce"]), expires_at__gt=timezone.now()
    ).delete()
    if deleted != 1:
        raise InvalidGoogleCredential
    enforce_limit(request, "google_subject", claims["sub"], account_limit=12, ip_limit=60)
    return claims


def enrolment_email(claims):
    email = claims.get("email")
    if claims.get("email_verified") is not True or not isinstance(email, str):
        raise InvalidGoogleCredential
    email = User.objects.normalize_email(email)
    try:
        if len(email) > 254:
            raise ValidationError("Email too long.")
        validate_email(email)
    except ValidationError:
        raise InvalidGoogleCredential from None
    return email


def identity_conflict():
    return api_error(
        "google_identity_conflict", "This Google account could not be connected. Sign in to your existing account.", 409
    )


def linked_session(request, subject):
    identities = ExternalIdentity.objects.filter(provider=PROVIDER, subject=subject)
    with transaction.atomic():
        user_id = identities.values_list("user_id", flat=True).first()
        if user_id is None:
            return None
        user = User.objects.select_for_update().filter(pk=user_id).first()
        if user is None or not identities.filter(user=user).exists():
            return None
        if not user.is_active or not user.email_verified_at or (is_privileged(user) and not settings.PRIVILEGED_MFA_REQUIRED):
            raise denied("google_not_allowed", "Google is unavailable for this account.", 403)
        return start_session(request, user)


def create_customer(request, claims, email):
    names = {}
    for claim, field in (("given_name", "first_name"), ("family_name", "last_name")):
        value = claims.get(claim)
        if isinstance(value, str) and len(value.strip()) <= 150 and value.isprintable():
            names[field] = value.strip()
    user = User.objects.create_user(email, email_verified_at=timezone.now(), **names)
    ExternalIdentity.objects.create(user=user, provider=PROVIDER, subject=claims["sub"])
    return start_session(request, user)


@google_endpoint("credential")
@sensitive_variables("payload", "claims")
def sign_in(request, payload):
    claims = verified_claims(request, payload, Intent.SIGN_IN)
    subject = claims["sub"]
    email = enrolment_email(claims)
    existing = linked_session(request, subject)
    if existing is not None:
        return existing
    if User.objects.filter(email=email).exists():
        existing = linked_session(request, subject)
        return existing if existing is not None else identity_conflict()
    hosted_domain = claims.get("hd")
    if not (email.endswith("@gmail.com") or isinstance(hosted_domain, str) and hosted_domain):
        if settings.IDENTITY_PRODUCTION_ENABLED:
            raise denied("email_unavailable", "Email account services are unavailable.", 503)
        enforce_limit(request, "google_email_send", email, account_limit=4, ip_limit=30)
        issue_email_proof(EmailProof.Purpose.GOOGLE_EMAIL, email, subject_digest=proof_digest(subject))
        return JsonResponse({"status": "verification_required"}, status=202)
    try:
        with transaction.atomic():
            return create_customer(request, claims, email)
    except IntegrityError:
        # A concurrent request may have just created the same verified identity.
        existing = linked_session(request, subject)
        if existing is not None:
            return existing
        if User.objects.filter(email=email).exists():
            return identity_conflict()
        raise


@google_endpoint("token", "credential")
@sensitive_variables("payload", "claims", "token")
def verify_email(request, payload):
    token = text_field(payload, "token", maximum=100)
    claims = verified_claims(request, payload, Intent.VERIFY_EMAIL)
    email = enrolment_email(claims)
    subject = claims["sub"]
    try:
        with transaction.atomic():
            proof = lock_proof(EmailProof.Purpose.GOOGLE_EMAIL, token)
            if proof is None or proof.email != email or not constant_time_compare(
                proof.user_state, proof_digest(subject)
            ):
                return invalid_proof()
            if User.objects.filter(email=email).exists() or ExternalIdentity.objects.filter(
                provider=PROVIDER, subject=subject
            ).exists():
                return identity_conflict()
            consume_proof(proof)
            return create_customer(request, claims, email)
    except IntegrityError:
        if User.objects.filter(email=email).exists() or ExternalIdentity.objects.filter(
            provider=PROVIDER, subject=subject
        ).exists():
            return identity_conflict()
        raise


def lock_current_user(request):
    expected = request.user.get_session_auth_hash()
    user = User.objects.select_for_update().filter(pk=request.user.pk).first()
    if not (
        user and user.is_active and user.email_verified_at and not is_privileged(user)
        and constant_time_compare(expected, user.get_session_auth_hash())
    ):
        raise denied("google_not_allowed", "Google is unavailable for this account.", 403)
    return user


def rotate_credential_session(request, user):
    tokens.revoke_session(request)
    user.session_version += 1
    user.save(update_fields=["session_version"])
    request.session.pop("identity_fresh_until", None)
    update_session_auth_hash(request, user)
    grant, jti = tokens.start_grant(request, user)
    return tokens.set_refresh(HttpResponse(status=204), grant, jti)


@google_endpoint("credential", "confirm", verified=True)
@sensitive_variables("payload", "claims")
def link(request, payload):
    if payload.get("confirm") is not True:
        raise InvalidInput({"confirm": ["Confirm that you want to link this Google account."]})
    claims = verified_claims(request, payload, Intent.LINK)
    enrolment_email(claims)
    subject = claims["sub"]
    try:
        with transaction.atomic():
            user = lock_current_user(request)
            require_fresh_password(request, user)
            if ExternalIdentity.objects.filter(provider=PROVIDER, subject=subject).exists() or (
                user.external_identities.filter(provider=PROVIDER).exists()
            ):
                return identity_conflict()
            ExternalIdentity.objects.create(user=user, provider=PROVIDER, subject=subject)
            return rotate_credential_session(request, user)
    except IntegrityError:
        if ExternalIdentity.objects.filter(provider=PROVIDER, subject=subject).exists():
            return identity_conflict()
        raise


@google_endpoint(verified=True, needs_client=False)
@transaction.atomic
def unlink(request, payload):
    enforce_limit(request, "google_unlink", str(request.user.pk))
    user = lock_current_user(request)
    if not user.has_usable_password():
        return api_error("password_required", "Add a password before disconnecting Google.", 409)
    require_fresh_password(request, user)
    deleted, _ = user.external_identities.filter(provider=PROVIDER).delete()
    if deleted:
        return rotate_credential_session(request, user)
    return HttpResponse(status=204)


@google_endpoint("credential", verified=True)
@sensitive_variables("payload", "claims")
def start_password(request, payload):
    claims = verified_claims(request, payload, Intent.ADD_PASSWORD)
    with transaction.atomic():
        user = lock_current_user(request)
        if user.has_usable_password() or not user.external_identities.filter(
            provider=PROVIDER, subject=claims["sub"]
        ).exists():
            raise InvalidGoogleCredential
        enforce_limit(request, "google_password_email", str(user.pk), account_limit=4, ip_limit=30)
        issue_email_proof(EmailProof.Purpose.ADD_PASSWORD, user.email, user)
    return HttpResponse(status=202)


@google_endpoint("token", "newPassword", verified=True, needs_client=False)
@sensitive_variables("payload", "password", "token")
def complete_password(request, payload):
    token = text_field(payload, "token", maximum=100)
    password = text_field(payload, "newPassword", maximum=512, trim=False)
    enforce_limit(request, "google_password_finish", str(request.user.pk))
    with transaction.atomic():
        proof = lock_proof(EmailProof.Purpose.ADD_PASSWORD, token)
        if proof is None or proof.user_id != request.user.pk:
            return invalid_proof()
        user = lock_current_user(request)
        if (
            user.has_usable_password() or proof.email != user.email
            or not constant_time_compare(proof.user_state, user.get_session_auth_hash())
            or not user.external_identities.filter(provider=PROVIDER).exists()
        ):
            return invalid_proof()
        valid_password(password, user, "newPassword")
        user.set_password(password)
        user.save(update_fields=["password"])
        consume_proof(proof)
        return rotate_credential_session(request, user)
