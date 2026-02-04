"""
Celery tasks for the Billing app.

Scheduled tasks:
- check_subscription_expiry: Daily at midnight
- sync_stripe_subscriptions: Every 4 hours
"""

import logging
from celery import shared_task
from django.utils import timezone

logger = logging.getLogger(__name__)


@shared_task
def check_subscription_expiry():
    """
    Check for expired subscriptions and update their status.

    Runs daily at midnight.
    """
    from .models import Subscription

    now = timezone.now()

    # Find subscriptions past their period end
    expired = Subscription.objects.filter(
        is_active=True,
        current_period_end__lt=now,
        auto_renew=False
    )

    count = expired.count()

    if count > 0:
        expired.update(
            status=Subscription.Status.EXPIRED,
            is_active=False
        )
        logger.info(f'Marked {count} subscriptions as expired')

    return f'Checked subscriptions, marked {count} as expired'


@shared_task
def sync_stripe_subscriptions():
    """
    Sync subscription status with Stripe.

    Runs every 4 hours to ensure consistency.
    """
    import stripe
    from django.conf import settings
    from .models import Subscription

    stripe.api_key = settings.STRIPE_SECRET_KEY

    # Get all active subscriptions with Stripe IDs
    subscriptions = Subscription.objects.filter(
        is_active=True,
        stripe_subscription_id__isnull=False
    ).exclude(stripe_subscription_id='')

    synced = 0
    errors = 0

    for subscription in subscriptions:
        try:
            stripe_sub = stripe.Subscription.retrieve(subscription.stripe_subscription_id)

            # Map Stripe status
            status_map = {
                'active': Subscription.Status.ACTIVE,
                'past_due': Subscription.Status.PAST_DUE,
                'canceled': Subscription.Status.CANCELLED,
                'unpaid': Subscription.Status.PAST_DUE,
            }

            new_status = status_map.get(stripe_sub.status, subscription.status)

            if subscription.status != new_status:
                subscription.status = new_status
                subscription.is_active = (new_status == Subscription.Status.ACTIVE)
                subscription.save()
                synced += 1

        except stripe.error.StripeError as e:
            logger.warning(f'Failed to sync subscription {subscription.id}: {e}')
            errors += 1

    logger.info(f'Synced {synced} subscriptions, {errors} errors')
    return f'Synced {synced} subscriptions, {errors} errors'


@shared_task
def send_subscription_email(user_id: str, email_type: str, context: dict = None):
    """
    Send subscription-related emails asynchronously.

    Args:
        user_id: User UUID
        email_type: Type of email (welcome, cancelled, payment_failed, etc.)
        context: Additional context for the email template
    """
    from django.core.mail import send_mail
    from django.conf import settings
    from apps.users.models import User

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        logger.error(f'User not found: {user_id}')
        return

    subjects = {
        'subscription_created': 'Welcome to your new subscription!',
        'subscription_cancelled': 'Your subscription has been cancelled',
        'payment_failed': 'Payment failed - action required',
        'subscription_expiring': 'Your subscription is expiring soon',
    }

    subject = subjects.get(email_type, 'Subscription update')

    # Simple text email (templates would be better for production)
    message = f'Hello {user.first_name},\n\nThis is a notification about your subscription.\n\nBest regards,\nThe Team'

    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False
        )
        logger.info(f'Sent {email_type} email to {user.email}')
    except Exception as e:
        logger.exception(f'Failed to send email: {e}')
