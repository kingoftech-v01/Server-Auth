"""
Billing models for the Auth Server.

Based on specifications from:
- 03-modeles-donnees.md
- 08-mvp-backend.md

Tables: PRODUCT, PLAN, SUBSCRIPTION, INVOICE, STRIPE_CUSTOMER
"""

import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings


class Product(models.Model):
    """
    Product model - represents a SaaS product (e.g., SAAS1, SAAS2).

    Fields:
    - id: UUID primary key
    - code: unique identifier (e.g., "SAAS1", "ANALYTICS")
    - name: display name
    - description: what the product does
    - logo_url: optional logo
    - is_active: can subscribe to this product
    - created_at, updated_at: timestamps

    Constraints:
    - code is UNIQUE and IMMUTABLE
    - code format: alphanumeric uppercase + underscores (^[A-Z0-9_]+$)
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    code = models.CharField(
        _('code'),
        max_length=50,
        unique=True,
        db_index=True,
        help_text=_('Unique product code (e.g., SAAS1, ANALYTICS).')
    )

    name = models.CharField(
        _('name'),
        max_length=100,
        help_text=_('Product display name.')
    )

    description = models.TextField(
        _('description'),
        blank=True,
        default='',
        help_text=_('What this product does.')
    )

    logo_url = models.URLField(
        _('logo URL'),
        blank=True,
        default='',
        help_text=_('Optional product logo URL.')
    )

    is_active = models.BooleanField(
        _('active'),
        default=True,
        help_text=_('Can users subscribe to this product?')
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products'
        verbose_name = _('product')
        verbose_name_plural = _('products')
        indexes = [
            models.Index(fields=['code']),
            models.Index(fields=['is_active']),
        ]

    def __str__(self):
        return f'{self.code} - {self.name}'


class Plan(models.Model):
    """
    Plan model - pricing tier for a Product.

    Fields:
    - id: UUID primary key
    - product: FK to Product
    - code: plan code (e.g., "BASIC", "PRO", "ENTERPRISE")
    - name: display name
    - description: what's included
    - price: decimal price
    - currency: ISO currency code (default USD)
    - interval: billing interval (month/year)
    - features: JSON array of features
    - stripe_price_id: Stripe Price ID
    - is_active: can subscribe to this plan
    - created_at, updated_at: timestamps

    Constraints:
    - (product_id, code) is UNIQUE
    - price >= 0
    - interval in ("month", "year")
    - stripe_price_id is UNIQUE if set
    """

    class Interval(models.TextChoices):
        MONTH = 'month', _('Month')
        YEAR = 'year', _('Year')

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='plans',
        verbose_name=_('product')
    )

    code = models.CharField(
        _('code'),
        max_length=50,
        help_text=_('Plan code (e.g., BASIC, PRO, ENTERPRISE).')
    )

    name = models.CharField(
        _('name'),
        max_length=100,
        help_text=_('Plan display name.')
    )

    description = models.TextField(
        _('description'),
        blank=True,
        default='',
        help_text=_("What's included in this plan.")
    )

    price = models.DecimalField(
        _('price'),
        max_digits=10,
        decimal_places=2,
        help_text=_('Plan price.')
    )

    currency = models.CharField(
        _('currency'),
        max_length=3,
        default='USD',
        help_text=_('ISO currency code.')
    )

    interval = models.CharField(
        _('interval'),
        max_length=10,
        choices=Interval.choices,
        default=Interval.MONTH,
        help_text=_('Billing interval.')
    )

    features = models.JSONField(
        _('features'),
        default=list,
        help_text=_('List of features included in this plan.')
    )

    stripe_price_id = models.CharField(
        _('Stripe Price ID'),
        max_length=255,
        blank=True,
        default='',
        unique=True,
        null=True,
        help_text=_('Stripe Price ID for this plan.')
    )

    is_active = models.BooleanField(
        _('active'),
        default=True,
        help_text=_('Can users subscribe to this plan?')
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'plans'
        verbose_name = _('plan')
        verbose_name_plural = _('plans')
        unique_together = [['product', 'code']]
        indexes = [
            models.Index(fields=['product', 'code']),
            models.Index(fields=['is_active', 'product']),
        ]

    def __str__(self):
        return f'{self.product.code} - {self.code} ({self.price} {self.currency}/{self.interval})'

    @property
    def scopes(self):
        """Return scopes for this plan based on plan code."""
        product_code = self.product.code.lower()

        if self.code.upper() == 'BASIC':
            return [f'{product_code}:read']
        elif self.code.upper() == 'PRO':
            return [f'{product_code}:read', f'{product_code}:write']
        elif self.code.upper() == 'ENTERPRISE':
            return [f'{product_code}:read', f'{product_code}:write', f'{product_code}:admin']
        else:
            return [f'{product_code}:read']


class Subscription(models.Model):
    """
    Subscription model - links Organization to Product + Plan.

    Fields:
    - id: UUID primary key
    - organization: FK to Organization
    - product: FK to Product
    - plan: FK to Plan
    - status: subscription status
    - is_active: currently usable
    - stripe_subscription_id: Stripe Subscription ID
    - stripe_customer_id: Stripe Customer ID
    - stripe_session_id: Stripe Checkout Session ID
    - current_period_start, current_period_end: billing period
    - started_at: when subscription started
    - cancelled_at: when subscription was cancelled
    - auto_renew: automatic renewal
    - created_at, updated_at: timestamps

    Constraints:
    - (organization_id, product_id) is UNIQUE
    - stripe_subscription_id is UNIQUE if set
    - is_active = FALSE until Stripe webhook confirms
    """

    class Status(models.TextChoices):
        PENDING = 'pending', _('Pending')
        ACTIVE = 'active', _('Active')
        PAST_DUE = 'past_due', _('Past Due')
        CANCELLED = 'cancelled', _('Cancelled')
        EXPIRED = 'expired', _('Expired')

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    organization = models.ForeignKey(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='subscriptions',
        verbose_name=_('organization')
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='subscriptions',
        verbose_name=_('product')
    )

    plan = models.ForeignKey(
        Plan,
        on_delete=models.PROTECT,
        related_name='subscriptions',
        verbose_name=_('plan')
    )

    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )

    is_active = models.BooleanField(
        _('active'),
        default=False,
        help_text=_('Currently usable subscription.')
    )

    # Stripe fields
    stripe_subscription_id = models.CharField(
        _('Stripe Subscription ID'),
        max_length=255,
        blank=True,
        default='',
        unique=True,
        null=True
    )

    stripe_customer_id = models.CharField(
        _('Stripe Customer ID'),
        max_length=255,
        blank=True,
        default=''
    )

    stripe_session_id = models.CharField(
        _('Stripe Session ID'),
        max_length=255,
        blank=True,
        default=''
    )

    # Billing period
    current_period_start = models.DateTimeField(
        _('current period start'),
        null=True,
        blank=True
    )

    current_period_end = models.DateTimeField(
        _('current period end'),
        null=True,
        blank=True
    )

    # Lifecycle timestamps
    started_at = models.DateTimeField(
        _('started at'),
        null=True,
        blank=True
    )

    cancelled_at = models.DateTimeField(
        _('cancelled at'),
        null=True,
        blank=True
    )

    auto_renew = models.BooleanField(
        _('auto renew'),
        default=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'subscriptions'
        verbose_name = _('subscription')
        verbose_name_plural = _('subscriptions')
        unique_together = [['organization', 'product']]
        indexes = [
            models.Index(fields=['organization', 'product']),
            models.Index(fields=['status', 'current_period_end']),
            models.Index(fields=['organization', 'is_active']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f'{self.organization.name} - {self.product.code} ({self.status})'

    @property
    def scopes(self):
        """Return scopes for this subscription."""
        return self.plan.scopes


class Invoice(models.Model):
    """
    Invoice model - billing history from Stripe.

    Fields:
    - id: UUID primary key
    - organization: FK to Organization
    - subscription: FK to Subscription (nullable)
    - stripe_invoice_id: Stripe Invoice ID
    - stripe_pdf_url: link to PDF
    - amount: billed amount
    - currency: ISO currency code
    - status: invoice status (paid, open, draft)
    - period_start, period_end: billing period
    - paid_at: when paid
    - created_at, updated_at: timestamps
    """

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        OPEN = 'open', _('Open')
        PAID = 'paid', _('Paid')
        UNCOLLECTIBLE = 'uncollectible', _('Uncollectible')
        VOID = 'void', _('Void')

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    organization = models.ForeignKey(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='invoices',
        verbose_name=_('organization')
    )

    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='invoices',
        verbose_name=_('subscription')
    )

    stripe_invoice_id = models.CharField(
        _('Stripe Invoice ID'),
        max_length=255,
        unique=True
    )

    stripe_pdf_url = models.URLField(
        _('PDF URL'),
        blank=True,
        default=''
    )

    amount = models.DecimalField(
        _('amount'),
        max_digits=10,
        decimal_places=2
    )

    currency = models.CharField(
        _('currency'),
        max_length=3,
        default='USD'
    )

    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT
    )

    period_start = models.DateTimeField(
        _('period start'),
        null=True,
        blank=True
    )

    period_end = models.DateTimeField(
        _('period end'),
        null=True,
        blank=True
    )

    paid_at = models.DateTimeField(
        _('paid at'),
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'invoices'
        verbose_name = _('invoice')
        verbose_name_plural = _('invoices')
        indexes = [
            models.Index(fields=['organization', 'created_at']),
        ]
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.stripe_invoice_id} - {self.amount} {self.currency}'


class StripeCustomer(models.Model):
    """
    StripeCustomer model - links User to Stripe customer.

    Fields:
    - id: UUID primary key
    - user: OneToOne with User
    - stripe_customer_id: Stripe Customer ID
    - created_at, updated_at: timestamps
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='stripe_customer',
        verbose_name=_('user')
    )

    stripe_customer_id = models.CharField(
        _('Stripe Customer ID'),
        max_length=255,
        unique=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'stripe_customers'
        verbose_name = _('stripe customer')
        verbose_name_plural = _('stripe customers')

    def __str__(self):
        return f'{self.user.email} - {self.stripe_customer_id}'
