"""
Serializers for the Auth API app.

Based on specifications from 04-endpoints-api.md.
"""

from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from utils.validators import validate_password_strength

User = get_user_model()


class RegisterSerializer(serializers.Serializer):
    """
    Serializer for user registration.

    Validates:
    - email: valid format, unique
    - password: >= 12 chars, 1 uppercase, 1 digit, 1 special
    - first_name, last_name: <= 50 chars
    """
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, min_length=12)
    first_name = serializers.CharField(max_length=50)
    last_name = serializers.CharField(max_length=50)

    def validate_email(self, value):
        """Ensure email is unique (case-insensitive)."""
        email = value.lower()
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError('Email already registered')
        return email

    def validate_password(self, value):
        """Validate password strength."""
        validate_password_strength(value)
        return value

    def create(self, validated_data):
        """Create user with hashed password."""
        user = User.objects.create_user(
            email=validated_data['email'],
            password=validated_data['password'],
            first_name=validated_data['first_name'],
            last_name=validated_data['last_name'],
            is_active=True,
            is_email_verified=False
        )
        return user


class LoginSerializer(serializers.Serializer):
    """Serializer for user login."""
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)


class RefreshTokenSerializer(serializers.Serializer):
    """Serializer for token refresh."""
    refresh_token = serializers.CharField()


class VerifyEmailSerializer(serializers.Serializer):
    """Serializer for email verification."""
    token = serializers.CharField()


class PasswordResetRequestSerializer(serializers.Serializer):
    """Serializer for password reset request."""
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    """Serializer for password reset confirmation."""
    token = serializers.CharField()
    password = serializers.CharField(write_only=True, min_length=12)

    def validate_password(self, value):
        """Validate password strength."""
        validate_password_strength(value)
        return value


class UserSerializer(serializers.ModelSerializer):
    """Serializer for User model (output)."""

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name',
            'is_email_verified', 'is_active',
            'date_joined', 'last_login'
        ]
        read_only_fields = ['id', 'email', 'date_joined', 'last_login']


class UserProfileSerializer(serializers.ModelSerializer):
    """Serializer for user profile with organization."""

    organization = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name',
            'is_email_verified', 'is_active',
            'date_joined', 'organization'
        ]
        read_only_fields = ['id', 'email', 'date_joined']

    def get_organization(self, obj):
        try:
            org = obj.organization
            return {
                'id': str(org.id),
                'name': org.name,
                'slug': org.slug
            }
        except:
            return None


class TokenIntrospectSerializer(serializers.Serializer):
    """Serializer for token introspection request."""
    token = serializers.CharField()


class LogoutSerializer(serializers.Serializer):
    """Serializer for logout request."""
    refresh_token = serializers.CharField(required=False)
