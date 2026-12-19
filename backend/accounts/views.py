import json
import time
from functools import wraps
from django.conf import settings

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import RequestDataTooBig, ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.csrf import csrf_failure as default_csrf_failure
from django.views.decorators.debug import sensitive_variables

from catalogue.models import Venue

from . import api_tokens as tokens
from .google_credentials import google_client_id
from .models import EmailProof, User, VenueRoleAssignment
from .proofs import consume_proof, issue_email_proof, lock_proof
from .security import (
    PRIVATE_API_PREFIXES,
    FRESH_PROOF_AGE, active_roles, api_error, can_act_as_athlete, club_admin_roles, is_privileged, rate_limit, venue_is_allowed,
)


class InvalidInput(Exception):
    def __init__(self, fields):
        self.fields = fields


def endpoint(*methods, fields=(), verified=False):
    def decorate(view):
        @wraps(view)
        @sensitive_variables("payload", "body")
        def wrapped(request, *args, **kwargs):
            if request.method not in methods:
                response = api_error("method_not_allowed", "Method not allowed.", 405)
                response["Allow"] = ", ".join(methods)
                return response
            if verified:
                if not request.user.is_authenticated:
                    return api_error("authentication_required", "Sign in to continue.", 401)
                if not request.user.email_verified_at:
                    return api_error("verification_required", "Verify your email to continue.", 403)
            payload = {}
            if request.method in {"POST", "PATCH"}:
                if request.content_type != "application/json":
                    return api_error("unsupported_media_type", "Send a JSON request.", 415)
                try:
                    body = request.body
                    if len(body) > 8192:
                        raise RequestDataTooBig
                    payload = json.loads(body)
                except RequestDataTooBig:
                    return api_error("invalid_request", "Request is too large.", 413)
                except (ValueError, RecursionError):
                    return api_error("invalid_request", "Send a JSON object.", 400)
                if not isinstance(payload, dict) or payload.keys() - set(fields):
                    return api_error("invalid_request", "Send only the supported request fields.", 400)
            try:
                return view(request, payload, *args, **kwargs)
            except InvalidInput as error:
                return api_error("validation_error", "Check the submitted fields.", 400, fields=error.fields)
        return wrapped
    return decorate


def text_field(payload, name, *, maximum, required=True, trim=True):
    value = payload.get(name, "")
    if isinstance(value, str):
        value = value.strip() if trim else value
        if len(value) <= maximum and (value or not required):
            try:
                value.encode()
            except UnicodeError:
                pass
            else:
                # MySQL can store NUL but it is not meaningful profile or credential input.
                if "\x00" not in value:
                    return value
    raise InvalidInput({name: ["Enter a valid value."]})


def email_field(payload):
    email = User.objects.normalize_email(text_field(payload, "email", maximum=254))
    try:
        validate_email(email)
        if len(email) > 254:
            raise ValidationError("Email is too long.")
    except ValidationError:
        raise InvalidInput({"email": ["Enter a valid email address."]}) from None
    return email


def valid_password(password, user, field):
    try:
        validate_password(password, user)
    except ValidationError as error:
        raise InvalidInput({field: error.messages}) from None


def invalid_proof():
    return api_error("invalid_proof", "This link is invalid or expired. Request a new link.", 400)


def invalid_credentials():
    return api_error("invalid_credentials", "The email or password is incorrect.", 401)


def throttled(request, action, identifier="", **limits):
    retry = rate_limit(request, action, identifier, **limits)
    if retry:
        return api_error("rate_limited", "Try again later.", 429, retry_after=retry)
    return None


def csrf_failure(request, reason=""):
    if request.path_info.startswith(PRIVATE_API_PREFIXES):
        return api_error("csrf_failed", "Refresh your session and try again.", 403)
    return default_csrf_failure(request, reason=reason)


def role_payload(user):
    return [
        {"venueSlug": slug, "role": role}
        for slug, role in active_roles(user).order_by("venue__slug", "role").values_list("venue__slug", "role")
    ]


def user_payload(user):
    if not user.is_authenticated:
        return None
    verified = user.email_verified_at is not None
    return {
        "id": user.pk,
        "email": user.email,
        "firstName": user.first_name,
        "lastName": user.last_name,
        "emailVerified": verified,
        "status": "active" if verified else "pending_verification",
        "venueRoles": role_payload(user) if verified else [],
        "isPlatformSuperadmin": verified and user.is_superuser,
        "googleLinked": verified and user.external_identities.filter(provider="google").exists(),
        "canActAsAthlete": can_act_as_athlete(user),
        "hasClubWorkspace": club_admin_roles(user).exists() if verified else False,
    }


def session_payload(request, grant=None):
    return JsonResponse({
        "user": user_payload(request.user), "csrfToken": get_token(request),
        "googleClientId": google_client_id(request),
        "emailDelivery": "local_mailbox" if settings.EMAIL_BACKEND == "django.core.mail.backends.filebased.EmailBackend" else "email",
        **({"jwtActive": True} if request.session.get("jwt_active") else {}),
        **(tokens.access_payload(grant) if grant is not None else {}),
    })


def start_session(request, user):
    tokens.revoke_session(request)
    previous_session = request.session.session_key
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    if previous_session and request.session.session_key == previous_session:
        request.session.cycle_key()
    if settings.PRIVILEGED_MFA_REQUIRED and is_privileged(user):
        return api_error("mfa_required", "Complete verification to continue.", 403)
    grant, jti = tokens.start_grant(request, user)
    return tokens.set_refresh(session_payload(request, grant), grant, jti)


@endpoint("GET")
def session(request, payload):
    return session_payload(request)


def lookup_exact(email):
    try:
        return User.objects.get_by_natural_key(email)
    except User.DoesNotExist:
        return None


@endpoint("POST", fields=("email",))
def register(request, payload):
    email = email_field(payload)
    limited = throttled(request, "verify_email_send", email, account_limit=4, ip_limit=30)
    if limited:
        return limited
    user = lookup_exact(email)
    if user is None:
        # A database-equivalent spelling can still belong to a different mailbox.
        if not User.objects.filter(email=email).exists():
            issue_email_proof(EmailProof.Purpose.VERIFY, email)
    elif user.is_active and not user.email_verified_at and user.has_usable_password() and not is_privileged(user):
        issue_email_proof(EmailProof.Purpose.VERIFY, user.email, user)
    return HttpResponse(status=202)


@endpoint("POST", fields=("token", "password", "firstName", "lastName"))
def verify_email(request, payload):
    limited = throttled(request, "verify_email_finish", ip_limit=60)
    if limited:
        return limited
    token = text_field(payload, "token", maximum=100)
    password = text_field(payload, "password", maximum=512, trim=False)
    first_name = text_field(payload, "firstName", maximum=150, required=False)
    last_name = text_field(payload, "lastName", maximum=150, required=False)
    # Keep the proof usable after a validation error and serialize competing uses.
    try:
        with transaction.atomic():
            proof = lock_proof(EmailProof.Purpose.VERIFY, token)
            if proof is None:
                return invalid_proof()
            if proof.user_id:
                user = User.objects.select_for_update().get(pk=proof.user_id)
                if (
                    not user.is_active or user.email_verified_at or user.email != proof.email
                    or user.get_session_auth_hash() != proof.user_state or is_privileged(user)
                ):
                    return invalid_proof()
                # Verify an existing mailbox without letting email verification reset its password.
                limited = throttled(request, "legacy_verify_password", User.objects.normalize_email(user.email))
                if limited:
                    return limited
                if not user.check_password(password):
                    return invalid_credentials()
                user.email_verified_at = timezone.now()
                user.save(update_fields=["email_verified_at"])
            else:
                user = User(email=proof.email, first_name=first_name, last_name=last_name)
                valid_password(password, user, "password")
                if User.objects.filter(email=proof.email).exists():
                    return invalid_proof()
                user.set_password(password)
                user.email_verified_at = timezone.now()
                user.save(force_insert=True)
            consume_proof(proof)
    except IntegrityError:
        if User.objects.filter(email=proof.email).exists():
            return invalid_proof()
        raise
    return HttpResponse(status=204)


@endpoint("POST", fields=("email", "password"))
def sign_in(request, payload):
    email = email_field(payload)
    password = text_field(payload, "password", maximum=512, trim=False)
    limited = throttled(request, "login", email)
    if limited:
        return limited
    user = authenticate(request, email=email, password=password)
    if user is None or (is_privileged(user) and not user.email_verified_at):
        return invalid_credentials()
    return start_session(request, user)


@endpoint("POST")
def sign_out(request, payload):
    logout(request)
    response = HttpResponse(status=204)
    response.delete_cookie(tokens.COOKIE, path=tokens.COOKIE_PATH, samesite="Strict")
    return response


@endpoint("GET", "PATCH", fields=("firstName", "lastName"), verified=True)
def profile(request, payload):
    user = request.user
    updates = {}
    for field, model_field in (("firstName", "first_name"), ("lastName", "last_name")):
        if field in payload:
            updates[model_field] = text_field(payload, field, maximum=150, required=False)
    if updates:
        for field, value in updates.items():
            setattr(user, field, value)
        user.save(update_fields=updates.keys())
    return JsonResponse({"user": user_payload(user)})


@endpoint("POST", fields=("email",))
def forgot_password(request, payload):
    email = email_field(payload)
    limited = throttled(request, "reset_email_send", email, account_limit=4, ip_limit=30)
    if limited:
        return limited
    user = lookup_exact(email)
    if user and user.is_active and user.email_verified_at and user.has_usable_password() and not is_privileged(user):
        issue_email_proof(EmailProof.Purpose.RESET, user.email, user)
    return HttpResponse(status=202)


@endpoint("POST", fields=("uid", "token", "newPassword"))
def reset_password(request, payload):
    uid = text_field(payload, "uid", maximum=20)
    limited = throttled(request, "reset_finish", uid)
    if limited:
        return limited
    token = text_field(payload, "token", maximum=100)
    password = text_field(payload, "newPassword", maximum=512, trim=False)
    with transaction.atomic():
        proof = lock_proof(EmailProof.Purpose.RESET, token)
        if proof is None or uid != str(proof.user_id):
            return invalid_proof()
        user = User.objects.select_for_update().get(pk=proof.user_id)
        if (
            not user.is_active or not user.email_verified_at or not user.has_usable_password()
            or user.email != proof.email or user.get_session_auth_hash() != proof.user_state
            or is_privileged(user)
        ):
            return invalid_proof()
        valid_password(password, user, "newPassword")
        user.set_password(password)
        user.save(update_fields=["password"])
        consume_proof(proof)
    if request.user.is_authenticated and request.user.pk == user.pk:
        logout(request)
    return HttpResponse(status=204)


@endpoint("POST", fields=("password",), verified=True)
def reauthenticate(request, payload):
    user = request.user
    password = text_field(payload, "password", maximum=512, trim=False)
    limited = throttled(request, "login", User.objects.normalize_email(user.email))
    if limited:
        return limited
    if not user.check_password(password):
        return invalid_credentials()
    previous_binding = tokens.session_binding(request)
    update_session_auth_hash(request, user)
    tokens.rebind_session(request, previous_binding)
    request.session["identity_fresh_until"] = int(time.time()) + FRESH_PROOF_AGE
    return HttpResponse(status=204)


@endpoint("GET", verified=True)
def venue_access(request, payload, slug):
    venue = Venue.objects.filter(slug=slug).first()
    if venue is None or not venue_is_allowed(request.user, venue, VenueRoleAssignment.Role.values):
        return api_error("venue_not_found", "Venue access is unavailable.", 404)
    roles = list(active_roles(request.user).filter(venue=venue).order_by("role").values_list("role", flat=True))
    return JsonResponse({"venueSlug": venue.slug, "roles": roles})
