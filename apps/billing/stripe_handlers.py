"""
Stripe webhook event handlers.

Based on specifications from:
- 02-logique_metier.md
- 04-endpoints-api.md
"""

import logging
from datetime import datetime
from django.utils import timezone
from .models import Subscription, Invoice, StripeCustomer

logger = logging.getLogger(__name__)


class StripeWebhookHandler:
    """Handler for Stripe webhook events."""

    @staticmethod
    def handle_customer_subscription_created(event_data: dict) -> bool:
        """
        Handle customer.subscription.created event.

        Updates subscription status to active and stores Stripe IDs.
        """
        try:
            subscription_data = event_data['object']
            metadata = subscription_data.get('metadata', {})

            # Find subscription by ID from metadata
            subscription_id = metadata.get('subscription_id')
            if not subscription_id:
                logger.error('No subscription_id in metadata')
                return False

            subscription = Subscription.objects.get(id=subscription_id)

            # Update subscription with Stripe data
            subscription.stripe_subscription_id = subscription_data['id']
            subscription.stripe_customer_id = subscription_data['customer']
            subscription.status = Subscription.Status.ACTIVE
            subscription.is_active = True
            subscription.started_at = timezone.now()

            # Set billing period
            current_period_start = subscription_data.get('current_period_start')
            current_period_end = subscription_data.get('current_period_end')

            if current_period_start:
                subscription.current_period_start = datetime.fromtimestamp(
                    current_period_start, tz=timezone.utc
                )
            if current_period_end:
                subscription.current_period_end = datetime.fromtimestamp(
                    current_period_end, tz=timezone.utc
                )

            subscription.save()

            logger.info(f'Subscription {subscription_id} activated via webhook')
            return True

        except Subscription.DoesNotExist:
            logger.error(f'Subscription not found: {subscription_id}')
            return False
        except Exception as e:
            logger.exception(f'Error handling subscription.created: {e}')
            return False

    @staticmethod
    def handle_customer_subscription_updated(event_data: dict) -> bool:
        """
        Handle customer.subscription.updated event.

        Updates subscription status and billing period.
        """
        try:
            subscription_data = event_data['object']
            stripe_subscription_id = subscription_data['id']

            subscription = Subscription.objects.get(
                stripe_subscription_id=stripe_subscription_id
            )

            # Map Stripe status to our status
            stripe_status = subscription_data.get('status')
            status_map = {
                'active': Subscription.Status.ACTIVE,
                'past_due': Subscription.Status.PAST_DUE,
                'canceled': Subscription.Status.CANCELLED,
                'unpaid': Subscription.Status.PAST_DUE,
            }

            new_status = status_map.get(stripe_status, subscription.status)
            subscription.status = new_status
            subscription.is_active = (new_status == Subscription.Status.ACTIVE)

            # Update billing period
            current_period_start = subscription_data.get('current_period_start')
            current_period_end = subscription_data.get('current_period_end')

            if current_period_start:
                subscription.current_period_start = datetime.fromtimestamp(
                    current_period_start, tz=timezone.utc
                )
            if current_period_end:
                subscription.current_period_end = datetime.fromtimestamp(
                    current_period_end, tz=timezone.utc
                )

            # Check if cancelled
            if subscription_data.get('cancel_at_period_end'):
                subscription.auto_renew = False

            subscription.save()

            logger.info(f'Subscription {stripe_subscription_id} updated: {new_status}')
            return True

        except Subscription.DoesNotExist:
            logger.error(f'Subscription not found: {stripe_subscription_id}')
            return False
        except Exception as e:
            logger.exception(f'Error handling subscription.updated: {e}')
            return False

    @staticmethod
    def handle_customer_subscription_deleted(event_data: dict) -> bool:
        """
        Handle customer.subscription.deleted event.

        Marks subscription as cancelled/expired.
        """
        try:
            subscription_data = event_data['object']
            stripe_subscription_id = subscription_data['id']

            subscription = Subscription.objects.get(
                stripe_subscription_id=stripe_subscription_id
            )

            subscription.status = Subscription.Status.CANCELLED
            subscription.is_active = False
            subscription.cancelled_at = timezone.now()
            subscription.save()

            logger.info(f'Subscription {stripe_subscription_id} cancelled')
            return True

        except Subscription.DoesNotExist:
            logger.error(f'Subscription not found: {stripe_subscription_id}')
            return False
        except Exception as e:
            logger.exception(f'Error handling subscription.deleted: {e}')
            return False

    @staticmethod
    def handle_invoice_payment_succeeded(event_data: dict) -> bool:
        """
        Handle invoice.payment_succeeded event.

        Creates or updates Invoice record.
        """
        try:
            invoice_data = event_data['object']
            stripe_invoice_id = invoice_data['id']
            stripe_subscription_id = invoice_data.get('subscription')

            # Find subscription
            subscription = None
            if stripe_subscription_id:
                try:
                    subscription = Subscription.objects.get(
                        stripe_subscription_id=stripe_subscription_id
                    )
                except Subscription.DoesNotExist:
                    pass

            # Create or update invoice
            invoice, created = Invoice.objects.update_or_create(
                stripe_invoice_id=stripe_invoice_id,
                defaults={
                    'organization': subscription.organization if subscription else None,
                    'subscription': subscription,
                    'amount': invoice_data.get('amount_paid', 0) / 100,  # Convert cents
                    'currency': invoice_data.get('currency', 'usd').upper(),
                    'status': Invoice.Status.PAID,
                    'stripe_pdf_url': invoice_data.get('invoice_pdf', ''),
                    'paid_at': timezone.now(),
                    'period_start': datetime.fromtimestamp(
                        invoice_data.get('period_start', 0), tz=timezone.utc
                    ) if invoice_data.get('period_start') else None,
                    'period_end': datetime.fromtimestamp(
                        invoice_data.get('period_end', 0), tz=timezone.utc
                    ) if invoice_data.get('period_end') else None,
                }
            )

            logger.info(f'Invoice {stripe_invoice_id} {"created" if created else "updated"}')
            return True

        except Exception as e:
            logger.exception(f'Error handling invoice.payment_succeeded: {e}')
            return False

    @staticmethod
    def handle_invoice_payment_failed(event_data: dict) -> bool:
        """
        Handle invoice.payment_failed event.

        Updates subscription status to past_due.
        """
        try:
            invoice_data = event_data['object']
            stripe_subscription_id = invoice_data.get('subscription')

            if stripe_subscription_id:
                try:
                    subscription = Subscription.objects.get(
                        stripe_subscription_id=stripe_subscription_id
                    )
                    subscription.status = Subscription.Status.PAST_DUE
                    subscription.save()

                    logger.info(f'Subscription {stripe_subscription_id} marked as past_due')
                except Subscription.DoesNotExist:
                    pass

            return True

        except Exception as e:
            logger.exception(f'Error handling invoice.payment_failed: {e}')
            return False

    @staticmethod
    def handle_checkout_session_completed(event_data: dict) -> bool:
        """
        Handle checkout.session.completed event.

        Updates subscription with customer ID from checkout session.
        """
        try:
            session_data = event_data['object']
            client_reference_id = session_data.get('client_reference_id')
            customer_id = session_data.get('customer')
            subscription_id = session_data.get('subscription')

            if client_reference_id:
                try:
                    subscription = Subscription.objects.get(id=client_reference_id)
                    subscription.stripe_customer_id = customer_id
                    if subscription_id:
                        subscription.stripe_subscription_id = subscription_id
                    subscription.save()

                    logger.info(f'Checkout completed for subscription {client_reference_id}')
                except Subscription.DoesNotExist:
                    pass

            return True

        except Exception as e:
            logger.exception(f'Error handling checkout.session.completed: {e}')
            return False
