import json
import re
import time
from http.client import HTTPSConnection, HTTPException
from types import SimpleNamespace

from django.conf import settings
from django.core.cache import cache
from django.views.decorators.debug import sensitive_variables
from google.auth import exceptions
from google.oauth2 import id_token


CERTS_URL = "https://www.googleapis.com/oauth2/v1/certs"
CERTS_CACHE_KEY = "sportsync:google-sign-in:public-certs"


class InvalidGoogleCredential(Exception):
    pass


class GoogleUnavailable(Exception):
    pass


def google_client_id(request):
    if settings.IDENTITY_LOCAL_ENABLED and request.get_host() in settings.GOOGLE_LOCAL_HOSTS:
        return settings.GOOGLE_DEV_CLIENT_ID or None
    if (settings.IDENTITY_PRODUCTION_ENABLED and request.is_secure()
            and request.get_host() == settings.PRODUCTION_API_HOST):
        return settings.GOOGLE_PROD_CLIENT_ID or None
    return None


def google_certs(url, method="GET"):
    # The verifier uses this transport only for Google's public certificates.
    if url != CERTS_URL or method != "GET":
        raise exceptions.TransportError("Unexpected certificate request.")
    data = cache.get(CERTS_CACHE_KEY)
    if data is not None:
        return SimpleNamespace(status=200, data=data)
    conn = HTTPSConnection("www.googleapis.com", timeout=4)
    try:
        conn.request("GET", "/oauth2/v1/certs")
        response = conn.getresponse()
        data = response.read(65537)
        if response.status != 200 or len(data) > 65536:
            raise exceptions.TransportError("Google certificates unavailable.")
        certs = json.loads(data)
        if not isinstance(certs, dict) or not certs or not all(
            isinstance(cert, str) and cert.startswith("-----BEGIN CERTIFICATE-----") for cert in certs.values()
        ):
            raise exceptions.TransportError("Google certificates unavailable.")
        controls = response.getheader("Cache-Control", "").lower()
        max_age = re.search(r"(?:^|,)\s*max-age=(\d+)", controls)
        if max_age:
            remaining = int(max_age[1]) - int(response.getheader("Age", "0"))
            if remaining > 0 and "no-store" not in controls and "no-cache" not in controls:
                cache.set(CERTS_CACHE_KEY, data, min(remaining, 3600))
    except (OSError, HTTPException, ValueError) as error:
        raise exceptions.TransportError("Google certificates unavailable.") from error
    finally:
        conn.close()
    return SimpleNamespace(status=200, data=data)


@sensitive_variables("credential", "claims")
def verify_google_credential(credential, client_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", credential):
        raise InvalidGoogleCredential
    try:
        claims = id_token.verify_oauth2_token(credential, google_certs, audience=client_id)
    except exceptions.TransportError:
        raise GoogleUnavailable from None
    except (exceptions.GoogleAuthError, ValueError, TypeError, KeyError, RecursionError):
        raise InvalidGoogleCredential from None
    subject = claims.get("sub")
    nonce = claims.get("nonce")
    expiry = claims.get("exp")
    issued = claims.get("iat")
    if (
        not isinstance(subject, str) or not re.fullmatch(r"[!-~]{1,255}", subject)
        or not isinstance(nonce, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", nonce)
        or type(expiry) is not int or expiry <= time.time()
        or type(issued) is not int or issued > time.time() or issued >= expiry
        or claims.get("azp", client_id) != client_id
    ):
        raise InvalidGoogleCredential
    return claims
