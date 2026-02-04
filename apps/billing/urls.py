"""
URL configuration for Billing app.

Endpoints:
- GET  /v1/billing/plans/                    - List available plans
- POST /v1/billing/subscribe/                - Create subscription (Stripe checkout)
- GET  /v1/billing/subscriptions/            - List user subscriptions
- GET  /v1/billing/subscriptions/<id>/       - Get subscription details
- POST /v1/billing/subscriptions/<id>/cancel/ - Cancel subscription
- GET  /v1/billing/invoices/                 - List invoices
- POST /v1/billing/webhook/stripe/           - Stripe webhook handler
- POST /v1/billing/billing-portal/           - Stripe billing portal
"""

from django.urls import path
from . import views

app_name = 'billing'

urlpatterns = [
    # Plans
    path('plans/', views.PlansListView.as_view(), name='plans-list'),

    # Subscribe
    path('subscribe/', views.SubscribeView.as_view(), name='subscribe'),

    # Subscriptions
    path('subscriptions/', views.SubscriptionsListView.as_view(), name='subscriptions-list'),
    path('subscriptions/<uuid:subscription_id>/', views.SubscriptionDetailView.as_view(), name='subscription-detail'),
    path('subscriptions/<uuid:subscription_id>/cancel/', views.CancelSubscriptionView.as_view(), name='subscription-cancel'),

    # Invoices
    path('invoices/', views.InvoicesListView.as_view(), name='invoices-list'),

    # Stripe webhook (no auth, uses signature verification)
    path('webhook/stripe/', views.StripeWebhookView.as_view(), name='stripe-webhook'),

    # Billing portal
    path('billing-portal/', views.BillingPortalView.as_view(), name='billing-portal'),
]
