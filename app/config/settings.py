import os
import re
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parents[1]
ROOT = BASE_DIR.parent
local = dotenv_values(ROOT / ".env", interpolate=False) if not os.getenv("DJANGO_SECRET_KEY") else {}


def setting(name, default=""):
    return os.environ.get(name, local.get(name, default)) or ""


def secret(name):
    value = setting(name)
    hosted_password = name == "DB_PASSWORD" and setting("SUPABASE_URL")
    if not value or (not hosted_password and len(value) < 32) or value.startswith("replace-"):
        raise ImproperlyConfigured(f"Generate {name} with scripts/configure.py or set it on the host.")
    return value


SECRET_KEY = secret("DJANGO_SECRET_KEY")
DEBUG = False
PUBLIC_HOST = setting("PUBLIC_HOST") or setting("RENDER_EXTERNAL_HOSTNAME")
if PUBLIC_HOST and not re.fullmatch(r"[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+", PUBLIC_HOST):
    raise ImproperlyConfigured("PUBLIC_HOST must be one hostname without a scheme or port.")
ALLOWED_HOSTS = [PUBLIC_HOST] if PUBLIC_HOST else ["127.0.0.1", "localhost", "[::1]"]
if PUBLIC_HOST:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 3600
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = bool(PUBLIC_HOST)
SESSION_COOKIE_HTTPONLY = CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 8 * 3600
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "desk",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "desk.uploads.UploadLimit",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": ["django.contrib.auth.context_processors.auth"]},
}]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": "practicedesk", "USER": "desk", "PASSWORD": secret("DB_PASSWORD"),
    "HOST": setting("DB_HOST", "127.0.0.1"), "PORT": setting("DB_PORT", "55432"),
    "CONN_MAX_AGE": 60, "CONN_HEALTH_CHECKS": True, "OPTIONS": {"connect_timeout": 5},
}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SUPABASE_URL = setting("SUPABASE_URL").rstrip("/")
SUPABASE_SECRET_KEY = setting("SUPABASE_SECRET_KEY")
if setting("RENDER") or SUPABASE_URL or SUPABASE_SECRET_KEY:
    project = re.fullmatch(r"https://([a-z0-9]{20})\.supabase\.co", SUPABASE_URL)
    if not project or not SUPABASE_SECRET_KEY.startswith(("sb_secret_", "eyJ")):
        raise ImproperlyConfigured("Set the Supabase project URL and server secret key.")
    if not re.fullmatch(r"[a-z0-9-]+\.pooler\.supabase\.com", setting("DB_HOST")):
        raise ImproperlyConfigured("Use the Supabase Session pooler hostname.")
    if setting("RENDER") and not PUBLIC_HOST:
        raise ImproperlyConfigured("Missing Render hostname.")
    DATABASES["default"].update(
        USER="postgres." + project[1], NAME="postgres", PORT="5432",
        OPTIONS={"connect_timeout": 10, "sslmode": "require", "prepare_threshold": None},
    )
    # Session pooling keeps this search path on the connection. Never fall back
    # to public, which can be exposed through the Supabase Data API.
    from django.db.backends.signals import connection_created

    def private_schema(sender, connection, **kwargs):
        with connection.cursor() as cursor:
            cursor.execute("SET search_path TO practicedesk")

    connection_created.connect(private_schema, weak=False)
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                      "LOCATION": "ranked-passages", "TIMEOUT": 120, "OPTIONS": {"MAX_ENTRIES": 256}}}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + validator}
    for validator in ("UserAttributeSimilarityValidator", "MinimumLengthValidator",
                      "CommonPasswordValidator", "NumericPasswordValidator")
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "workspace"
LOGOUT_REDIRECT_URL = "login"
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True
MEDIA_ROOT = Path(setting("PRIVATE_ROOT", str(ROOT / "storage"))).resolve()
TESSDATA = Path(setting("TESSDATA", str(ROOT / "data/tessdata")))
FILE_UPLOAD_PERMISSIONS = 0o600
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o700
DATA_UPLOAD_MAX_NUMBER_FIELDS = 32
DATA_UPLOAD_MAX_NUMBER_FILES = 100
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024*1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 65536
# Do not log untrusted request paths, cookies, form data or database parameters.
LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "handlers": {"discard": {"class": "logging.NullHandler"}},
    "loggers": {"django": {"handlers": ["discard"], "propagate": False}},
}
