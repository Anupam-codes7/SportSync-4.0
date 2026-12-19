import base64
import hmac
import secrets
import time

from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth import logout
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods

from . import api_tokens
from .models import PrivilegedFactor, User
from .security import FRESH_PROOF_AGE, is_privileged, rate_limit

MFA_PATH = "/api/v1/auth/mfa/"


def code_at(secret, step):
    digest = hmac.digest(secret, step.to_bytes(8, "big"), "sha1")
    offset = digest[-1] & 15
    value = int.from_bytes(digest[offset:offset + 4], "big") & 0x7fffffff
    return f"{value % 1_000_000:06d}"


def matching_step(secret, code, previous):
    step = int(time.time()) // 30
    if len(code) == 6 and code.isascii() and code.isdigit():
        for candidate in (step, step - 1, step + 1):
            if candidate > previous and hmac.compare_digest(code_at(secret, candidate), code):
                return candidate
    return None


def recovery_digest(user_id, code):
    return salted_hmac("sportsync.mfa.recovery", f"{user_id}:{code}", algorithm="sha256").hexdigest()


@sensitive_post_parameters("code", "password")
@sensitive_variables("secret", "code", "password", "recovery_codes", "display_secret", "cipher", "context")
@never_cache
@require_http_methods(["GET", "POST"])
def challenge(request):
    user = request.user
    if not settings.PRIVILEGED_MFA_REQUIRED or not user.is_authenticated or not is_privileged(user) or not user.email_verified_at:
        return HttpResponse(status=403)
    if request.method == "POST" and request.POST.get("action") == "cancel":
        logout(request)
        return tokens_clear_redirect()
    if not settings.MFA_ENCRYPTION_KEY:
        return HttpResponse("Verification is unavailable.", status=503)
    if request.session.get("privileged_mfa_user") == user.pk:
        return redirect("/account")
    cipher = Fernet(settings.MFA_ENCRYPTION_KEY)
    enrolling = not PrivilegedFactor.objects.filter(user=user).exists()
    age = int(time.time()) - request.session.get("identity_started_at", 0)
    if enrolling and age >= FRESH_PROOF_AGE:
        return render(request, "accounts/mfa.html", {"expired": True}, status=403)
    display_secret = None
    if enrolling:
        if "mfa_pending" not in request.session:
            request.session["mfa_pending"] = cipher.encrypt(secrets.token_bytes(20)).decode("ascii")
        display_secret = base64.b32encode(cipher.decrypt(request.session["mfa_pending"])).decode("ascii")
    context = {"secret": display_secret, "require_password": enrolling and user.has_usable_password()}
    if request.method == "GET":
        return render(request, "accounts/mfa.html", context)
    if retry := rate_limit(request, "privileged_mfa", str(user.pk), account_limit=8, ip_limit=40):
        return HttpResponse("Try again later.", status=429, headers={"Retry-After": str(retry)})
    code = request.POST.get("code", "").strip()
    recovery_codes = None
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        if locked.get_session_auth_hash() != user.get_session_auth_hash() or not is_privileged(locked):
            return HttpResponse(status=403)
        factor = PrivilegedFactor.objects.select_for_update().filter(user=locked).first()
        if enrolling and factor is None:
            password = request.POST.get("password", "")
            secret = cipher.decrypt(request.session["mfa_pending"])
            step = matching_step(secret, code, -1)
            primary_confirmed = not locked.has_usable_password() or (len(password) <= 512 and locked.check_password(password))
            if primary_confirmed and step is not None:
                recovery_codes = [secrets.token_hex(12) for _ in range(10)]
                factor = PrivilegedFactor.objects.create(user=locked, encrypted_secret=request.session["mfa_pending"],
                    last_step=step, recovery_hashes=[recovery_digest(locked.pk, item) for item in recovery_codes])
        elif not enrolling and factor is not None:
            step = matching_step(cipher.decrypt(factor.encrypted_secret), code, factor.last_step)
            digest = recovery_digest(locked.pk, code) if len(code) == 24 else ""
            if step is not None:
                factor.last_step = step
                factor.save(update_fields=["last_step"])
            elif digest and any(hmac.compare_digest(digest, item) for item in factor.recovery_hashes):
                factor.recovery_hashes = [item for item in factor.recovery_hashes if not hmac.compare_digest(digest, item)]
                factor.save(update_fields=["recovery_hashes"])
            else:
                factor = None
        else:
            factor = None
        if factor is None:
            return render(request, "accounts/mfa.html", context | {"error": "Verification failed."}, status=400)
        api_tokens.revoke_session(request)
        request.session.cycle_key()
        request.session.pop("mfa_pending", None)
        request.session["privileged_mfa_user"] = locked.pk
        grant, jti = api_tokens.start_grant(request, locked)
    destination = "/admin/" if request.session.pop("mfa_admin_return", False) else "/account"
    response = render(request, "accounts/mfa.html", {"recovery_codes": recovery_codes, "destination": destination}) if recovery_codes else redirect(destination)
    return api_tokens.set_refresh(response, grant, jti)


def tokens_clear_redirect():
    response = redirect("/login")
    response.delete_cookie(api_tokens.COOKIE, path=api_tokens.COOKIE_PATH, samesite="Strict")
    return response
