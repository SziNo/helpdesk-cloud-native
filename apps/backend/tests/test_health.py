"""Liveness / readiness endpoints (Kubernetes probes)."""

from unittest import mock

import pytest
from django.db import OperationalError

pytestmark = pytest.mark.django_db


def test_healthz_returns_200(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_returns_200_when_the_database_answers(client):
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_without_database_readyz_is_503_and_healthz_still_200(client):
    with mock.patch(
        "core.middleware.connection.cursor", side_effect=OperationalError("connection refused")
    ):
        ready = client.get("/readyz")
        assert ready.status_code == 503
        assert ready.json() == {"status": "not ready", "reason": "database"}

        health = client.get("/healthz")
        assert health.status_code == 200


def test_probes_work_with_the_pod_ip_as_host(client):
    # The kubelet calls http://<pod ip>:8080/healthz: that host is not in ALLOWED_HOSTS
    for path in ("/healthz", "/readyz"):
        assert client.get(path, HTTP_HOST="10.0.12.34:8080").status_code == 200

    # Every other path still checks the host
    response = client.get("/api/tickets", HTTP_HOST="10.0.12.34:8080")
    assert response.status_code == 400
    assert response.json() == {"message": "Bad request"}
