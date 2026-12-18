"""Gunicorn settings for the container (production server).

Kubernetes stops a pod with SIGTERM, waits terminationGracePeriodSeconds
(30 s by default), then sends SIGKILL. Gunicorn's answer to SIGTERM is a
graceful shutdown: stop accepting, finish the running requests, exit.
graceful_timeout must stay below those 30 seconds.
"""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8080')}"

# Not computed from the CPU count: inside a container that shows the node's CPUs,
# not the pod's limit. Set WEB_CONCURRENCY to match the pod's CPU request.
workers = int(os.environ.get("WEB_CONCURRENCY", "2"))
# Threads keep a worker usable while a slow client sends or reads a request
worker_class = "gthread"
threads = int(os.environ.get("GUNICORN_THREADS", "4"))

timeout = 30
graceful_timeout = 20
keepalive = 5

# Heartbeat files in memory: /tmp may be slow or read-only in a container
worker_tmp_dir = "/dev/shm"  # noqa: S108 - per-container memory, recommended by gunicorn

# No control socket (gunicornc, gunicorn >= 25.1). Kubernetes manages the pod: scaling is the
# replica count, a reload is a rollout, a stop is SIGTERM. Changing workers at runtime would drift
# from the declared config. Its default path, $HOME/.gunicorn, is not writable for user 10001
# (HOME is /), which logged "Control server error: Permission denied" at every start.
control_socket_disable = True

# Our Django middleware writes the access log (with the real client IP), so
# gunicorn's own access log is off. Gunicorn's messages use the same JSON format.
accesslog = None
logconfig_dict = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "core.logging.JsonFormatter"}},
    "filters": {"below_error": {"()": "core.logging.BelowErrorFilter"}},
    "handlers": {
        "stdout": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "json",
            "filters": ["below_error"],
        },
        "stderr": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stderr",
            "formatter": "json",
            "level": "ERROR",
        },
    },
    # Gunicorn's default root logger points to its own "console" handler: replace it
    "root": {"handlers": ["stdout", "stderr"], "level": "INFO"},
    "loggers": {
        "gunicorn.error": {"handlers": ["stdout", "stderr"], "level": "INFO", "propagate": False},
    },
}
