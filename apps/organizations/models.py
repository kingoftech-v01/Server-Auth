"""
Organization model for the Auth Server.

Based on specifications from:
- 03-modeles-donnees.md
- 08-mvp-backend.md

Table: ORGANIZATION
Responsibility: Container for subscriptions and workspace
"""

import uuid
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _
from django.conf import settings


class Organization(models.Model):
    """
    Organization model - workspace container for subscriptions.

    Fields:
    - id: UUID primary key
    - owner: OneToOne with User (immutable after creation)
    - name: organization name
    - slug: unique URL-safe identifier
    - description: optional description
    - logo_url: optional logo URL
    - is_active: can have active subscriptions
    - created_at, updated_at: timestamps

    Constraints:
    - owner_id is NOT NULL and immutable
    - slug is unique and immutable
    - One Organization per User (1:1 relationship)
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='organization',
        verbose_name=_('owner'),
        help_text=_('The user who owns this organization.')
    )

    name = models.CharField(
        _('name'),
        max_length=100,
        help_text=_('Organization display name.')
    )

    slug = models.SlugField(
        _('slug'),
        max_length=100,
        unique=True,
        db_index=True,
        help_text=_('Unique URL-safe identifier.')
    )

    description = models.TextField(
        _('description'),
        blank=True,
        default='',
        help_text=_('Optional organization description.')
    )

    logo_url = models.URLField(
        _('logo URL'),
        blank=True,
        default='',
        help_text=_('Optional organization logo URL.')
    )

    is_active = models.BooleanField(
        _('active'),
        default=True,
        help_text=_('Designates whether this organization can have active subscriptions.')
    )

    created_at = models.DateTimeField(
        _('created at'),
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        _('updated at'),
        auto_now=True
    )

    class Meta:
        db_table = 'organizations'
        verbose_name = _('organization')
        verbose_name_plural = _('organizations')
        indexes = [
            models.Index(fields=['slug']),
            models.Index(fields=['owner']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        """Auto-generate slug from name if not provided."""
        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1

            # Ensure unique slug
            while Organization.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base_slug}-{counter}'
                counter += 1

            self.slug = slug

        super().save(*args, **kwargs)

    @property
    def active_subscriptions(self):
        """Return active subscriptions for this organization."""
        return self.subscriptions.filter(is_active=True)

    @property
    def subscribed_products(self):
        """Return list of product codes this organization is subscribed to."""
        return list(
            self.active_subscriptions.values_list('product__code', flat=True)
        )
