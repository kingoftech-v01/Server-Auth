# 3. Stack Technique et Outils

## 1. Dépendances principales

### Django & Framework

```
Django==5.0                          # Framework web
djangorestframework==3.14.0          # REST API
django-filter==24.1                  # Filtrage des requêtes
django-cors-headers==4.3.1           # CORS support
```

### Authentification OAuth2 & JWT

```
django-oauth-toolkit==2.3.0          # OAuth2 provider (RFC 6749)
djangorestframework-simplejwt==5.3.2 # JWT tokens
PyJWT==2.8.1                         # JWT library
cryptography==41.0.7                 # RSA keys pour JWT RS256
```

### Base de données & ORM

```
psycopg2-binary==2.9.9               # PostgreSQL adapter
django-extensions==3.2.3             # Commandes utiles
```

### Cache & Sessions distribuées

```
django-redis==5.4.0                  # Redis cache backend
celery==5.3.4                        # Task queue async
redis==5.0.1                         # Redis client
```

### Paiements Stripe

```
stripe==7.4.0                        # Stripe Python SDK
dj-stripe==3.0.0                     # Django Stripe models
```

### Email & Notifications

```
django-anymail[sendgrid]==10.2       # Multi-provider email backend
celery-beat==2.5.0                   # Scheduler pour Celery
```

### Sécurité

```
django-ratelimit==4.1.0              # Rate limiting
django-cors-headers==4.3.1           # CORS
python-decouple==3.8                 # Environment variables
django-encrypted-model-fields==0.6.5 # Encryption pour données sensibles
```

### Monitoring & Logging

```
sentry-sdk==1.38.0                   # Error tracking
django-structlog==7.1.0              # Structured logging
```

### Développement & Tests

```
pytest==7.4.3                        # Test framework
pytest-django==4.7.0                 # Django support for pytest
pytest-cov==4.1.0                    # Coverage
factory-boy==3.3.0                   # Test fixtures
responses==0.24.1                    # Mock HTTP responses
```

## 2. Configuration Django (settings.py)

```python
# core/settings.py

import os
from pathlib import Path
from decouple import config, Csv

BASE_DIR = Path(__file__).resolve().parent.parent

# SECRET & SECURITY
SECRET_KEY = config('SECRET_KEY')
DEBUG = config('DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='localhost', cast=Csv)

# INSTALLED_APPS
INSTALLED_APPS = [
    'daphne',  # ASGI for WebSocket support
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    
    # Third-party
    'rest_framework',
    'rest_framework_simplejwt',
    'corsheaders',
    'oauth2_provider',
    'django_filters',
    'django_extensions',
    'django_celery_beat',
    'django_celery_results',
    'anymail',
    'sentry_sdk',
    
    # Local apps
    'apps.users',
    'apps.billing',
    'apps.auth_api',
    'apps.organizations',
]

# MIDDLEWARE
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

# Database
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': config('DB_NAME', default='auth_db'),
        'USER': config('DB_USER', default='postgres'),
        'PASSWORD': config('DB_PASSWORD', default=''),
        'HOST': config('DB_HOST', default='localhost'),
        'PORT': config('DB_PORT', default='5432'),
        'ATOMIC_REQUESTS': True,
    }
}

# REST Framework
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 25,
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle'
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': '100/hour',
        'user': '1000/hour'
    }
}

# JWT Settings
from datetime import timedelta
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ALGORITHM': 'RS256',
    'SIGNING_KEY': open(config('JWT_PRIVATE_KEY_PATH')).read(),
    'VERIFYING_KEY': open(config('JWT_PUBLIC_KEY_PATH')).read(),
    'AUTH_HEADER_TYPES': ('Bearer',),
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'sub',
}

# OAuth2 Toolkit (django-oauth-toolkit)
OAUTH2_PROVIDER = {
    'ACCESS_TOKEN_EXPIRE_SECONDS': 900,  # 15 minutes
    'REFRESH_TOKEN_EXPIRE_SECONDS': 604800,  # 7 days
    'SCOPES': {
        'read': 'Read access to protected resources',
        'write': 'Write access to protected resources',
        'saas1:read': 'Read access to SAAS1',
        'saas1:write': 'Write access to SAAS1',
        'saas2:read': 'Read access to SAAS2',
        'saas2:write': 'Write access to SAAS2',
        'saas3:read': 'Read access to SAAS3',
        'saas3:write': 'Write access to SAAS3',
        'saas4:read': 'Read access to SAAS4',
        'saas4:write': 'Write access to SAAS4',
        'saas5:read': 'Read access to SAAS5',
        'saas5:write': 'Write access to SAAS5',
    }
}

# CORS
CORS_ALLOWED_ORIGINS = config('CORS_ALLOWED_ORIGINS', cast=Csv, default='')

# Cache avec Redis
CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': config('REDIS_URL', default='redis://127.0.0.1:6379/0'),
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
        }
    }
}

# Sessions avec Redis
SESSION_ENGINE = 'django.contrib.sessions.backends.cache'
SESSION_CACHE_ALIAS = 'default'

# Celery
CELERY_BROKER_URL = config('REDIS_URL', default='redis://127.0.0.1:6379/0')
CELERY_RESULT_BACKEND = config('REDIS_URL', default='redis://127.0.0.1:6379/0')
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = 'UTC'

# Celery Beat Schedule
from celery.schedules import crontab
CELERY_BEAT_SCHEDULE = {
    'cleanup-expired-tokens': {
        'task': 'apps.auth_api.tasks.cleanup_expired_tokens',
        'schedule': crontab(minute=0, hour=*/6),  # Toutes les 6 heures
    },
    'check-subscription-expiry': {
        'task': 'apps.billing.tasks.check_subscription_expiry',
        'schedule': crontab(minute=0, hour=0),  # Minuit chaque jour
    },
    'sync-stripe-subscriptions': {
        'task': 'apps.billing.tasks.sync_stripe_subscriptions',
        'schedule': crontab(minute=0, hour='*/4'),  # Toutes les 4 heures
    },
}

# Email (SendGrid)
EMAIL_BACKEND = 'anymail.backends.sendgrid.EmailBackend'
ANYMAIL = {
    'SENDGRID_API_KEY': config('SENDGRID_API_KEY', default=''),
}
DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default='noreply@company.com')

# Stripe
STRIPE_LIVE_PUBLIC_KEY = config('STRIPE_LIVE_PUBLIC_KEY', default='')
STRIPE_LIVE_SECRET_KEY = config('STRIPE_LIVE_SECRET_KEY', default='')
STRIPE_TEST_PUBLIC_KEY = config('STRIPE_TEST_PUBLIC_KEY', default='')
STRIPE_TEST_SECRET_KEY = config('STRIPE_TEST_SECRET_KEY', default='')
STRIPE_LIVE_MODE = config('STRIPE_LIVE_MODE', default=False, cast=bool)

if STRIPE_LIVE_MODE:
    STRIPE_PUBLIC_KEY = STRIPE_LIVE_PUBLIC_KEY
    STRIPE_SECRET_KEY = STRIPE_LIVE_SECRET_KEY
else:
    STRIPE_PUBLIC_KEY = STRIPE_TEST_PUBLIC_KEY
    STRIPE_SECRET_KEY = STRIPE_TEST_SECRET_KEY

STRIPE_WEBHOOK_SECRET = config('STRIPE_WEBHOOK_SECRET', default='')

# Sentry
SENTRY_DSN = config('SENTRY_DSN', default='')
if SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration
    
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[DjangoIntegration()],
        traces_sample_rate=0.1,
        send_default_pii=False,
    )

# Logging
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'json': {
            '()': 'django_structlog.formatters.JSONFormatter',
        },
    },
    'handlers': {
        'default': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'formatter': 'json',
        },
    },
    'loggers': {
        'django': {'handlers': ['default']},
        'apps': {'handlers': ['default']},
    },
}
```

## 3. Structure des dossiers

```
auth_server/
├── core/
│   ├── __init__.py
│   ├── settings.py              # Configuration Django
│   ├── urls.py                  # Routes principales
│   ├── wsgi.py                  # WSGI (production)
│   └── asgi.py                  # ASGI (WebSocket)
│
├── apps/
│   ├── users/
│   │   ├── models.py            # User, UserProfile, Organization
│   │   ├── views.py             # RegisterView, LoginView
│   │   ├── serializers.py       # User serializers
│   │   ├── urls.py
│   │   └── tests.py
│   │
│   ├── auth_api/
│   │   ├── models.py            # RefreshToken, APIKey
│   │   ├── views.py             # LoginView, RefreshView, TokenIntrospect
│   │   ├── serializers.py
│   │   ├── permissions.py       # Custom permission classes
│   │   ├── authentication.py    # JWT authentication
│   │   ├── urls.py
│   │   ├── tasks.py             # Celery tasks (cleanup)
│   │   └── tests.py
│   │
│   ├── billing/
│   │   ├── models.py            # Subscription, Plan, Product, StripeCustomer
│   │   ├── views.py             # SubscribeView, BillingView, WebhookView
│   │   ├── serializers.py
│   │   ├── stripe_handlers.py   # Webhook handlers
│   │   ├── urls.py
│   │   ├── tasks.py             # Celery tasks (email, sync)
│   │   └── tests.py
│   │
│   ├── organizations/
│   │   ├── models.py            # Organization
│   │   ├── views.py
│   │   ├── serializers.py
│   │   ├── urls.py
│   │   └── tests.py
│   │
│   └── admin/
│       ├── models.py            # Admin models
│       ├── views.py
│       ├── urls.py
│
├── utils/
│   ├── decorators.py            # Custom decorators
│   ├── exceptions.py            # Custom exceptions
│   ├── validators.py            # Custom validators
│   ├── jwt_helpers.py           # JWT utilities
│   └── stripe_helpers.py        # Stripe utilities
│
├── migrations/                  # Auto-generated
│
├── tests/
│   ├── conftest.py              # Pytest fixtures
│   ├── factories.py             # Factory Boy factories
│   └── test_*.py
│
├── .env.example
├── .dockerignore
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── manage.py
└── README.md
```

## 4. Docker & Composition

### Dockerfile

```dockerfile
FROM python:3.12-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    postgresql-client \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy project
COPY . .

# Run migrations and collect static
RUN python manage.py collectstatic --noinput

# Expose port
EXPOSE 8000

# Default command
CMD ["gunicorn", "core.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "4"]
```

### docker-compose.yml

```yaml
version: '3.9'

services:
  postgres:
    image: postgres:16-alpine
    container_name: auth_postgres
    environment:
      POSTGRES_DB: ${DB_NAME}
      POSTGRES_USER: ${DB_USER}
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${DB_USER}"]
      interval: 10s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    container_name: auth_redis
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 5s
      retries: 5

  auth_server:
    build: .
    container_name: auth_server
    command: gunicorn core.wsgi:application --bind 0.0.0.0:8000 --workers 4
    environment:
      DEBUG: "False"
      SECRET_KEY: ${SECRET_KEY}
      DB_NAME: ${DB_NAME}
      DB_USER: ${DB_USER}
      DB_PASSWORD: ${DB_PASSWORD}
      DB_HOST: postgres
      REDIS_URL: redis://redis:6379/0
      STRIPE_SECRET_KEY: ${STRIPE_SECRET_KEY}
      SENDGRID_API_KEY: ${SENDGRID_API_KEY}
    volumes:
      - .:/app
    ports:
      - "8000:8000"
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy

  celery_worker:
    build: .
    container_name: auth_celery_worker
    command: celery -A core worker -l info
    environment:
      DEBUG: "False"
      SECRET_KEY: ${SECRET_KEY}
      DB_NAME: ${DB_NAME}
      DB_USER: ${DB_USER}
      DB_PASSWORD: ${DB_PASSWORD}
      DB_HOST: postgres
      REDIS_URL: redis://redis:6379/0
    depends_on:
      - postgres
      - redis
    volumes:
      - .:/app

  celery_beat:
    build: .
    container_name: auth_celery_beat
    command: celery -A core beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler
    environment:
      DEBUG: "False"
      SECRET_KEY: ${SECRET_KEY}
      DB_NAME: ${DB_NAME}
      DB_USER: ${DB_USER}
      DB_PASSWORD: ${DB_PASSWORD}
      DB_HOST: postgres
      REDIS_URL: redis://redis:6379/0
    depends_on:
      - postgres
      - redis
    volumes:
      - .:/app

volumes:
  postgres_data:
```

## 5. Fichiers de configuration

### .env.example

```env
# Django
DEBUG=False
SECRET_KEY=your-super-secret-key-here
ALLOWED_HOSTS=auth.company.com,localhost,127.0.0.1

# Database
DB_NAME=auth_db
DB_USER=postgres
DB_PASSWORD=postgres
DB_HOST=localhost
DB_PORT=5432

# Redis
REDIS_URL=redis://localhost:6379/0

# JWT Keys (générer avec: openssl)
JWT_PRIVATE_KEY_PATH=./keys/private.pem
JWT_PUBLIC_KEY_PATH=./keys/public.pem

# Stripe
STRIPE_TEST_PUBLIC_KEY=pk_test_...
STRIPE_TEST_SECRET_KEY=sk_test_...
STRIPE_LIVE_PUBLIC_KEY=pk_live_...
STRIPE_LIVE_SECRET_KEY=sk_live_...
STRIPE_WEBHOOK_SECRET=whsec_...
STRIPE_LIVE_MODE=False

# Email
SENDGRID_API_KEY=SG...
DEFAULT_FROM_EMAIL=noreply@company.com

# CORS
CORS_ALLOWED_ORIGINS=http://localhost:3000,https://api1.company.com,https://api2.company.com,https://api3.company.com,https://api4.company.com,https://api5.company.com

# Sentry
SENTRY_DSN=https://...@sentry.io/...

# Frontend
FRONTEND_URL=https://company.com
```

### requirements.txt

```
Django==5.0
djangorestframework==3.14.0
django-filter==24.1
django-cors-headers==4.3.1
django-oauth-toolkit==2.3.0
djangorestframework-simplejwt==5.3.2
PyJWT==2.8.1
cryptography==41.0.7
psycopg2-binary==2.9.9
django-extensions==3.2.3
django-redis==5.4.0
celery==5.3.4
redis==5.0.1
stripe==7.4.0
dj-stripe==3.0.0
django-anymail[sendgrid]==10.2
celery-beat==2.5.0
django-ratelimit==4.1.0
python-decouple==3.8
django-encrypted-model-fields==0.6.5
sentry-sdk==1.38.0
django-structlog==7.1.0
gunicorn==21.2.0
whitenoise==6.6.0
pytest==7.4.3
pytest-django==4.7.0
pytest-cov==4.1.0
factory-boy==3.3.0
responses==0.24.1
daphne==4.0.0
```

## 6. Commandes essentielles

```bash
# Démarrage du projet
docker-compose up -d

# Migrations
docker-compose exec auth_server python manage.py migrate

# Créer un superuser
docker-compose exec auth_server python manage.py createsuperuser

# Générer les clés JWT
openssl genrsa -out keys/private.pem 2048
openssl rsa -in keys/private.pem -pubout -out keys/public.pem

# Tests
docker-compose exec auth_server pytest tests/ -v --cov=apps

# Logs
docker-compose logs -f auth_server
docker-compose logs -f celery_worker

# Shell Django
docker-compose exec auth_server python manage.py shell

# Arrêt
docker-compose down

# Reset complet (danger!)
docker-compose down -v
```
