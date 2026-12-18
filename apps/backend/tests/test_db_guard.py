"""The protection against the wrong database (no database connection needed)."""

import pytest

from config.db_guard import (
    UnsafeTestDatabase,
    assert_safe_database_settings,
    assert_test_database_url,
    validate_test_database_url,
)


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://helpdesk:pw@localhost:5433/helpdesk_test",
        "postgres://u:p@127.0.0.1/helpdesk_test",
        "postgresql://u:p@postgres:5432/test",
        "postgresql://u:p@LOCALHOST:5432/Helpdesk_TEST?sslmode=disable",
    ],
)
def test_accepts_local_and_ci_test_databases(url):
    params, reason = validate_test_database_url(url)
    assert reason is None
    assert "test" in params["NAME"].lower()


def test_parses_the_connection_parameters():
    params, _ = validate_test_database_url("postgresql://us%40er:p%3Aw@localhost:5433/my_test")
    assert params == {
        "HOST": "localhost",
        "PORT": "5433",
        "NAME": "my_test",
        "USER": "us@er",
        "PASSWORD": "p:w",
    }


@pytest.mark.parametrize("url", [None, ""])
def test_rejects_a_missing_url(url):
    params, reason = validate_test_database_url(url)
    assert params is None
    assert "TEST_DATABASE_URL" in reason


@pytest.mark.parametrize(
    "url",
    ["mysql://u:p@localhost/helpdesk_test", "localhost:5432/helpdesk_test", "sqlite:///test.db"],
)
def test_rejects_other_schemes(url):
    _, reason = validate_test_database_url(url)
    assert "postgres" in reason


@pytest.mark.parametrize(
    "url",
    [
        # A made-up RDS-like host without credentials (a password here would look
        # like a leaked secret to GitHub's secret scanning)
        "postgresql://db.abc123.eu-central-1.rds.amazonaws.com/helpdesk_test",
        "postgresql://u:p@localhost:5432,prod-db:5432/helpdesk_test",
        "postgresql://u:p@postgresql:5432/helpdesk_test",
        "postgresql://u:p@/helpdesk_test",
    ],
)
def test_rejects_hosts_that_are_not_allowed(url):
    _, reason = validate_test_database_url(url)
    assert "host not allowed" in reason


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://u:p@localhost:5432/helpdesk",
        "postgresql://u:p@localhost:5432/",
        "postgresql://u:p@localhost:5432",
        "postgresql://u:p@localhost:5432/helpdesk?application_name=test",
    ],
)
def test_rejects_a_name_without_test(url):
    _, reason = validate_test_database_url(url)
    assert '"test"' in reason


def test_assert_raises_a_clear_error():
    with pytest.raises(UnsafeTestDatabase, match=r'The tests will not run: .*"test"'):
        assert_test_database_url("postgresql://u:p@localhost:5432/helpdesk")


def test_final_settings_check():
    good = {"HOST": "localhost", "NAME": "x_test", "TEST": {"NAME": "x_test"}}
    assert_safe_database_settings(good)

    for bad in (
        {**good, "HOST": "prod.example.com"},
        # pytest-django would create and drop another database than the checked one
        {**good, "TEST": {"NAME": "test_x_test"}},
        {**good, "TEST": {}},
    ):
        with pytest.raises(UnsafeTestDatabase):
            assert_safe_database_settings(bad)


def test_the_running_test_settings_passed_the_guard(settings):
    database = settings.DATABASES["default"]
    assert database["TEST"]["NAME"] == database["NAME"]
    assert "test" in database["NAME"]
