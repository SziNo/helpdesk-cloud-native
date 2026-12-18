"""JSON answers for errors that happen outside the DRF views."""

from django.http import JsonResponse

from core.exceptions import INTERNAL_ERROR


def not_found(request, exception=None):
    # Same text as the old Express backend: "Not found - <path>"
    return JsonResponse({"message": f"Not found - {request.path}"}, status=404)


def bad_request(request, exception=None):
    # For example DisallowedHost: a Host header that is not in DJANGO_ALLOWED_HOSTS
    return JsonResponse({"message": "Bad request"}, status=400)


def server_error(request):
    return JsonResponse({"message": INTERNAL_ERROR}, status=500)
