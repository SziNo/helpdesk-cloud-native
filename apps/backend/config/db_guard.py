"""Protection against running the tests on the wrong database.

pytest-django CREATES and at the end DROPS the test database. If the test
settings pointed at a development, shared or production server, a test run
could destroy real data. So the tests only run when the database is clearly a
local test database:

  - TEST_DATABASE_URL is set (a separate variable: the DB_* values of .env are never used),
  - the scheme is postgres:// or postgresql://,
  - every host is localhost, 127.0.0.1 or postgres (docker / CI service container),
  - the database name contains "test" (e.g. helpdesk_test).

The check runs when config.settings_test is imported (before Django opens any
connection) and again in tests/conftest.py for the final settings.
"""

from urllib.parse import unquote, urlsplit

ALLOWED_HOSTS = ("localhost", "127.0.0.1", "postgres")
ALLOWED_SCHEMES = ("postgres", "postgresql")

HELP = (
    "Example for a local run:\n"
    "  docker run -d --rm --name helpdesk-test-db -p 5433:5432 \\\n"
    "    -e POSTGRES_USER=helpdesk -e POSTGRES_PASSWORD=helpdesk postgres:18.7-trixie\n"
    "  TEST_DATABASE_URL=postgresql://helpdesk:helpdesk@localhost:5433/helpdesk_test uv run pytest"
)


class UnsafeTestDatabase(Exception):
    pass


def check_host_and_name(hosts, name):
    """Return the reason why these are not safe, or None if they are."""
    bad_hosts = [h for h in hosts if h not in ALLOWED_HOSTS]
    if not hosts or bad_hosts:
        return (
            f"host not allowed: {', '.join(bad_hosts) or '(empty)'} "
            f"(allowed: {', '.join(ALLOWED_HOSTS)})"
        )
    if "test" not in (name or "").lower():
        return f'the database name ("{name or "(not set)"}") does not contain "test"'
    return None


def validate_test_database_url(url):
    """Returns (connection parameters, None) or (None, reason)."""
    if not url:
        return None, "the TEST_DATABASE_URL environment variable is not set"

    parts = urlsplit(url)
    if parts.scheme not in ALLOWED_SCHEMES:
        return None, "only postgres:// or postgresql:// URLs are allowed"

    # postgresql://user:password@host1:port1,host2:port2/name?options
    host_list = parts.netloc.rpartition("@")[2]
    hosts = []
    for item in host_list.split(","):
        host = item.strip()
        # "[::1]:5432" (IPv6) or "localhost:5432"
        host = host[1 : host.find("]")] if host.startswith("[") else host.split(":")[0]
        if host:
            hosts.append(host.lower())

    name = unquote(parts.path.lstrip("/"))
    reason = check_host_and_name(hosts, name)
    if reason:
        return None, reason

    try:
        port = parts.port or 5432
    except ValueError:
        return None, "the port is not a number"

    return {
        "HOST": hosts[0],
        "PORT": str(port),
        "NAME": name,
        "USER": unquote(parts.username or ""),
        "PASSWORD": unquote(parts.password or ""),
    }, None


def _fail(reason):
    raise UnsafeTestDatabase(
        f"The tests will not run: {reason}.\n"
        "The test run creates and drops its database, so it may only use a local / CI "
        "test database.\n" + HELP
    )


def assert_test_database_url(url):
    params, reason = validate_test_database_url(url)
    if reason:
        _fail(reason)
    return params


def assert_safe_database_settings(database):
    """Check the final Django settings of one database (after any override)."""
    test_name = (database.get("TEST") or {}).get("NAME")
    reason = check_host_and_name([str(database.get("HOST", "")).lower()], test_name)
    if not reason and test_name != database.get("NAME"):
        reason = "the test database name differs from the configured name"
    if reason:
        _fail(reason)
