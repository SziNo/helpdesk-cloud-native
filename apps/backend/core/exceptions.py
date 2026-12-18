"""Every error the API returns is JSON: {"message": "..."}.

The frontend shows error.response.data.message in a toast. DRF's own format
({"detail": ...} or {"field": ["..."]}) is turned into that single message here.
"""

import logging

from django.conf import settings
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)

INTERNAL_ERROR = "Internal server error"


class InvalidCredentials(exceptions.AuthenticationFailed):
    """Wrong e-mail or password on login: its message is shown as it is."""

    default_detail = "Invalid credentials"


def _messages(detail):
    """All text messages of a DRF error detail (str, list or dict), in order."""
    if isinstance(detail, dict):
        return [m for value in detail.values() for m in _messages(value)]
    if isinstance(detail, list):
        return [m for value in detail for m in _messages(value)]
    return [str(detail)]


def _message_for(exc, response):
    if isinstance(exc, InvalidCredentials):
        return str(exc.detail)
    if isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        # Missing, expired or forged token, or its user is gone / inactive:
        # one message, the reason is not the client's business
        return "Not authorized"
    if isinstance(exc, exceptions.ParseError):
        return "Malformed JSON request body"
    if isinstance(exc, exceptions.ValidationError):
        return " ".join(_messages(exc.detail))
    if isinstance(response.data, dict) and "detail" in response.data:
        return str(response.data["detail"])
    return " ".join(_messages(response.data))


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)

    if response is None:
        # Not an API error: a bug or a database failure. Log it with the stack
        # trace; the client gets a 500 (never 200) without internal details.
        request = context.get("request")
        logger.error(
            "unhandled error",
            exc_info=exc,
            extra={
                "method": getattr(request, "method", None),
                "path": request.get_full_path() if request else None,
            },
        )
        message = str(exc) if settings.DEBUG else INTERNAL_ERROR
        response = Response({"message": message}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        # Django would log the 500 again, without the stack trace
        response._has_been_logged = True
        return response

    response.data = {"message": _message_for(exc, response)}
    return response
