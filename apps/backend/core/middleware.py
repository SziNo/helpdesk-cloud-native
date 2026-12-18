import logging
import time

from django.conf import settings
from django.db import connection
from django.http import JsonResponse

from core.client_ip import get_client_ip

request_logger = logging.getLogger("helpdesk.request")
logger = logging.getLogger(__name__)

HEALTH_PATHS = ("/healthz", "/readyz")


def database_ready():
    """True if PostgreSQL answers a trivial query."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as error:
        logger.warning("readiness check failed", extra={"error": str(error)})
        # Drop the broken connection so the next check starts fresh
        connection.close_if_unusable_or_obsolete()
        return False
    return True


class HealthCheckMiddleware:
    """Answers the Kubernetes probes first in the chain.

    The kubelet calls the pod IP, which is not in ALLOWED_HOSTS: any later
    middleware that reads the host would reject the probe with 400. The
    probes are also frequent, so they are not logged.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == "/healthz":
            # Liveness: the process runs; it never depends on the database
            return JsonResponse({"status": "ok"})
        if request.path == "/readyz":
            if database_ready():
                return JsonResponse({"status": "ready"})
            return JsonResponse({"status": "not ready", "reason": "database"}, status=503)
        return self.get_response(request)


class RequestLogMiddleware:
    """One access log line per request, after the response is ready."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.client_ip = get_client_ip(request, settings.TRUSTED_PROXY_CIDRS)
        start = time.perf_counter()
        response = self.get_response(request)
        request_logger.info(
            "request",
            extra={
                "method": request.method,
                "path": request.get_full_path(),
                "status": response.status_code,
                "durationMs": round((time.perf_counter() - start) * 1000, 1),
                "ip": request.client_ip,
            },
        )
        return response
