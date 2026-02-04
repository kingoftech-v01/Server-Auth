"""
Celery tasks for the Auth API app.

Scheduled tasks:
- cleanup_expired_tokens: Every 6 hours
"""

import logging
from celery import shared_task
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings

logger = logging.getLogger(__name__)


@shared_task
def cleanup_expired_tokens():
    """
    Clean up expired and revoked refresh tokens.

    Runs every 6 hours.
    """
    from .models import RefreshToken

    now = timezone.now()

    # Delete expired tokens
    expired_count = RefreshToken.objects.filter(expires_at__lt=now).delete()[0]

    # Delete revoked tokens older than 7 days
    week_ago = now - timezone.timedelta(days=7)
    revoked_count = RefreshToken.objects.filter(
        is_revoked=True,
        created_at__lt=week_ago
    ).delete()[0]

    logger.info(f'Cleaned up tokens: {expired_count} expired, {revoked_count} revoked')
    return f'Cleaned up {expired_count + revoked_count} tokens'


@shared_task
def send_verification_email(user_id: str, token: str):
    """
    Send email verification email asynchronously.

    Args:
        user_id: User UUID
        token: Email verification JWT token
    """
    from apps.users.models import User

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        logger.error(f'User not found: {user_id}')
        return

    verification_url = f'{settings.FRONTEND_URL}/verify-email?token={token}'

    subject = 'Verify your email address'
    message = f'''Hello {user.first_name},

Please verify your email address by clicking the link below:

{verification_url}

This link will expire in 24 hours.

If you did not create an account, please ignore this email.

Best regards,
The Team
'''

    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False
        )
        logger.info(f'Sent verification email to {user.email}')
    except Exception as e:
        logger.exception(f'Failed to send verification email: {e}')


@shared_task
def send_password_reset_email(user_id: str, token: str):
    """
    Send password reset email asynchronously.

    Args:
        user_id: User UUID
        token: Password reset JWT token
    """
    from apps.users.models import User

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        logger.error(f'User not found: {user_id}')
        return

    reset_url = f'{settings.FRONTEND_URL}/reset-password?token={token}'

    subject = 'Reset your password'
    message = f'''Hello {user.first_name},

You requested to reset your password. Click the link below to set a new password:

{reset_url}

This link will expire in 1 hour.

If you did not request a password reset, please ignore this email.

Best regards,
The Team
'''

    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False
        )
        logger.info(f'Sent password reset email to {user.email}')
    except Exception as e:
        logger.exception(f'Failed to send password reset email: {e}')
