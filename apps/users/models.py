"""
User model for the Auth Server.

Based on specifications from:
- 03-modeles-donnees.md
- 08-mvp-backend.md

Table: USER
Responsibility: Global unique identity
"""

import uuid
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils.translation import gettext_lazy as _


class UserManager(BaseUserManager):
    """Custom user manager that uses email as the unique identifier."""

    def create_user(self, email, password=None, **extra_fields):
        """Create and save a regular user with the given email and password."""
        if not email:
            raise ValueError(_('The Email field must be set'))

        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        """Create and save a superuser with the given email and password."""
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('is_email_verified', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError(_('Superuser must have is_staff=True.'))
        if extra_fields.get('is_superuser') is not True:
            raise ValueError(_('Superuser must have is_superuser=True.'))

        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    """
    Custom User model using email as the unique identifier.

    Fields:
    - id: UUID primary key
    - email: unique, lowercase
    - first_name, last_name: inherited from AbstractUser
    - is_active: can login (default True)
    - is_email_verified: email confirmed (required for login)
    - date_joined, last_login: timestamps
    - updated_at: last modification timestamp

    Constraints:
    - Email must be unique and lowercase
    - Password is NEVER stored in plaintext (PBKDF2 hash)
    - is_email_verified=TRUE required for login
    """

    # Remove username field, use email instead
    username = None

    # Primary key
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    # Email as unique identifier
    email = models.EmailField(
        _('email address'),
        unique=True,
        db_index=True,
        help_text=_('Required. Must be a valid email address.')
    )

    # Email verification status
    is_email_verified = models.BooleanField(
        _('email verified'),
        default=False,
        help_text=_('Designates whether the user has verified their email address.')
    )

    # Timestamps
    updated_at = models.DateTimeField(
        _('updated at'),
        auto_now=True
    )

    # Use email as the username field
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']

    objects = UserManager()

    class Meta:
        db_table = 'users'
        verbose_name = _('user')
        verbose_name_plural = _('users')
        indexes = [
            models.Index(fields=['email']),
            models.Index(fields=['is_active', 'is_email_verified']),
            models.Index(fields=['date_joined']),
        ]

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        """Ensure email is always lowercase."""
        if self.email:
            self.email = self.email.lower()
        super().save(*args, **kwargs)

    @property
    def full_name(self):
        """Return the user's full name."""
        return f'{self.first_name} {self.last_name}'.strip()

    def can_login(self) -> bool:
        """Check if user can login."""
        return self.is_active and self.is_email_verified
