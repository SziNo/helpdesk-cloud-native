from django.contrib.auth import authenticate
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import normalize_email
from accounts.serializers import MeSerializer, RegisterSerializer, as_dict, auth_response
from core.exceptions import InvalidCredentials


class PublicView(APIView):
    """No token needed and none is read (a stale token must not block login)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get_authenticate_header(self, request):
        # Without this DRF turns our 401 into 403 on views without authentication
        return 'Bearer realm="api"'


class RegisterView(PublicView):
    """POST /api/users: create a user, answer with a token."""

    def post(self, request):
        serializer = RegisterSerializer(data=as_dict(request.data))
        serializer.is_valid(raise_exception=True)
        try:
            # The exists() check can lose a race with a parallel request: the
            # unique constraint is the real guard
            with transaction.atomic():
                user = serializer.save()
        except IntegrityError as error:
            raise ValidationError("User already exists") from error
        return Response(auth_response(user), status=status.HTTP_201_CREATED)


class LoginView(PublicView):
    """POST /api/users/login"""

    def post(self, request):
        data = as_dict(request.data)
        email = normalize_email(str(data.get("email") or ""))
        password = str(data.get("password") or "")

        # Django's backend checks the password hash and is_active, and spends the
        # same time on an unknown e-mail (no user enumeration by timing)
        user = authenticate(request, username=email, password=password) if password else None
        if user is None:
            raise InvalidCredentials()
        return Response(auth_response(user))


class MeView(APIView):
    """GET /api/users/me (token required)"""

    def get(self, request):
        return Response(MeSerializer(request.user).data)
