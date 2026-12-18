"""Client IP behind proxies, JSON logging, request log, the start-up env check, gunicorn."""

import ipaddress
import json
import logging
import os
import runpy
import subprocess
import sys
from pathlib import Path

import pytest
from django.test import RequestFactory
from gunicorn.config import KNOWN_SETTINGS

from config import env
from core.client_ip import get_client_ip
from core.logging import BelowErrorFilter, JsonFormatter

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TRUSTED = [
    ipaddress.ip_network(cidr) for cidr in env.DEFAULT_TRUSTED_PROXY_CIDRS.split(",")
]


class TestClientIp:
    def ip(self, remote, forwarded=None, trusted=DEFAULT_TRUSTED):
        headers = {"REMOTE_ADDR": remote}
        if forwarded is not None:
            headers["HTTP_X_FORWARDED_FOR"] = forwarded
        return get_client_ip(RequestFactory().get("/", **headers), trusted)

    def test_without_proxy_the_peer_address(self):
        assert self.ip("203.0.113.7") == "203.0.113.7"

    def test_behind_a_trusted_proxy_the_forwarded_address(self):
        # client -> gateway (10.0.1.5) -> pod
        assert self.ip("10.0.1.5", "198.51.100.23") == "198.51.100.23"

    def test_through_several_trusted_proxies(self):
        assert self.ip("10.0.1.5", "198.51.100.23, 172.18.0.4") == "198.51.100.23"

    def test_a_faked_header_from_the_client_is_ignored(self):
        # The client sent "X-Forwarded-For: 1.2.3.4"; the trusted gateway appended the real IP
        assert self.ip("10.0.1.5", "1.2.3.4, 198.51.100.23") == "198.51.100.23"

    def test_an_untrusted_peer_cannot_set_the_ip(self):
        assert self.ip("203.0.113.7", "1.2.3.4") == "203.0.113.7"

    def test_garbage_in_the_header_stops_the_walk(self):
        assert self.ip("10.0.1.5", "1.2.3.4, not-an-ip") == "not-an-ip"

    def test_custom_trusted_cidrs(self):
        only_gateway = [ipaddress.ip_network("10.0.1.0/24")]
        assert self.ip("10.0.1.5", "10.9.9.9", trusted=only_gateway) == "10.9.9.9"
        assert self.ip("10.0.2.5", "198.51.100.23", trusted=only_gateway) == "10.0.2.5"


class TestJsonLogging:
    def record(self, level=logging.INFO, **extra):
        record = logging.LogRecord(
            "helpdesk.test", level, __file__, 1, "hello %s", ("world",), None
        )
        record.__dict__.update(extra)
        return record

    def test_one_json_object_per_line_with_extra_fields(self):
        line = JsonFormatter().format(self.record(status=200, path="/api/x"))
        assert "\n" not in line
        data = json.loads(line)
        assert data["level"] == "info"
        assert data["message"] == "hello world"
        assert data["status"] == 200
        assert data["path"] == "/api/x"
        assert data["time"].endswith("+00:00")

    def test_stack_trace_on_errors(self):
        try:
            raise ValueError("bad")
        except ValueError:
            record = self.record(level=logging.ERROR)
            record.exc_info = sys.exc_info()
        data = json.loads(JsonFormatter().format(record))
        assert "ValueError: bad" in data["stack"]

    def test_errors_do_not_go_to_stdout(self):
        assert BelowErrorFilter().filter(self.record(level=logging.WARNING))
        assert not BelowErrorFilter().filter(self.record(level=logging.ERROR))


@pytest.mark.django_db
class TestRequestLog:
    def test_one_line_per_request_with_the_fields(self, client, caplog):
        caplog.set_level(logging.INFO, logger="helpdesk.request")
        client.get("/api/nope?x=1", REMOTE_ADDR="10.0.1.5", HTTP_X_FORWARDED_FOR="198.51.100.23")

        records = [r for r in caplog.records if r.name == "helpdesk.request"]
        assert len(records) == 1
        record = records[0]
        assert record.method == "GET"
        assert record.path == "/api/nope?x=1"
        assert record.status == 404
        assert record.ip == "198.51.100.23"
        assert isinstance(record.durationMs, float)

    def test_health_endpoints_are_not_logged(self, client, caplog):
        caplog.set_level(logging.INFO, logger="helpdesk.request")
        client.get("/healthz")
        client.get("/readyz")
        assert not [r for r in caplog.records if r.name == "helpdesk.request"]


class TestStartupEnvCheck:
    def run_settings_import(self, **overrides):
        environ = {
            key: value
            for key, value in os.environ.items()
            if key not in env.REQUIRED and key != "DJANGO_SETTINGS_MODULE"
        }
        environ.update(overrides)
        return subprocess.run(
            [sys.executable, "-c", "import config.settings"],
            cwd=BACKEND_DIR,
            env=environ,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    def test_missing_variables_exit_1_with_a_clear_message(self):
        result = self.run_settings_import(DB_HOST="localhost", DB_PORT="5432")
        assert result.returncode == 1
        assert "missing required environment variable(s)" in result.stderr
        for name in (
            "DJANGO_SECRET_KEY",
            "DB_NAME",
            "DB_USER",
            "DB_PASSWORD",
            "DJANGO_ALLOWED_HOSTS",
        ):
            assert name in result.stderr
        assert "DB_HOST" not in result.stderr

    def test_all_variables_set_imports_fine(self):
        result = self.run_settings_import(
            DJANGO_SECRET_KEY="x",
            DB_HOST="localhost",
            DB_PORT="5432",
            DB_NAME="helpdesk",
            DB_USER="helpdesk",
            DB_PASSWORD="x",
            DJANGO_ALLOWED_HOSTS="localhost",
        )
        assert result.returncode == 0, result.stderr

    def test_invalid_trusted_proxy_cidrs_exit_1(self):
        result = self.run_settings_import(
            DJANGO_SECRET_KEY="x",
            DB_HOST="localhost",
            DB_PORT="5432",
            DB_NAME="helpdesk",
            DB_USER="helpdesk",
            DB_PASSWORD="x",
            DJANGO_ALLOWED_HOSTS="localhost",
            TRUSTED_PROXY_CIDRS="10.0.0.0/8,banana",
        )
        assert result.returncode == 1
        assert "invalid TRUSTED_PROXY_CIDRS" in result.stderr


class TestGunicornConfig:
    def test_control_socket_is_disabled(self):
        # Gunicorn silently ignores unknown names in the config file: check the name too
        assert "control_socket_disable" in {setting.name for setting in KNOWN_SETTINGS}
        settings = runpy.run_path(str(BACKEND_DIR / "gunicorn.conf.py"))
        assert settings["control_socket_disable"] is True
