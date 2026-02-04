"""
Views for the Auth API app.

Based on specifications from:
- 04-endpoints-api.md
- 08-mvp-backend.md
"""

import logging
from datetime import timedelta
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny

from .models import RefreshToken, AuditLog, AuditService
from .serializers import (
    RegisterSerializer,
    LoginSerializer,
    RefreshTokenSerializer,
    VerifyEmailSerializer,
    PasswordResetRequestSerializer,
    PasswordResetConfirmSerializer,
    UserProfileSerializer,
    LogoutSerializer
)
from apps.organizations.models import Organization
from utils.jwt_helpers import JWTHelper
from utils.exceptions import APIException

User = get_user_model()
logger = logging.getLogger(__name__)


class RegisterView(APIView):
    """
    POST /v1/auth/register/

    Create a new user account.
    """
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    @transaction.atomic
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Create user
        user = serializer.save()

        # Create organization for user
        org_name = f"{user.first_name}'s Workspace"
        Organization.objects.create(
            owner=user,
            name=org_name
        )

        # Generate email verification token
        verification_token = JWTHelper.generate_email_verification_token(
            user_id=str(user.id),
            email=user.email
        )

        # TODO: Send verification email asynchronously
        # send_verification_email.delay(user.id, verification_token)

        # Log audit
        AuditService.log(
            action=AuditLog.Action.SIGNUP_INITIATED,
            request=request,
            user=user,
            data={'email': user.email}
        )

        logger.info(f'User registered: {user.email}')

        return Response({
            'id': str(user.id),
            'email': user.email,
            'first_name': user.first_name,
            'is_email_verified': user.is_email_verified,
            'created_at': user.date_joined.isoformat(),
            # Include token for development (remove in production)
            '_verification_token': verification_token
        }, status=status.HTTP_201_CREATED)


class VerifyEmailView(APIView):
    """
    POST /v1/auth/verify-email/

    Verify user email address.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        token = serializer.validated_data['token']
        payload = JWTHelper.decode_token(token)

        if not payload:
            raise APIException('TOKEN_EXPIRED')

        if payload.get('action') != 'email_verification':
            raise APIException('TOKEN_INVALID')

        user_id = payload.get('sub')
        email = payload.get('email')

        try:
            user = User.objects.get(id=user_id, email=email)
        except User.DoesNotExist:
            raise APIException('TOKEN_INVALID')

        # Mark email as verified
        user.is_email_verified = True
        user.save()

        # Log audit
        AuditService.log(
            action=AuditLog.Action.EMAIL_VERIFIED,
            request=request,
            user=user
        )

        logger.info(f'Email verified: {user.email}')

        return Response({
            'status': 'verified',
            'email': user.email
        })


class LoginView(APIView):
    """
    POST /v1/auth/login/

    Authenticate user and return JWT tokens.
    """
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email'].lower()
        password = serializer.validated_data['password']

        # Get user
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            # Log failed attempt (no user found)
            AuditService.log(
                action=AuditLog.Action.LOGIN_FAILED,
                request=request,
                status=AuditLog.Status.FAILURE,
                error_message='User not found',
                data={'email': email}
            )
            raise APIException('AUTH_FAILED')

        # Check password (timing-safe comparison)
        if not user.check_password(password):
            AuditService.log(
                action=AuditLog.Action.LOGIN_FAILED,
                request=request,
                user=user,
                status=AuditLog.Status.FAILURE,
                error_message='Invalid password'
            )
            raise APIException('AUTH_FAILED')

        # Check if user is active
        if not user.is_active:
            AuditService.log(
                action=AuditLog.Action.LOGIN_FAILED,
                request=request,
                user=user,
                status=AuditLog.Status.FAILURE,
                error_message='Account inactive'
            )
            raise APIException('AUTH_FAILED')

        # Check if email is verified
        if not user.is_email_verified:
            AuditService.log(
                action=AuditLog.Action.LOGIN_FAILED,
                request=request,
                user=user,
                status=AuditLog.Status.FAILURE,
                error_message='Email not verified'
            )
            raise APIException('EMAIL_NOT_VERIFIED')

        # Get organization
        try:
            org = user.organization
            org_id = str(org.id)
        except:
            org_id = None

        # Get active subscriptions and scopes
        products = []
        scopes = []
        if org_id:
            from apps.billing.models import Subscription
            active_subs = Subscription.objects.filter(
                organization__owner=user,
                is_active=True
            ).select_related('product', 'plan')

            for sub in active_subs:
                products.append(sub.product.code)
                scopes.extend(sub.scopes)

        # Generate access token
        access_token = JWTHelper.generate_access_token(
            user_id=str(user.id),
            org_id=org_id or '',
            email=user.email,
            products=products,
            scopes=scopes
        )

        # Generate refresh token
        refresh_token, token_hash = JWTHelper.generate_refresh_token(
            user_id=str(user.id)
        )

        # Store refresh token hash in database
        RefreshToken.objects.create(
            user=user,
            token_hash=token_hash,
            expires_at=timezone.now() + timedelta(days=30)
        )

        # Update last login
        user.last_login = timezone.now()
        user.save(update_fields=['last_login'])

        # Log audit
        AuditService.log(
            action=AuditLog.Action.LOGIN_SUCCESS,
            request=request,
            user=user
        )

        logger.info(f'User logged in: {user.email}')

        return Response({
            'access_token': access_token,
            'refresh_token': refresh_token,
            'expires_in': 900,  # 15 minutes
            'token_type': 'Bearer',
            'user': {
                'id': str(user.id),
                'email': user.email,
                'first_name': user.first_name
            }
        })


class RefreshTokenView(APIView):
    """
    POST /v1/auth/refresh/

    Refresh access token using refresh token.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RefreshTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        refresh_token = serializer.validated_data['refresh_token']

        # Decode and validate token
        payload = JWTHelper.decode_token(refresh_token)
        if not payload:
            raise APIException('REFRESH_INVALID')

        if payload.get('token_type') != 'refresh':
            raise APIException('REFRESH_INVALID')

        user_id = payload.get('sub')

        # Verify token hash in database
        token_hash = JWTHelper.hash_token(refresh_token)
        try:
            stored_token = RefreshToken.objects.get(
                token_hash=token_hash,
                is_revoked=False,
                expires_at__gt=timezone.now()
            )
        except RefreshToken.DoesNotExist:
            raise APIException('REFRESH_INVALID')

        # Get user
        try:
            user = User.objects.get(id=user_id, is_active=True)
        except User.DoesNotExist:
            raise APIException('REFRESH_INVALID')

        # Get organization and subscriptions
        try:
            org = user.organization
            org_id = str(org.id)
        except:
            org_id = ''

        products = []
        scopes = []
        if org_id:
            from apps.billing.models import Subscription
            active_subs = Subscription.objects.filter(
                organization__owner=user,
                is_active=True
            ).select_related('product', 'plan')

            for sub in active_subs:
                products.append(sub.product.code)
                scopes.extend(sub.scopes)

        # Generate new access token
        access_token = JWTHelper.generate_access_token(
            user_id=str(user.id),
            org_id=org_id,
            email=user.email,
            products=products,
            scopes=scopes
        )

        # Update last_used
        stored_token.last_used = timezone.now()
        stored_token.save(update_fields=['last_used'])

        # Log audit
        AuditService.log(
            action=AuditLog.Action.TOKEN_REFRESHED,
            request=request,
            user=user
        )

        return Response({
            'access_token': access_token,
            'expires_in': 900,
            'token_type': 'Bearer'
        })


class ProfileView(APIView):
    """
    GET /v1/auth/me/

    Get current user profile.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserProfileSerializer(request.user)
        return Response(serializer.data)


class LogoutView(APIView):
    """
    POST /v1/auth/logout/

    Logout and revoke refresh token.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        refresh_token = serializer.validated_data.get('refresh_token')

        if refresh_token:
            # Revoke specific token
            token_hash = JWTHelper.hash_token(refresh_token)
            RefreshToken.objects.filter(
                user=request.user,
                token_hash=token_hash
            ).update(is_revoked=True)
        else:
            # Revoke all tokens for this user
            RefreshToken.objects.filter(
                user=request.user
            ).update(is_revoked=True)

        # Log audit
        AuditService.log(
            action=AuditLog.Action.LOGOUT,
            request=request,
            user=request.user
        )

        return Response({'status': 'logged_out'})


class PasswordResetView(APIView):
    """
    POST /v1/auth/password-reset/

    Request password reset email.
    """
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email'].lower()

        # Always return success (don't reveal if email exists)
        try:
            user = User.objects.get(email=email)

            # Generate reset token
            reset_token = JWTHelper.generate_password_reset_token(
                user_id=str(user.id)
            )

            # TODO: Send reset email asynchronously
            # send_password_reset_email.delay(user.id, reset_token)

            # Log audit
            AuditService.log(
                action=AuditLog.Action.PASSWORD_RESET_REQUESTED,
                request=request,
                user=user
            )

            logger.info(f'Password reset requested: {email}')

        except User.DoesNotExist:
            # Don't reveal if user exists
            pass

        return Response({
            'status': 'reset_email_sent'
        })


class PasswordResetConfirmView(APIView):
    """
    POST /v1/auth/password-reset/confirm/

    Confirm password reset with token and new password.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        token = serializer.validated_data['token']
        new_password = serializer.validated_data['password']

        # Decode and validate token
        payload = JWTHelper.decode_token(token)
        if not payload:
            raise APIException('TOKEN_EXPIRED')

        if payload.get('action') != 'password_reset':
            raise APIException('TOKEN_INVALID')

        user_id = payload.get('sub')

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            raise APIException('TOKEN_INVALID')

        # Update password
        user.set_password(new_password)
        user.save()

        # Revoke all refresh tokens (force re-login)
        RefreshToken.objects.filter(user=user).update(is_revoked=True)

        # Log audit
        AuditService.log(
            action=AuditLog.Action.PASSWORD_RESET_CONFIRMED,
            request=request,
            user=user
        )

        logger.info(f'Password reset confirmed: {user.email}')

        return Response({
            'status': 'password_reset_success'
        })
