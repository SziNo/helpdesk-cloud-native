"""Tickets: CRUD and ownership."""

import pytest

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(make_user):
    return make_user()


def test_create_201_status_new_owner_is_the_logged_in_user(owner, create_ticket):
    response = create_ticket(owner, product="iPad")
    assert response.status_code == 201
    data = response.json()
    assert set(data) == {"id", "user", "product", "description", "status", "createdAt", "updatedAt"}
    assert data["product"] == "iPad"
    assert data["description"] == "It does not turn on"
    assert data["status"] == "new"
    assert data["user"] == owner["id"]


def test_create_ignores_the_status_of_the_client(owner, create_ticket):
    assert create_ticket(owner, status="closed").json()["status"] == "new"


@pytest.mark.parametrize("body", [{"product": "iPhone"}, {"description": "x"}, {}])
def test_create_with_missing_field_400(client, owner, auth, body):
    response = client.post("/api/tickets", body, format="json", **auth(owner))
    assert response.status_code == 400
    assert response.json() == {"message": "Please add a product and description"}


def test_create_with_invalid_product_400(owner, create_ticket):
    response = create_ticket(owner, product="Nokia 3310")
    assert response.status_code == 400
    assert response.json() == {"message": "Please select a valid product"}


def test_without_token_401(client):
    response = client.get("/api/tickets")
    assert response.status_code == 401
    assert response.json() == {"message": "Not authorized"}


def test_list_only_own_tickets_oldest_first(client, owner, make_user, auth, create_ticket):
    other = make_user()
    create_ticket(owner, product="iPhone")
    create_ticket(owner, product="iMac")
    create_ticket(other, product="iPad")

    response = client.get("/api/tickets", **auth(owner))
    assert response.status_code == 200
    data = response.json()
    assert [t["product"] for t in data] == ["iPhone", "iMac"]
    assert all(t["user"] == owner["id"] for t in data)


def test_get_one_200(client, owner, auth, create_ticket):
    created = create_ticket(owner).json()
    response = client.get(f"/api/tickets/{created['id']}", **auth(owner))
    assert response.status_code == 200
    assert response.json() == created


def test_invalid_id_404(client, owner, auth):
    response = client.get("/api/tickets/abc", **auth(owner))
    assert response.status_code == 404
    assert response.json() == {"message": "Ticket not found"}


def test_update_close_200_and_the_updated_ticket(client, owner, auth, create_ticket):
    created = create_ticket(owner).json()
    response = client.put(
        f"/api/tickets/{created['id']}",
        {"status": "closed", "description": "Solved"},
        format="json",
        **auth(owner),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "closed"
    assert response.json()["description"] == "Solved"


def test_update_with_empty_description_400(client, owner, auth, create_ticket):
    created = create_ticket(owner).json()
    response = client.put(
        f"/api/tickets/{created['id']}", {"description": "  "}, format="json", **auth(owner)
    )
    assert response.status_code == 400
    assert response.json() == {"message": "Please enter a description of the issue"}


def test_delete_200_then_get_404(client, owner, auth, create_ticket):
    created = create_ticket(owner).json()
    deleted = client.delete(f"/api/tickets/{created['id']}", **auth(owner))
    assert deleted.status_code == 200
    assert deleted.json() == {"success": True}

    response = client.get(f"/api/tickets/{created['id']}", **auth(owner))
    assert response.status_code == 404


class TestAnotherUsersTicket:
    """404, not 401 / 403: the answer must not reveal that the ticket exists."""

    @pytest.fixture
    def ticket_id(self, owner, create_ticket):
        return create_ticket(owner).json()["id"]

    @pytest.fixture
    def intruder(self, make_user):
        return make_user()

    def test_get_404(self, client, auth, ticket_id, intruder):
        response = client.get(f"/api/tickets/{ticket_id}", **auth(intruder))
        assert response.status_code == 404
        assert response.json() == {"message": "Ticket not found"}

    def test_put_404_and_the_ticket_does_not_change(self, client, auth, owner, ticket_id, intruder):
        response = client.put(
            f"/api/tickets/{ticket_id}", {"status": "closed"}, format="json", **auth(intruder)
        )
        assert response.status_code == 404

        check = client.get(f"/api/tickets/{ticket_id}", **auth(owner))
        assert check.json()["status"] == "new"

    def test_delete_404_and_the_ticket_stays(self, client, auth, owner, ticket_id, intruder):
        response = client.delete(f"/api/tickets/{ticket_id}", **auth(intruder))
        assert response.status_code == 404

        check = client.get(f"/api/tickets/{ticket_id}", **auth(owner))
        assert check.status_code == 200
