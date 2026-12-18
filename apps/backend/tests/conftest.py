import itertools

import pytest
from rest_framework.test import APIClient

from config.db_guard import assert_safe_database_settings


def pytest_configure(config):
    # Second check, on the final settings: also catches a --ds override that
    # bypasses config.settings_test
    from django.conf import settings

    for database in settings.DATABASES.values():
        assert_safe_database_settings(database)


_counter = itertools.count(1)

PASSWORD = "Correct-Horse-42"


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def register(client):
    """Register a new user through the API; returns (response, request body)."""

    def _register(**overrides):
        n = next(_counter)
        body = {
            "name": f"Test User {n}",
            "email": f"user{n}@example.com",
            "password": PASSWORD,
            **overrides,
        }
        return client.post("/api/users", body, format="json"), body

    return _register


@pytest.fixture
def make_user(register):
    """A registered user: {"id", "token", "email", "password", "name"}."""

    def _make_user(**overrides):
        response, body = register(**overrides)
        assert response.status_code == 201, response.json()
        data = response.json()
        return {**body, "id": data["id"], "token": data["token"]}

    return _make_user


@pytest.fixture
def auth():
    def _auth(user):
        return {"HTTP_AUTHORIZATION": f"Bearer {user['token']}"}

    return _auth


@pytest.fixture
def create_ticket(client, auth):
    def _create_ticket(user, **overrides):
        body = {"product": "iPhone", "description": "It does not turn on", **overrides}
        return client.post("/api/tickets", body, format="json", **auth(user))

    return _create_ticket
