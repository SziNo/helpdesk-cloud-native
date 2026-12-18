"""Users: register, login, /me."""

from datetime import timedelta

import pytest
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db


class TestRegister:
    def test_success_201_with_token_and_no_password(self, register):
        response, body = register()
        assert response.status_code == 201
        data = response.json()
        assert set(data) == {"id", "name", "email", "token"}
        assert data["name"] == body["name"]
        assert data["email"] == body["email"]
        assert isinstance(data["token"], str)
        # The stored password is a hash, never the plain text
        assert User.objects.get(id=data["id"]).password != PASSWORD

    def test_duplicate_email_400(self, client, register):
        _, body = register()
        response = client.post("/api/users", body, format="json")
        assert response.status_code == 400
        assert response.json() == {"message": "User already exists"}

    def test_duplicate_email_in_other_case_400(self, client, register):
        _, body = register(email="elek@example.com")
        response = client.post("/api/users", {**body, "email": "Elek@Example.COM"}, format="json")
        assert response.status_code == 400
        assert response.json() == {"message": "User already exists"}

    @pytest.mark.parametrize(
        "body",
        [
            {"email": "a@example.com", "password": PASSWORD},
            {"name": "A", "password": PASSWORD},
            {"name": "A", "email": "a@example.com"},
            {"name": " ", "email": "a@example.com", "password": PASSWORD},
            {},
        ],
    )
    def test_missing_field_400(self, client, body):
        response = client.post("/api/users", body, format="json")
        assert response.status_code == 400
        assert response.json() == {"message": "Please include all fields"}

    def test_request_without_body_400_not_500(self, client):
        response = client.post("/api/users")
        assert response.status_code == 400

    def test_email_is_stored_in_lower_case(self, register):
        response, _ = register(email="  Teszt.Elek@Example.COM ")
        assert response.status_code == 201
        assert response.json()["email"] == "teszt.elek@example.com"

    def test_invalid_email_400(self, register):
        response, _ = register(email="not-an-email")
        assert response.status_code == 400
        assert response.json() == {"message": "Enter a valid email address."}

    @pytest.mark.parametrize(
        ("password", "expected"),
        [
            ("Ab1!", "This password is too short. It must contain at least 8 characters."),
            ("password123", "This password is too common."),
            ("4815162342", "This password is entirely numeric."),
        ],
    )
    def test_django_password_validators_400(self, register, password, expected):
        response, _ = register(password=password)
        assert response.status_code == 400
        assert expected in response.json()["message"]

    def test_password_similar_to_the_email_400(self, register):
        response, _ = register(email="kovacsjanos@example.com", password="kovacsjanos")
        assert response.status_code == 400
        assert "too similar" in response.json()["message"]


class TestLogin:
    def test_correct_password_200_and_token(self, client, make_user):
        user = make_user()
        response = client.post(
            "/api/users/login", {"email": user["email"], "password": PASSWORD}, format="json"
        )
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == user["id"]
        assert data["email"] == user["email"]
        assert isinstance(data["token"], str)

    def test_email_is_case_insensitive(self, client, make_user):
        user = make_user(email="elek@example.com")
        response = client.post(
            "/api/users/login", {"email": " ELEK@example.com", "password": PASSWORD}, format="json"
        )
        assert response.status_code == 200
        assert response.json()["id"] == user["id"]

    def test_wrong_password_401(self, client, make_user):
        user = make_user()
        response = client.post(
            "/api/users/login", {"email": user["email"], "password": "wrong-pass"}, format="json"
        )
        assert response.status_code == 401
        assert response.json() == {"message": "Invalid credentials"}

    def test_unknown_email_401(self, client):
        response = client.post(
            "/api/users/login", {"email": "nobody@example.com", "password": "x"}, format="json"
        )
        assert response.status_code == 401
        assert response.json() == {"message": "Invalid credentials"}

    def test_missing_password_401(self, client, make_user):
        user = make_user()
        response = client.post("/api/users/login", {"email": user["email"]}, format="json")
        assert response.status_code == 401

    def test_inactive_user_401(self, client, make_user):
        user = make_user()
        User.objects.filter(id=user["id"]).update(is_active=False)
        response = client.post(
            "/api/users/login", {"email": user["email"], "password": PASSWORD}, format="json"
        )
        assert response.status_code == 401

    def test_a_stale_token_does_not_block_login(self, client, make_user):
        user = make_user()
        response = client.post(
            "/api/users/login",
            {"email": user["email"], "password": PASSWORD},
            format="json",
            HTTP_AUTHORIZATION="Bearer not.a.token",
        )
        assert response.status_code == 200


class TestMe:
    def test_valid_token_200_and_user_data(self, client, make_user, auth):
        user = make_user()
        response = client.get("/api/users/me", **auth(user))
        assert response.status_code == 200
        assert response.json() == {"id": user["id"], "email": user["email"], "name": user["name"]}

    def test_without_token_401(self, client):
        response = client.get("/api/users/me")
        assert response.status_code == 401
        assert response.json() == {"message": "Not authorized"}
        assert response["WWW-Authenticate"].startswith("Bearer")

    def test_invalid_token_401(self, client):
        response = client.get("/api/users/me", HTTP_AUTHORIZATION="Bearer not.a.valid.token")
        assert response.status_code == 401
        assert response.json() == {"message": "Not authorized"}

    def test_expired_token_401(self, client, make_user):
        user = User.objects.get(id=make_user()["id"])
        token = AccessToken.for_user(user)
        token.set_exp(lifetime=timedelta(seconds=-1))
        response = client.get("/api/users/me", HTTP_AUTHORIZATION=f"Bearer {token}")
        assert response.status_code == 401


def test_the_token_is_valid_for_30_days(make_user):
    token = AccessToken(make_user()["token"])
    assert token["exp"] - token["iat"] == timedelta(days=30).total_seconds()
