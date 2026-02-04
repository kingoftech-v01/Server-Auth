"""
Views for the Billing app.

Based on specifications from 04-endpoints-api.md.
"""

import stripe
import logging
from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny

from .models import Plan, Subscription, Invoice
from .serializers import (
    PlanListSerializer,
    SubscribeSerializer,
    SubscriptionSerializer,
    InvoiceSerializer
)
from .stripe_handlers import StripeWebhookHandler
from utils.exceptions import APIException

logger = logging.getLogger(__name__)

# Initialize Stripe
stripe.api_key = settings.STRIPE_SECRET_KEY


class PlansListView(APIView):
    """
    GET /v1/billing/plans/

    List all available plans.
    Optionally filter by product_code query parameter.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        plans = Plan.objects.filter(is_active=True).select_related('product')

        # Filter by product code if provided
        product_code = request.query_params.get('product_code')
        if product_code:
            plans = plans.filter(product__code=product_code.upper())

        serializer = PlanListSerializer(plans, many=True)

        return Response({
            'data': serializer.data,
            'pagination': {
                'page': 1,
                'limit': len(serializer.data),
                'total': len(serializer.data)
            }
        })


class SubscribeView(APIView):
    """
    POST /v1/billing/subscribe/

    Create a new subscription and return Stripe Checkout URL.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = SubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        plan_id = serializer.validated_data['plan_id']

        # Get plan
        try:
            plan = Plan.objects.select_related('product').get(
                id=plan_id,
                is_active=True
            )
        except Plan.DoesNotExist:
            raise APIException('PLAN_NOT_FOUND')

        # Get user's organization
        try:
            organization = request.user.organization
        except:
            raise APIException('NOT_FOUND', 'User has no organization')

        # Check if already subscribed to this product
        existing = Subscription.objects.filter(
            organization=organization,
            product=plan.product,
            is_active=True
        ).exists()

        if existing:
            raise APIException('SUBSCRIPTION_EXISTS')

        # Create pending subscription
        subscription = Subscription.objects.create(
            organization=organization,
            product=plan.product,
            plan=plan,
            status=Subscription.Status.PENDING,
            is_active=False
        )

        # Create Stripe Checkout Session
        try:
            checkout_session = stripe.checkout.Session.create(
                payment_method_types=['card'],
                line_items=[{
                    'price_data': {
                        'currency': plan.currency.lower(),
                        'product_data': {
                            'name': f'{plan.product.name} - {plan.name}',
                            'description': plan.description or None,
                        },
                        'unit_amount': int(plan.price * 100),  # Convert to cents
                        'recurring': {
                            'interval': plan.interval,
                            'interval_count': 1
                        }
                    },
                    'quantity': 1
                }],
                mode='subscription',
                success_url=f'{settings.FRONTEND_URL}/billing/success?session_id={{CHECKOUT_SESSION_ID}}',
                cancel_url=f'{settings.FRONTEND_URL}/billing/cancel',
                customer_email=request.user.email,
                client_reference_id=str(subscription.id),
                metadata={
                    'subscription_id': str(subscription.id),
                    'user_id': str(request.user.id),
                    'organization_id': str(organization.id),
                    'plan_id': str(plan.id),
                }
            )

            # Store session ID
            subscription.stripe_session_id = checkout_session.id
            subscription.save()

            logger.info(f'Created checkout session for subscription {subscription.id}')

            return Response({
                'subscription_id': str(subscription.id),
                'checkout_url': checkout_session.url,
                'expires_at': checkout_session.expires_at
            }, status=status.HTTP_201_CREATED)

        except stripe.error.StripeError as e:
            logger.exception(f'Stripe error: {e}')
            subscription.delete()  # Cleanup pending subscription
            raise APIException('STRIPE_ERROR', str(e))


class SubscriptionsListView(APIView):
    """
    GET /v1/billing/subscriptions/

    List all subscriptions for the current user's organization.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            organization = request.user.organization
        except:
            return Response({'data': [], 'pagination': {'page': 1, 'limit': 0, 'total': 0}})

        subscriptions = Subscription.objects.filter(
            organization=organization
        ).select_related('product', 'plan')

        # Filter by status if provided
        status_filter = request.query_params.get('status')
        if status_filter:
            subscriptions = subscriptions.filter(status=status_filter)

        serializer = SubscriptionSerializer(subscriptions, many=True)

        return Response({
            'data': serializer.data,
            'pagination': {
                'page': 1,
                'limit': len(serializer.data),
                'total': len(serializer.data)
            }
        })


class SubscriptionDetailView(APIView):
    """
    GET /v1/billing/subscriptions/<id>/

    Get subscription details.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, subscription_id):
        try:
            organization = request.user.organization
            subscription = Subscription.objects.select_related('product', 'plan').get(
                id=subscription_id,
                organization=organization
            )
        except Subscription.DoesNotExist:
            raise APIException('NOT_FOUND')

        serializer = SubscriptionSerializer(subscription)
        return Response(serializer.data)


class CancelSubscriptionView(APIView):
    """
    POST /v1/billing/subscriptions/<id>/cancel/

    Cancel a subscription at period end.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, subscription_id):
        try:
            organization = request.user.organization
            subscription = Subscription.objects.get(
                id=subscription_id,
                organization=organization
            )
        except Subscription.DoesNotExist:
            raise APIException('NOT_FOUND')

        if not subscription.stripe_subscription_id:
            raise APIException('VALIDATION_ERROR', 'Subscription not linked to Stripe')

        try:
            # Cancel at period end via Stripe
            stripe.Subscription.modify(
                subscription.stripe_subscription_id,
                cancel_at_period_end=True
            )

            # Update local subscription
            from django.utils import timezone
            subscription.status = Subscription.Status.CANCELLED
            subscription.cancelled_at = timezone.now()
            subscription.auto_renew = False
            subscription.save()

            logger.info(f'Subscription {subscription_id} cancelled')

            return Response({
                'id': str(subscription.id),
                'status': subscription.status,
                'cancelled_at': subscription.cancelled_at.isoformat(),
                'current_period_end': subscription.current_period_end.isoformat() if subscription.current_period_end else None
            })

        except stripe.error.StripeError as e:
            logger.exception(f'Stripe error cancelling subscription: {e}')
            raise APIException('STRIPE_ERROR', str(e))


class InvoicesListView(APIView):
    """
    GET /v1/billing/invoices/

    List all invoices for the current user's organization.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            organization = request.user.organization
        except:
            return Response({'data': [], 'pagination': {'page': 1, 'limit': 0, 'total': 0}})

        invoices = Invoice.objects.filter(
            organization=organization
        ).order_by('-created_at')

        serializer = InvoiceSerializer(invoices, many=True)

        return Response({
            'data': serializer.data,
            'pagination': {
                'page': 1,
                'limit': len(serializer.data),
                'total': len(serializer.data)
            }
        })


@method_decorator(csrf_exempt, name='dispatch')
class StripeWebhookView(APIView):
    """
    POST /v1/billing/webhook/stripe/

    Handle Stripe webhook events.
    No authentication required - uses Stripe signature verification.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        payload = request.body
        sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')

        # Verify webhook signature
        try:
            event = stripe.Webhook.construct_event(
                payload,
                sig_header,
                settings.STRIPE_WEBHOOK_SECRET
            )
        except ValueError:
            logger.error('Invalid webhook payload')
            return HttpResponse(status=400)
        except stripe.error.SignatureVerificationError:
            logger.error('Invalid webhook signature')
            return HttpResponse(status=400)

        # Handle the event
        event_type = event['type']
        event_data = event['data']

        logger.info(f'Received Stripe webhook: {event_type}')

        handlers = {
            'customer.subscription.created': StripeWebhookHandler.handle_customer_subscription_created,
            'customer.subscription.updated': StripeWebhookHandler.handle_customer_subscription_updated,
            'customer.subscription.deleted': StripeWebhookHandler.handle_customer_subscription_deleted,
            'invoice.payment_succeeded': StripeWebhookHandler.handle_invoice_payment_succeeded,
            'invoice.payment_failed': StripeWebhookHandler.handle_invoice_payment_failed,
            'checkout.session.completed': StripeWebhookHandler.handle_checkout_session_completed,
        }

        handler = handlers.get(event_type)
        if handler:
            success = handler(event_data)
            if not success:
                logger.error(f'Failed to handle event: {event_type}')
                return HttpResponse(status=500)

        return HttpResponse(status=200)


class BillingPortalView(APIView):
    """
    POST /v1/billing/billing-portal/

    Create a Stripe billing portal session for managing subscriptions.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            organization = request.user.organization
            subscription = Subscription.objects.filter(
                organization=organization,
                is_active=True
            ).first()

            if not subscription or not subscription.stripe_customer_id:
                raise APIException('NOT_FOUND', 'No active subscription found')

            # Create billing portal session
            portal_session = stripe.billing_portal.Session.create(
                customer=subscription.stripe_customer_id,
                return_url=f'{settings.FRONTEND_URL}/billing'
            )

            return Response({
                'url': portal_session.url
            })

        except stripe.error.StripeError as e:
            logger.exception(f'Stripe error creating portal session: {e}')
            raise APIException('STRIPE_ERROR', str(e))
