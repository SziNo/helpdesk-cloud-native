"""Regression tests for the "Old bugs fixed" list of the README (bugs 1-5)."""

import logging
from unittest import mock

import pytest

from accounts.models import User
from tickets.models import Ticket

pytestmark = pytest.mark.django_db

MISSING_ID = "00000000-0000-0000-0000-000000000000"


@pytest.fixture
def owner(make_user):
    return make_user()


class TestBug1UnexpectedErrorIs500:
    def test_500_not_200_and_no_internal_details(self, client, auth, owner, caplog):
        with mock.patch.object(
            Ticket.objects, "filter", side_effect=RuntimeError("simulated database error")
        ):
            response = client.get("/api/tickets", **auth(owner))

        assert response.status_code == 500
        # DJANGO_DEBUG is off: the client gets no internal detail ...
        assert response.json() == {"message": "Internal server error"}
        # ... but the log has the error with its stack trace
        record = next(r for r in caplog.records if r.message == "unhandled error")
        assert record.levelno == logging.ERROR
        assert "simulated database error" in str(record.exc_info[1])

    def test_with_debug_on_the_message_is_shown(self, client, auth, owner, settings):
        settings.DEBUG = True
        with mock.patch.object(Ticket.objects, "filter", side_effect=RuntimeError("boom")):
            response = client.get("/api/tickets", **auth(owner))
        assert response.status_code == 500
        assert response.json() == {"message": "boom"}


def test_bug2_delete_really_removes_the_ticket(client, auth, owner, create_ticket):
    ticket_id = create_ticket(owner).json()["id"]
    response = client.delete(f"/api/tickets/{ticket_id}", **auth(owner))
    assert response.status_code == 200
    assert not Ticket.objects.filter(id=ticket_id).exists()


def test_bug3_missing_ticket_404_for_ticket_and_notes_get_and_post(client, auth, owner):
    assert client.get(f"/api/tickets/{MISSING_ID}", **auth(owner)).status_code == 404

    notes = client.get(f"/api/tickets/{MISSING_ID}/notes", **auth(owner))
    assert notes.status_code == 404
    assert notes.json() == {"message": "Ticket not found"}

    add = client.post(
        f"/api/tickets/{MISSING_ID}/notes", {"text": "x"}, format="json", **auth(owner)
    )
    assert add.status_code == 404


def test_bug4_token_of_a_deleted_user_401(client, auth, owner):
    User.objects.filter(id=owner["id"]).delete()

    assert client.get("/api/users/me", **auth(owner)).status_code == 401
    assert client.get("/api/tickets", **auth(owner)).status_code == 401


def test_bug4_token_of_a_deactivated_user_401(client, auth, owner):
    User.objects.filter(id=owner["id"]).update(is_active=False)
    assert client.get("/api/tickets", **auth(owner)).status_code == 401


def test_bug5_put_does_not_change_the_owner_or_the_id(
    client, auth, owner, make_user, create_ticket
):
    other = make_user()
    ticket_id = create_ticket(owner).json()["id"]

    response = client.put(
        f"/api/tickets/{ticket_id}",
        {"status": "open", "user": other["id"], "id": MISSING_ID, "createdAt": "2000-01-01"},
        format="json",
        **auth(owner),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "open"
    assert response.json()["user"] == owner["id"]
    assert response.json()["id"] == ticket_id

    stored = Ticket.objects.get(id=ticket_id)
    assert str(stored.user_id) == owner["id"]
    assert stored.created_at.year != 2000


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"status": "xyz"}, "Please select a valid status"),
        ({"product": "Nokia"}, "Please select a valid product"),
    ],
)
def test_bug5_put_validates_400_and_nothing_changes(
    client, auth, owner, create_ticket, body, message
):
    ticket_id = create_ticket(owner).json()["id"]
    response = client.put(f"/api/tickets/{ticket_id}", body, format="json", **auth(owner))
    assert response.status_code == 400
    assert response.json() == {"message": message}

    stored = Ticket.objects.get(id=ticket_id)
    assert (stored.status, stored.product) == ("new", "iPhone")
