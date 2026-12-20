"""ensure_superuser: the admin user for the migration Job (k8s/jobs/migrate)."""

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from accounts.models import User

pytestmark = pytest.mark.django_db

ENV = {
    "DJANGO_SUPERUSER_EMAIL": "Admin@Example.com",
    "DJANGO_SUPERUSER_NAME": "Admin",
    "DJANGO_SUPERUSER_PASSWORD": "Correct-Horse-42",
}


def run():
    out = StringIO()
    call_command("ensure_superuser", stdout=out)
    return out.getvalue()


def test_creates_a_superuser_with_a_normalized_email(monkeypatch):
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    output = run()
    user = User.objects.get(email="admin@example.com")
    assert user.is_superuser and user.is_staff
    assert user.check_password("Correct-Horse-42")
    assert "created" in output
    # The password never reaches the log
    assert "Correct-Horse-42" not in output


def test_second_run_changes_nothing(monkeypatch):
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    run()
    user = User.objects.get(email="admin@example.com")
    user.set_password("Changed-In-The-Admin-7")
    user.save()

    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "A-New-Secret-Value-9")
    output = run()

    assert User.objects.filter(email="admin@example.com").count() == 1
    # A password changed in the admin site is kept
    assert User.objects.get(email="admin@example.com").check_password("Changed-In-The-Admin-7")
    assert "unchanged" in output


@pytest.mark.parametrize("missing", list(ENV))
def test_missing_variable_fails(monkeypatch, missing):
    for name, value in ENV.items():
        if name != missing:
            monkeypatch.setenv(name, value)
    monkeypatch.delenv(missing, raising=False)
    with pytest.raises(CommandError, match=missing):
        run()
    assert not User.objects.exists()
