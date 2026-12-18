"""Read the configuration from environment variables.

The settings module calls these helpers at import time. A missing required
variable stops the process with a clear message and exit code 1, so on
Kubernetes the reason is the first line of the pod log (CrashLoopBackOff).
"""

import ipaddress
import os
import sys

REQUIRED = (
    "DJANGO_SECRET_KEY",
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
    "DJANGO_ALLOWED_HOSTS",
)

# Private and local ranges: the load balancer, the gateway and the docker network.
# A public address is never trusted by default, so a client cannot fake its IP.
DEFAULT_TRUSTED_PROXY_CIDRS = (
    "127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,169.254.0.0/16,::1/128,fc00::/7,fe80::/10"
)


def check_required(names=REQUIRED, environ=os.environ):
    """Exit with a readable error if a required variable is missing or empty."""
    missing = [name for name in names if not environ.get(name, "").strip()]
    if missing:
        # print, not logging: logging is not configured yet at this point
        print(
            f"ERROR: missing required environment variable(s): {', '.join(missing)}. "
            "For local development copy .env.example to .env and fill it in; "
            "on Kubernetes a ConfigMap / Secret sets them.",
            file=sys.stderr,
        )
        sys.exit(1)


def get_bool(name, default=False):
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def get_list(name, default=""):
    """Comma-separated list; empty items are dropped."""
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


def get_networks(name, default):
    """Comma-separated CIDR list -> ip_network objects (exits on a typo)."""
    raw = os.environ.get(name, "").strip() or default
    items = [item.strip() for item in raw.split(",") if item.strip()]
    try:
        return [ipaddress.ip_network(item, strict=False) for item in items]
    except ValueError as error:
        print(f"ERROR: invalid {name}: {error}", file=sys.stderr)
        sys.exit(1)
