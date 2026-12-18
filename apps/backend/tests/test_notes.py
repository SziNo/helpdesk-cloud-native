"""Notes of a ticket."""

import pytest

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(make_user):
    return make_user()


@pytest.fixture
def ticket_id(owner, create_ticket):
    return create_ticket(owner).json()["id"]


def test_new_ticket_has_no_notes(client, auth, owner, ticket_id):
    response = client.get(f"/api/tickets/{ticket_id}/notes", **auth(owner))
    assert response.status_code == 200
    assert response.json() == []


def test_add_and_list_notes(client, auth, owner, ticket_id):
    added = client.post(
        f"/api/tickets/{ticket_id}/notes",
        {"text": "A restart did not help"},
        format="json",
        **auth(owner),
    )
    assert added.status_code == 201
    note = added.json()
    assert set(note) == {"id", "user", "ticket", "text", "isStaff", "createdAt", "updatedAt"}
    assert note["text"] == "A restart did not help"
    assert note["isStaff"] is False
    assert note["ticket"] == ticket_id
    assert note["user"] == owner["id"]

    second = client.post(
        f"/api/tickets/{ticket_id}/notes", {"text": "Second"}, format="json", **auth(owner)
    ).json()

    listed = client.get(f"/api/tickets/{ticket_id}/notes", **auth(owner))
    assert listed.status_code == 200
    assert [n["id"] for n in listed.json()] == [note["id"], second["id"]]


def test_the_client_cannot_write_a_staff_note(client, auth, owner, ticket_id):
    response = client.post(
        f"/api/tickets/{ticket_id}/notes",
        {"text": "I am staff", "isStaff": True, "is_staff": True},
        format="json",
        **auth(owner),
    )
    assert response.json()["isStaff"] is False


@pytest.mark.parametrize("body", [{}, {"text": ""}, {"text": "   "}])
def test_note_without_text_400(client, auth, owner, ticket_id, body):
    response = client.post(f"/api/tickets/{ticket_id}/notes", body, format="json", **auth(owner))
    assert response.status_code == 400
    assert response.json() == {"message": "Please add some text"}


def test_without_token_401(client, ticket_id):
    response = client.get(f"/api/tickets/{ticket_id}/notes")
    assert response.status_code == 401


def test_another_users_ticket_notes_404_read_and_write(client, auth, make_user, ticket_id):
    intruder = make_user()
    read = client.get(f"/api/tickets/{ticket_id}/notes", **auth(intruder))
    assert read.status_code == 404
    assert read.json() == {"message": "Ticket not found"}

    write = client.post(
        f"/api/tickets/{ticket_id}/notes", {"text": "Intruder"}, format="json", **auth(intruder)
    )
    assert write.status_code == 404
