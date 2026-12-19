import hashlib
import logging
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from .models import EmailProof


logger = logging.getLogger(__name__)


def proof_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue_email_proof(purpose, email, user=None, *, subject_digest=""):
    if not settings.IDENTITY_LOCAL_ENABLED:
        raise RuntimeError("Email proof delivery is disabled outside local identity.")
    token = secrets.token_urlsafe(32)
    proof = EmailProof.objects.create(
        digest=proof_digest(token),
        purpose=purpose,
        email=email,
        user=user,
        user_state=user.get_session_auth_hash() if user else subject_digest,
        expires_at=timezone.now() + (
            timedelta(minutes=30) if purpose in {EmailProof.Purpose.RESET, EmailProof.Purpose.ADD_PASSWORD}
            else timedelta(hours=24)
        ),
    )
    fields = {"token": token}
    if purpose == EmailProof.Purpose.RESET:
        route, action = "/reset-password", "Reset your password"
        fields["uid"] = str(user.pk)
    elif purpose == EmailProof.Purpose.ADD_PASSWORD:
        route, action = "/account", "Add a password"
        fields = {"passwordToken": token}
    else:
        route, action = "/verify-email", "Verify your email"
        if purpose == EmailProof.Purpose.GOOGLE_EMAIL:
            fields["method"] = "google"
    url = settings.IDENTITY_APP_ORIGIN.rstrip("/") + route + "#" + urlencode(fields)
    try:
        delivered = send_mail(
            f"{action} · SportSync",
            f"{action} using this one-time link:\n\n{url}\n\nIf you did not request this, ignore this message.",
            None,
            [email],
        )
    except OSError:
        delivered = 0
    if not delivered:
        proof.delete()
        logger.warning("Identity email could not be delivered.")


def lock_proof(purpose, token):
    return EmailProof.objects.select_for_update().filter(
        pk=proof_digest(token), purpose=purpose, consumed_at__isnull=True, expires_at__gt=timezone.now()
    ).first()


def consume_proof(proof):
    proof.consumed_at = timezone.now()
    proof.save(update_fields=["consumed_at"])
