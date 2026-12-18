"""Error format, unknown paths, malformed JSON and trailing slashes."""

import pytest

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("path", ["/api/nope", "/api/tickets/1/2/3", "/api", "/api/"])
def test_unknown_api_path_json_404(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert response["Content-Type"] == "application/json"
    assert response.json() == {"message": f"Not found - {path}"}


def test_unknown_api_path_is_json_404_also_with_debug(client, settings):
    settings.DEBUG = True
    response = client.get("/api/nope")
    assert response.status_code == 404
    assert response.json() == {"message": "Not found - /api/nope"}


def test_path_outside_api_json_404(client):
    response = client.get("/tickets")
    assert response.status_code == 404
    assert response.json() == {"message": "Not found - /tickets"}


def test_malformed_json_400(client):
    response = client.post("/api/users", data='{"name": ', content_type="application/json")
    assert response.status_code == 400
    assert response.json() == {"message": "Malformed JSON request body"}


def test_json_that_is_not_an_object_400(client):
    response = client.post("/api/users", data="[1, 2]", content_type="application/json")
    assert response.status_code == 400
    assert response.json() == {"message": "Please include all fields"}


def test_wrong_method_405_json(client):
    response = client.delete("/api/users/login")
    assert response.status_code == 405
    assert set(response.json()) == {"message"}


class TestTrailingSlash:
    """/api/x and /api/x/ both work, without a redirect (a redirect would drop a POST body)."""

    @pytest.mark.parametrize("path", ["/api/users", "/api/users/"])
    def test_register(self, client, path, register):
        _, body = register()
        response = client.post(
            path, {**body, "email": f"slash{len(path)}@example.com"}, format="json"
        )
        assert response.status_code == 201

    @pytest.mark.parametrize("path", ["/api/users/login", "/api/users/login/"])
    def test_login(self, client, make_user, path):
        user = make_user()
        response = client.post(
            path, {"email": user["email"], "password": user["password"]}, format="json"
        )
        assert response.status_code == 200

    @pytest.mark.parametrize("suffix", ["", "/"])
    def test_ticket_routes(self, client, make_user, auth, suffix):
        user = make_user()
        created = client.post(
            f"/api/tickets{suffix}",
            {"product": "iMac", "description": "x"},
            format="json",
            **auth(user),
        )
        assert created.status_code == 201
        ticket_id = created.json()["id"]

        for path in (
            f"/api/tickets{suffix}",
            f"/api/tickets/{ticket_id}{suffix}",
            f"/api/tickets/{ticket_id}/notes{suffix}",
            f"/api/users/me{suffix}",
        ):
            assert client.get(path, **auth(user)).status_code == 200, path

        note = client.post(
            f"/api/tickets/{ticket_id}/notes{suffix}", {"text": "x"}, format="json", **auth(user)
        )
        assert note.status_code == 201
