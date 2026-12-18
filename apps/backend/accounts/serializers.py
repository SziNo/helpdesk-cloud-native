from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from rest_framework import serializers
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User, normalize_email


def as_dict(data):
    """request.data can be a list or a string for a strange body; treat it as empty."""
    return data if hasattr(data, "get") else {}


def auth_response(user):
    """Register and login answer with the same shape, like the old API."""
    return {
        "id": str(user.id),
        "name": user.name,
        "email": user.email,
        "token": str(AccessToken.for_user(user)),
    }


class RegisterSerializer(serializers.Serializer):
    # The checks run in validate() so the messages match the old API exactly
    name = serializers.CharField(required=False, allow_blank=True, trim_whitespace=True)
    email = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False)

    def validate(self, attrs):
        name = attrs.get("name", "")
        email = normalize_email(attrs.get("email"))
        password = attrs.get("password", "")

        if not name or not email or not password:
            raise serializers.ValidationError("Please include all fields")

        try:
            validate_email(email)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error

        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError("User already exists")

        # Django's password validators; the unsaved user lets the similarity
        # check compare the password with the name and the e-mail
        try:
            password_validation.validate_password(password, user=User(email=email, name=name))
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error

        return {"name": name, "email": email, "password": password}

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class MeSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "name"]
