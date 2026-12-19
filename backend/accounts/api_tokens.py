import secrets
from datetime import timedelta
from hashlib import sha256
from uuid import UUID

import jwt
from django.conf import settings
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.debug import sensitive_variables

from .models import ApiGrant


COOKIE = "sportsync_refresh"
COOKIE_PATH = "/api/"
ISSUER = "sportsync"
AUDIENCE = "sportsync-api"


def session_binding(request):
    key = request.session.session_key
    return salted_hmac("sportsync.jwt.session", key, algorithm="sha256").hexdigest() if key else ""


def signing_key():
    return settings.JWT_SIGNING_KEY or salted_hmac("sportsync.jwt.signing", "", algorithm="sha256").digest()


def digest(jti):
    return sha256(jti.encode("ascii")).hexdigest()


def encode(grant, kind, jti):
    now = timezone.now()
    end = min(grant.expires_at, now + timedelta(minutes=settings.JWT_ACCESS_MINUTES)) if kind == "access" else grant.expires_at
    return jwt.encode({
        "iss": ISSUER, "aud": AUDIENCE, "iat": now, "exp": end, "sub": str(grant.user_id),
        "gid": str(grant.pk), "kind": kind, "jti": jti,
    }, signing_key(), algorithm="HS256")


@sensitive_variables("raw", "claims")
def decode(raw, kind):
    if not raw or len(raw) > 2048:
        raise jwt.InvalidTokenError
    claims = jwt.decode(raw, signing_key(), algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER,
                        options={"require": ["iat", "exp", "sub", "gid", "kind", "jti"], "strict_aud": True})
    if claims["kind"] != kind:
        raise jwt.InvalidTokenError
    try:
        claims["gid"] = UUID(claims["gid"])
        claims["jti"].encode("ascii")
    except (ValueError, TypeError, AttributeError):
        raise jwt.InvalidTokenError from None
    return claims


def bearer_value(request):
    header = request.headers.get("Authorization", "")
    if not header:
        return None
    scheme, _, token = header.partition(" ")
    return token if scheme.lower() == "bearer" else ""


def grant_matches(grant, claims, user):
    return (str(user.pk) == claims["sub"] and grant.user_id == user.pk and user.is_active
            and user.email_verified_at is not None and grant.expires_at > timezone.now()
            and constant_time_compare(grant.user_state, user.get_session_auth_hash()))


def cookie_matches(request, grant):
    return (request.user.is_authenticated and request.user.pk == grant.user_id
            and constant_time_compare(grant.session_binding, session_binding(request)))


@sensitive_variables("token", "claims")
def authenticate_access(request, token, *, read_only=False):
    from .security import is_privileged

    claims = decode(token, "access")
    grant = ApiGrant.objects.select_related("user").filter(pk=claims["gid"]).first()
    if grant is None or not grant_matches(grant, claims, grant.user):
        raise jwt.InvalidTokenError
    if (settings.PRIVILEGED_MFA_REQUIRED and is_privileged(grant.user)
            and request.session.get("privileged_mfa_user") != grant.user_id):
        raise jwt.InvalidTokenError
    needs_cookie = (not read_only and request.method not in {"GET", "HEAD", "OPTIONS"}) or is_privileged(grant.user)
    if (needs_cookie or request.user.is_authenticated) and not cookie_matches(request, grant):
        raise jwt.InvalidTokenError
    return grant.user


def start_grant(request, user):
    from .security import is_privileged

    if not user.email_verified_at:
        return None, None
    if (settings.PRIVILEGED_MFA_REQUIRED and is_privileged(user)
            and request.session.get("privileged_mfa_user") != user.pk):
        return None, None
    jti = secrets.token_urlsafe(32)
    grant = ApiGrant.objects.create(
        user=user, session_binding=session_binding(request), user_state=user.get_session_auth_hash(),
        refresh_digest=digest(jti),
        expires_at=min(request.session.get_expiry_date(), timezone.now() + timedelta(days=settings.JWT_REFRESH_DAYS)),
    )
    request.session["jwt_active"] = True
    return grant, jti


def access_payload(grant):
    return {"accessToken": encode(grant, "access", secrets.token_urlsafe(32))}


def set_refresh(response, grant, jti):
    if grant is not None:
        response.set_cookie(COOKIE, encode(grant, "refresh", jti), expires=grant.expires_at,
                            path=COOKIE_PATH, httponly=True, secure=settings.SESSION_COOKIE_SECURE, samesite="Strict")
    return response


def revoke_session(request):
    if request.session.pop("jwt_active", False):
        ApiGrant.objects.filter(session_binding=session_binding(request)).delete()


def rebind_session(request, previous_binding):
    if request.session.get("jwt_active"):
        ApiGrant.objects.filter(session_binding=previous_binding).update(session_binding=session_binding(request))
