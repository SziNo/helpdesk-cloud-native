"""Settings for pytest (set in pyproject.toml: DJANGO_SETTINGS_MODULE).

The database comes ONLY from TEST_DATABASE_URL, checked by the guard before
anything else. The DB_* variables of a .env file are overwritten here, so a
test run can never reach the development or production database.
"""

import os
import secrets

from config.db_guard import assert_test_database_url

_db = assert_test_database_url(os.environ.get("TEST_DATABASE_URL"))

os.environ.update(
    {
        # A fresh random key per run: no secret in any file
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
        "DB_HOST": _db["HOST"],
        "DB_PORT": _db["PORT"],
        "DB_NAME": _db["NAME"],
        "DB_USER": _db["USER"],
        "DB_PASSWORD": _db["PASSWORD"],
        "DJANGO_ALLOWED_HOSTS": "testserver,localhost",
        "DJANGO_DEBUG": "false",
    }
)
os.environ.pop("TRUSTED_PROXY_CIDRS", None)

from config.settings import *  # noqa: E402, F403
from config.settings import DATABASES, STORAGES  # noqa: E402

# pytest-django would create "test_<name>"; use exactly the checked name instead,
# so the guard approved the database that is really created and dropped
DATABASES["default"]["TEST"] = {"NAME": _db["NAME"]}
# Tests should not need a database connection that lives across requests
DATABASES["default"]["CONN_MAX_AGE"] = 0

# The manifest storage needs `collectstatic` first; the tests do not
STORAGES["staticfiles"] = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}

# The real hasher is slow on purpose; tests create many users
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Serve the admin's static files from the apps, like in development (no collectstatic)
WHITENOISE_AUTOREFRESH = True
WHITENOISE_USE_FINDERS = True
