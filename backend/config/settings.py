import json
import os
from ipaddress import ip_network
import re
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BASE_DIR.parent


def load_local_environment():
    path = BASE_DIR / ".env"
    if not path.is_file():
        return
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, separator, value = line.partition("=")
        if not separator or not name.startswith("SPORTSYNC_") or not name.isidentifier() or not name.isupper():
            raise ImproperlyConfigured(f"Check the variable assignment on line {number} of backend/.env.")
        value = value.strip()
        if len(value) >= 2 and value[0] in {"'", '"'} and value[-1] == value[0]:
            value = value[1:-1]
        os.environ.setdefault(name, value)


load_local_environment()

DEBUG = os.environ.get("SPORTSYNC_DEBUG") == "1"
SECRET_KEY = os.environ.get("SPORTSYNC_SECRET_KEY", "")
if not SECRET_KEY or (not DEBUG and len(SECRET_KEY) < 50):
    raise ImproperlyConfigured("Set SPORTSYNC_SECRET_KEY before startup, with at least 50 characters for production.")

def environment_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


def is_exact_https_origin(origin):
    try:
        parts = urlsplit(origin)
        port = parts.port
    except ValueError:
        return False
    return (bool(parts.hostname) and parts.scheme == "https" and parts.username is None
            and not (parts.path or parts.query or parts.fragment)
            and not any(character.isspace() or character in "*\\" for character in origin)
            and (port is None or port > 0))


ALLOWED_HOSTS = environment_list("SPORTSYNC_ALLOWED_HOSTS", "localhost,127.0.0.1" if DEBUG else "")
CSRF_TRUSTED_ORIGINS = environment_list("SPORTSYNC_CSRF_TRUSTED_ORIGINS")
if not DEBUG:
    if not ALLOWED_HOSTS or any(host.startswith(".") or "*" in host or "/" in host for host in ALLOWED_HOSTS):
        raise ImproperlyConfigured("Set explicit SPORTSYNC_ALLOWED_HOSTS for production.")
    for origin in CSRF_TRUSTED_ORIGINS:
        if not is_exact_https_origin(origin):
            raise ImproperlyConfigured("Production CSRF origins must be exact HTTPS origins.")
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "accounts",
    "catalogue",
    "reservations",
    "memberships",
    "commerce",
    "coaching",
    "equipment",
    "athlete_progress",
    "sports_events",
]

MIDDLEWARE = [
    "config.identity_ingress.IdentityIngressMiddleware",
    "django.middleware.security.SecurityMiddleware",
    *([] if DEBUG else ["whitenoise.middleware.WhiteNoiseMiddleware"]),
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.security.IdentitySessionMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

local_profile = os.environ.get("SPORTSYNC_LOCAL_DB_PROFILE")
if local_profile:
    if not DEBUG:
        raise ImproperlyConfigured("Local MySQL profiles require development settings.")
    config_path = ROOT_DIR / ".runtime" / "mysql" / "connection.json"
    try:
        database = json.loads(config_path.read_text(encoding="utf-8"))[local_profile]
    except (OSError, ValueError, KeyError) as error:
        raise ImproperlyConfigured("The requested local MySQL profile is unavailable.") from error
else:
    database = {key.lower(): os.environ.get("SPORTSYNC_DB_" + key, "") for key in ("NAME", "USER", "PASSWORD", "HOST", "PORT")}

if not all(database.values()):
    raise ImproperlyConfigured("Set a complete MySQL connection profile for SportSync.")

DATABASES = {"default": {
    "ENGINE": "django.db.backends.mysql",
    **{key.upper(): value for key, value in database.items()},
    "CONN_HEALTH_CHECKS": True,
    "OPTIONS": {"charset": "utf8mb4", "init_command": "SET sql_mode='STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION'"},
}}
if local_profile == "test":
    DATABASES["default"]["TEST"] = {"NAME": database["name"]}

mysql_ca = os.environ.get("SPORTSYNC_DB_TLS_CA", "").strip()
if mysql_ca:
    ca_path = Path(mysql_ca)
    if local_profile or not ca_path.is_absolute() or not ca_path.is_file():
        raise ImproperlyConfigured("Use an absolute MySQL CA file with a dedicated connection profile.")
    DATABASES["default"]["OPTIONS"].update(ssl={"ca": str(ca_path)}, ssl_mode="VERIFY_IDENTITY")
elif not DEBUG and database["host"] not in {"localhost", "127.0.0.1", "::1"}:
    raise ImproperlyConfigured("Set SPORTSYNC_DB_TLS_CA for a remote production MySQL connection.")

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True
RESERVATION_ADVANCE_DAYS = 30
RESERVATION_NOTICE_MINUTES = 30
RESERVATION_CANCELLATION_MINUTES = 120
ATTENDANCE_CHECK_IN_OPEN_MINUTES = 30
ATTENDANCE_ON_TIME_GRACE_MINUTES = 10
RESERVATION_IDEMPOTENCY_DAYS = 7
COMMERCE_LIVE_TAX_ENABLED = False
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "static-collected"
if not DEBUG:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_HTTPONLY = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 0 if DEBUG else 365 * 24 * 60 * 60
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG and os.environ.get("SPORTSYNC_HSTS_INCLUDE_SUBDOMAINS") == "1"
SECURE_HSTS_PRELOAD = not DEBUG and os.environ.get("SPORTSYNC_HSTS_PRELOAD") == "1"
if SECURE_HSTS_PRELOAD and not SECURE_HSTS_INCLUDE_SUBDOMAINS:
    raise ImproperlyConfigured("HSTS preload requires an approved includeSubDomains policy.")
try:
    TRUSTED_HTTPS_PROXY_NETWORKS = tuple(
        ip_network(value) for value in environment_list("SPORTSYNC_TRUSTED_HTTPS_PROXY_NETWORKS")
    )
except ValueError:
    raise ImproperlyConfigured("Configure valid trusted ingress networks.") from None
if any(network.prefixlen == 0 for network in TRUSTED_HTTPS_PROXY_NETWORKS):
    raise ImproperlyConfigured("Trusted ingress networks cannot cover all addresses.")
if os.environ.get("SPORTSYNC_TRUST_PROXY_HTTPS") == "1" and not TRUSTED_HTTPS_PROXY_NETWORKS:
    raise ImproperlyConfigured("Configure verified ingress networks before trusting proxy HTTPS.")
CSRF_FAILURE_VIEW = "accounts.views.csrf_failure"

# Production identity stays closed until mail, HTTPS origin and privileged MFA are ready.
IDENTITY_LOCAL_ENABLED = DEBUG and local_profile in {"runtime", "test"}
PRIVILEGED_MFA_REQUIRED = not DEBUG or os.environ.get("SPORTSYNC_REQUIRE_PRIVILEGED_MFA") == "1"
MFA_ENCRYPTION_KEY = os.environ.get("SPORTSYNC_MFA_ENCRYPTION_KEY", "")
if MFA_ENCRYPTION_KEY:
    from cryptography.fernet import Fernet

    try:
        Fernet(MFA_ENCRYPTION_KEY)
    except (ValueError, UnicodeError):
        raise ImproperlyConfigured("Set a valid MFA encryption key.") from None
elif DEBUG and PRIVILEGED_MFA_REQUIRED:
    raise ImproperlyConfigured("Set an MFA encryption key before enabling privileged MFA locally.")
def bounded_integer(name, default, maximum):
    try:
        value = int(os.environ.get(name, default))
    except ValueError:
        raise ImproperlyConfigured(f"{name} must be an integer.") from None
    if not 1 <= value <= maximum:
        raise ImproperlyConfigured(f"{name} must be between 1 and {maximum}.")
    return value


JWT_ACCESS_MINUTES = bounded_integer("SPORTSYNC_JWT_ACCESS_MINUTES", 15, 30)
JWT_REFRESH_DAYS = bounded_integer("SPORTSYNC_JWT_REFRESH_DAYS", 7, 30)
JWT_SIGNING_KEY = os.environ.get("SPORTSYNC_JWT_SIGNING_KEY", "")
if JWT_SIGNING_KEY and len(JWT_SIGNING_KEY.encode("utf-8")) < 32:
    raise ImproperlyConfigured("SPORTSYNC_JWT_SIGNING_KEY must contain at least 32 bytes.")
IDENTITY_APP_ORIGIN = os.environ.get("SPORTSYNC_IDENTITY_APP_ORIGIN", "http://localhost:4174")
if not DEBUG and not is_exact_https_origin(IDENTITY_APP_ORIGIN):
    raise ImproperlyConfigured("Set SPORTSYNC_IDENTITY_APP_ORIGIN to the exact production HTTPS origin.")
GOOGLE_DEV_CLIENT_ID = os.environ.get("SPORTSYNC_GOOGLE_DEV_CLIENT_ID", "").strip()
GOOGLE_PROD_CLIENT_ID = os.environ.get("SPORTSYNC_GOOGLE_PROD_CLIENT_ID", "").strip()
production_identity = os.environ.get("SPORTSYNC_PRODUCTION_IDENTITY", "0")
PRODUCTION_API_HOST = os.environ.get("SPORTSYNC_PRODUCTION_API_HOST", "")
PRODUCTION_ADMIN_HOST = os.environ.get("SPORTSYNC_PRODUCTION_ADMIN_HOST", "")
IDENTITY_PRODUCTION_ENABLED = production_identity == "1"
if production_identity not in {"0", "1"}:
    raise ImproperlyConfigured("SPORTSYNC_PRODUCTION_IDENTITY must be 0 or 1.")
if IDENTITY_PRODUCTION_ENABLED:
    canonical_host = urlsplit(IDENTITY_APP_ORIGIN).hostname
    hosts = [canonical_host, PRODUCTION_API_HOST]
    if PRODUCTION_ADMIN_HOST:
        hosts.append(PRODUCTION_ADMIN_HOST)
    if (DEBUG or not MFA_ENCRYPTION_KEY
            or len(set(hosts)) != len(hosts)
            or any(not host or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host)
                   for host in hosts)
            or IDENTITY_APP_ORIGIN != f"https://{canonical_host}"
            or set(ALLOWED_HOSTS) != set(hosts[1:])
            or CSRF_TRUSTED_ORIGINS != [IDENTITY_APP_ORIGIN]
            or (GOOGLE_PROD_CLIENT_ID and (
                GOOGLE_PROD_CLIENT_ID == GOOGLE_DEV_CLIENT_ID
                or not re.fullmatch(r"[a-zA-Z0-9-]+\.apps\.googleusercontent\.com", GOOGLE_PROD_CLIENT_ID)
            ))):
        raise ImproperlyConfigured("Production identity requires dedicated HTTPS hosts, canonical CSRF origin and MFA configuration.")
GOOGLE_LOCAL_HOSTS = set(environment_list("SPORTSYNC_GOOGLE_LOCAL_HOSTS", "localhost:4174,localhost:4175"))
production_workflows = os.environ.get("SPORTSYNC_PRODUCTION_WORKFLOWS", "0")
production_demo = os.environ.get("SPORTSYNC_PRODUCTION_DEMO_DATA", "0")
if any(value not in {"0", "1"} for value in (production_workflows, production_demo)):
    raise ImproperlyConfigured("Production workflow and demo switches must be 0 or 1.")
PRODUCTION_WORKFLOWS_ENABLED = production_workflows == "1"
PRODUCTION_DEMO_DATA_ENABLED = production_demo == "1"
if PRODUCTION_WORKFLOWS_ENABLED and not IDENTITY_PRODUCTION_ENABLED:
    raise ImproperlyConfigured("Production workflows require production identity.")
if PRODUCTION_DEMO_DATA_ENABLED and not PRODUCTION_WORKFLOWS_ENABLED:
    raise ImproperlyConfigured("Hosted demo data requires production workflows.")
if any(urlsplit("//" + host).hostname not in {"localhost", "127.0.0.1", "::1"} for host in GOOGLE_LOCAL_HOSTS):
    raise ImproperlyConfigured("SPORTSYNC_GOOGLE_LOCAL_HOSTS must contain loopback hosts.")
if IDENTITY_LOCAL_ENABLED:
    EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    EMAIL_FILE_PATH = ROOT_DIR / ".runtime" / "identity-mail"
    DEFAULT_FROM_EMAIL = "SportSync <noreply@sportsync.test>"
elif not DEBUG and os.environ.get("SPORTSYNC_SMTP_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = os.environ["SPORTSYNC_SMTP_HOST"]
    EMAIL_PORT = bounded_integer("SPORTSYNC_SMTP_PORT", 587, 65535)
    EMAIL_HOST_USER = os.environ.get("SPORTSYNC_SMTP_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("SPORTSYNC_SMTP_PASSWORD", "")
    DEFAULT_FROM_EMAIL = os.environ.get("SPORTSYNC_SMTP_FROM", "")
    if not DEFAULT_FROM_EMAIL or bool(EMAIL_HOST_USER) != bool(EMAIL_HOST_PASSWORD):
        raise ImproperlyConfigured("Configure a verified SMTP sender and supply both SMTP credentials or neither.")
    EMAIL_USE_TLS = True
    EMAIL_TIMEOUT = 10
