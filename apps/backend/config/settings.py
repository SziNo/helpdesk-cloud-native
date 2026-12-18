"""Django settings for the helpdesk backend.

Every value comes from environment variables (12-factor): the same image runs
locally, in docker compose and on Kubernetes. See .env.example for the list.
"""

import os
from datetime import timedelta
from pathlib import Path

from config import env

BASE_DIR = Path(__file__).resolve().parent.parent

env.check_required()

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = env.get_bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.get_list("DJANGO_ALLOWED_HOSTS")
# Needed for the admin login form behind CloudFront (https://<your domain>), see the README
CSRF_TRUSTED_ORIGINS = env.get_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# Proxies whose X-Forwarded-For entry we believe (core.client_ip)
TRUSTED_PROXY_CIDRS = env.get_networks("TRUSTED_PROXY_CIDRS", env.DEFAULT_TRUSTED_PROXY_CIDRS)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "core",
    "accounts",
    "tickets",
]

MIDDLEWARE = [
    # First: answers the Kubernetes probes before the host check and the request log
    "core.middleware.HealthCheckMiddleware",
    "core.middleware.RequestLogMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# The frontend calls /api/tickets and /api/tickets/ alike. The URL patterns accept
# both, so Django must not redirect (a redirect would also lose a POST body).
APPEND_SLASH = False

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ["DB_HOST"],
        "PORT": os.environ["DB_PORT"],
        "NAME": os.environ["DB_NAME"],
        "USER": os.environ["DB_USER"],
        "PASSWORD": os.environ["DB_PASSWORD"],
        # Reuse a connection for a minute instead of one per request,
        # and check it before use (RDS failover, idle timeouts)
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        # Fail fast: /readyz must answer before the probe times out
        "OPTIONS": {"connect_timeout": 5},
    }
}

AUTH_USER_MODEL = "accounts.User"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# Under /api/ so the CloudFront rule "/api/* -> backend" also reaches the admin's files
STATIC_URL = "/api/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # Hashed, compressed file names: WhiteNoise can cache them forever
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Only the admin uses cookies. Secure cookies need HTTPS, which CloudFront gives;
# browsers also accept them on http://localhost.
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
# HTTPS redirect and HSTS are CloudFront's job (viewer protocol policy and response
# headers policy): the backend only sees HTTP from Envoy, so it must not redirect.
SILENCED_SYSTEM_CHECKS = ["security.W004", "security.W008"]
# SECURE_PROXY_SSL_HEADER is deliberately NOT set: Envoy (HTTP listener) rewrites
# X-Forwarded-Proto to "http", and other headers could be faked through the
# public NLB. See the README ("Behind proxies").

REST_FRAMEWORK = {
    # API: only the Bearer token. No session auth, so the API needs no CSRF token.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.FormParser",
    ],
    "EXCEPTION_HANDLER": "core.exceptions.api_exception_handler",
}

SIMPLE_JWT = {
    # One access token, valid for 30 days like before; no refresh flow (see "Open points")
    "ACCESS_TOKEN_LIFETIME": timedelta(days=30),
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "UPDATE_LAST_LOGIN": False,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "core.logging.JsonFormatter"}},
    "filters": {"below_error": {"()": "core.logging.BelowErrorFilter"}},
    "handlers": {
        # One JSON object per line: info/warning to stdout, errors to stderr
        "stdout": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "json",
            "filters": ["below_error"],
        },
        "stderr": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stderr",
            "formatter": "json",
            "level": "ERROR",
        },
    },
    "root": {"handlers": ["stdout", "stderr"], "level": "INFO"},
    "loggers": {
        # 4xx warnings would repeat our request log line; errors still show
        "django.request": {"level": "ERROR"},
        # runserver's own access lines: our request log already covers them
        "django.server": {"level": "WARNING"},
    },
}
