"""
Authentication models for the Auth Server.

Based on specifications from:
- 03-modeles-donnees.md
- 08-mvp-backend.md

Tables: REFRESH_TOKEN, AUDIT_LOG
"""

import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings


class RefreshToken(models.Model):
    """
    RefreshToken model - stores revocable refresh tokens.

    Fields:
    - id: UUID primary key
    - user: FK to User
    - token_hash: SHA256 hash of the token (NEVER store plaintext)
    - expires_at: expiration timestamp
    - is_revoked: whether token has been revoked
    - created_at: when token was created
    - last_used: when token was last used for refresh

    Constraints:
    - token_hash is UNIQUE
    - Only one active token per user (optional, for security)
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='refresh_tokens',
        verbose_name=_('user')
    )

    token_hash = models.CharField(
        _('token hash'),
        max_length=64,  # SHA256 hex = 64 chars
        unique=True,
        db_index=True,
        help_text=_('SHA256 hash of the refresh token. Never store plaintext!')
    )

    expires_at = models.DateTimeField(
        _('expires at'),
        db_index=True
    )

    is_revoked = models.BooleanField(
        _('revoked'),
        default=False,
        help_text=_('Whether this token has been explicitly revoked.')
    )

    created_at = models.DateTimeField(
        _('created at'),
        auto_now_add=True
    )

    last_used = models.DateTimeField(
        _('last used'),
        null=True,
        blank=True
    )

    class Meta:
        db_table = 'refresh_tokens'
        verbose_name = _('refresh token')
        verbose_name_plural = _('refresh tokens')
        indexes = [
            models.Index(fields=['user', 'expires_at']),
            models.Index(fields=['token_hash']),
        ]

    def __str__(self):
        return f'RefreshToken for {self.user.email} (revoked: {self.is_revoked})'

    @property
    def is_valid(self):
        """Check if token is valid (not revoked and not expired)."""
        from django.utils import timezone
        return not self.is_revoked and self.expires_at > timezone.now()


class AuditLog(models.Model):
    """
    AuditLog model - immutable audit trail of sensitive actions.

    Fields:
    - id: UUID primary key
    - user: FK to User (nullable for anonymous actions)
    - action: type of action performed
    - ip_address: client IP address
    - user_agent: client user agent string
    - status: success or failure
    - error_message: error details if failed
    - data: additional JSON context
    - created_at: timestamp

    Constraints:
    - IMMUTABLE - no updates or deletes allowed
    - Never store passwords or tokens in data field
    """

    class Action(models.TextChoices):
        # Authentication actions
        SIGNUP_INITIATED = 'signup_initiated', _('Signup Initiated')
        EMAIL_VERIFIED = 'email_verified', _('Email Verified')
        LOGIN_SUCCESS = 'login_success', _('Login Success')
        LOGIN_FAILED = 'login_failed', _('Login Failed')
        LOGOUT = 'logout', _('Logout')
        TOKEN_REFRESHED = 'token_refreshed', _('Token Refreshed')
        TOKEN_REVOKED = 'token_revoked', _('Token Revoked')

        # Password actions
        PASSWORD_RESET_REQUESTED = 'password_reset_requested', _('Password Reset Requested')
        PASSWORD_RESET_CONFIRMED = 'password_reset_confirmed', _('Password Reset Confirmed')
        PASSWORD_CHANGED = 'password_changed', _('Password Changed')

        # Subscription actions
        SUBSCRIPTION_CREATED = 'subscription_created', _('Subscription Created')
        SUBSCRIPTION_UPDATED = 'subscription_updated', _('Subscription Updated')
        SUBSCRIPTION_CANCELLED = 'subscription_cancelled', _('Subscription Cancelled')

        # Account actions
        ACCOUNT_UPDATED = 'account_updated', _('Account Updated')
        ACCOUNT_DELETED = 'account_deleted', _('Account Deleted')

    class Status(models.TextChoices):
        SUCCESS = 'success', _('Success')
        FAILURE = 'failure', _('Failure')

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
        verbose_name=_('user')
    )

    action = models.CharField(
        _('action'),
        max_length=50,
        choices=Action.choices,
        db_index=True
    )

    ip_address = models.GenericIPAddressField(
        _('IP address'),
        null=True,
        blank=True
    )

    user_agent = models.TextField(
        _('user agent'),
        blank=True,
        default=''
    )

    status = models.CharField(
        _('status'),
        max_length=10,
        choices=Status.choices,
        default=Status.SUCCESS
    )

    error_message = models.TextField(
        _('error message'),
        blank=True,
        default=''
    )

    data = models.JSONField(
        _('data'),
        null=True,
        blank=True,
        help_text=_('Additional context. Never store passwords or tokens!')
    )

    created_at = models.DateTimeField(
        _('created at'),
        auto_now_add=True,
        db_index=True
    )

    class Meta:
        db_table = 'audit_logs'
        verbose_name = _('audit log')
        verbose_name_plural = _('audit logs')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['action', 'created_at']),
            models.Index(fields=['ip_address', 'created_at']),
        ]

    def __str__(self):
        user_email = self.user.email if self.user else 'anonymous'
        return f'{self.action} by {user_email} at {self.created_at}'

    def save(self, *args, **kwargs):
        """Only allow creation, not updates."""
        if self.pk and AuditLog.objects.filter(pk=self.pk).exists():
            # Don't allow updates to existing records
            return
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        """Don't allow deletion of audit logs."""
        pass


class AuditService:
    """Service class for creating audit logs."""

    @staticmethod
    def log(
        action: str,
        request=None,
        user=None,
        status: str = AuditLog.Status.SUCCESS,
        error_message: str = '',
        data: dict = None
    ):
        """
        Create an audit log entry.

        Args:
            action: AuditLog.Action value
            request: Django request object (for IP and user agent)
            user: User instance
            status: AuditLog.Status value
            error_message: Error details if status is failure
            data: Additional context (never include passwords/tokens!)
        """
        ip_address = None
        user_agent = ''

        if request:
            # Get IP address
            x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
            if x_forwarded_for:
                ip_address = x_forwarded_for.split(',')[0].strip()
            else:
                ip_address = request.META.get('REMOTE_ADDR')

            # Get user agent
            user_agent = request.META.get('HTTP_USER_AGENT', '')[:500]

        AuditLog.objects.create(
            user=user,
            action=action,
            ip_address=ip_address,
            user_agent=user_agent,
            status=status,
            error_message=error_message,
            data=data
        )
