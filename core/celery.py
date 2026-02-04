import os
from celery import Celery
from celery.schedules import crontab

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

app = Celery('core')

# Using a string here means the worker doesn't have to serialize
# the configuration object to child processes.
app.config_from_object('django.conf:settings', namespace='CELERY')

# Load task modules from all registered Django apps.
app.autodiscover_tasks()

# Celery Beat Schedule
app.conf.beat_schedule = {
    'cleanup-expired-tokens': {
        'task': 'apps.auth_api.tasks.cleanup_expired_tokens',
        'schedule': crontab(minute=0, hour='*/6'),  # Every 6 hours
    },
    'check-subscription-expiry': {
        'task': 'apps.billing.tasks.check_subscription_expiry',
        'schedule': crontab(minute=0, hour=0),  # Daily at midnight
    },
    'sync-stripe-subscriptions': {
        'task': 'apps.billing.tasks.sync_stripe_subscriptions',
        'schedule': crontab(minute=0, hour='*/4'),  # Every 4 hours
    },
}


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f'Request: {self.request!r}')
