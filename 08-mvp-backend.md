# 8. MVP - Backend (Django)

## Vision générale

Le backend MVP est un serveur d'authentification **monolithe Django** qui gère :

1. **Authentication** : Signup, login, email verification, password reset, JWT tokens
2. **Authorization** : Scopes basés sur Plans, introspection de tokens pour APIs clients
3. **Billing Foundation** : Plans, Subscriptions, Stripe integration basique, webhooks
4. **Audit** : Logging de toutes les actions sensibles

**Pas de :** Sharding, multi-region, caching distribué, async avancé. C'est du MVP simple : une DB, un serveur, ou 2-3 workers.

---

## Stack technique

### Technologie

```
Framework : Django 4.2+ (LTS)
ORM : Django ORM (built-in)
API : Django REST Framework (DRF)
Database : PostgreSQL 14+
Cache : Redis (simple, single node)
Task Queue : Celery (optional pour MVP) + Redis backend
Email : SendGrid ou AWS SES
Authentication : SimpleJWT (djangorestframework-simplejwt)
CORS : django-cors-headers
Monitoring : Sentry (optional)
Testing : pytest, pytest-django
```

### Structure des apps Django

```
auth_server/
├── core/
│   ├── settings.py              (config globale)
│   ├── urls.py                  (routing)
│   ├── asgi.py                  (async)
│   └── wsgi.py                  (WSGI)
│
├── apps/
│   ├── auth_api/                (authentication)
│   │   ├── models.py
│   │   ├── views.py
│   │   ├── serializers.py
│   │   ├── urls.py
│   │   ├── services.py          (business logic)
│   │   ├── permissions.py
│   │   └── tests/
│   │
│   ├── billing/                 (subscriptions, plans)
│   │   ├── models.py
│   │   ├── views.py
│   │   ├── serializers.py
│   │   ├── stripe_handlers.py   (Stripe logic)
│   │   ├── urls.py
│   │   └── tests/
│   │
│   └── audit/                   (audit logging)
│       ├── models.py
│       ├── services.py
│       └── signals.py
│
├── middleware/
│   ├── cors.py                  (CORS policy)
│   ├── security.py              (security headers)
│   ├── auth.py                  (JWT extraction)
│   └── error_handling.py
│
├── utils/
│   ├── jwt_helpers.py
│   ├── decorators.py
│   ├── validators.py
│   └── exceptions.py
│
├── tests/
│   ├── conftest.py
│   ├── test_auth.py
│   └── test_billing.py
│
├── migrations/
├── manage.py
├── requirements.txt
├── docker-compose.yml
├── Dockerfile
├── .env.example
└── README.md
```

---

## Apps Django - Responsabilités

### App 1 : auth_api

**Responsabilité** : Tout ce qui concerne l'authentification et l'identité utilisateur.

**Models :**
- `User` (extends AbstractUser)
- `Organization` (one-to-one avec User)
- `RefreshToken` (tokens révocables)

**Endpoints (views) :**
- `POST /v1/auth/register/` → RegisterView
- `POST /v1/auth/verify-email/` → VerifyEmailView
- `POST /v1/auth/login/` → LoginView
- `POST /v1/auth/refresh/` → RefreshTokenView
- `POST /v1/auth/logout/` → LogoutView
- `GET /v1/auth/me/` → ProfileView
- `POST /v1/auth/password-reset/` → PasswordResetView
- `POST /v1/auth/password-reset/confirm/` → PasswordResetConfirmView

**Serializers :**
- `RegisterSerializer` (validation input)
- `LoginSerializer`
- `UserSerializer` (output)
- `PasswordResetSerializer`

**Services (business logic) :**
- `AuthenticationService.register()` → crée User + Org
- `AuthenticationService.verify_email()` → marque email vérifié
- `AuthenticationService.authenticate()` → valide credentials
- `AuthenticationService.issue_tokens()` → génère JWT
- `AuthenticationService.refresh_access_token()` → nouveal access token

**Permissions :**
- `IsAuthenticated` (custom) → vérifie token valide
- `IsEmailVerified` → vérifie email_verified = TRUE

**Signals :**
- `post_save(User)` → log création utilisateur
- `post_save(RefreshToken)` → log token issuance

---

### App 2 : billing

**Responsabilité** : Produits, plans, abonnements, Stripe.

**Models :**
- `Product` (ex: SAAS1, SAAS2)
- `Plan` (BASIC, PRO, ENTERPRISE par produit)
- `Subscription` (relation org + product + plan)
- `Invoice` (factures depuis Stripe)
- `StripeCustomer` (lien local vers Stripe)

**Endpoints (views) :**
- `GET /v1/billing/plans/` → PlansListView
- `POST /v1/billing/subscribe/` → SubscribeView
- `GET /v1/billing/subscriptions/` → SubscriptionsListView
- `POST /v1/billing/subscriptions/:id/cancel/` → CancelSubscriptionView
- `GET /v1/billing/invoices/` → InvoicesListView
- `POST /v1/billing/webhook/stripe/` → StripeWebhookView (no auth)

**Services :**
- `BillingService.create_stripe_session()` → Stripe checkout
- `BillingService.sync_subscription()` → mise à jour depuis webhook
- `StripeWebhookHandler.handle_customer_subscription_created()`
- `StripeWebhookHandler.handle_customer_subscription_updated()`
- `StripeWebhookHandler.handle_invoice_payment_succeeded()`

**Permissions :**
- `IsAuthenticated` (besoin auth pour créer souscription)

**Webhooks :**
- `POST /v1/billing/webhook/stripe/` → reçoit événements Stripe
- Signature validation obligatoire
- Retry logic (sidekick, pas immédiat)

---

### App 3 : audit

**Responsabilité** : Logging immutable de toutes les actions sensibles.

**Models :**
- `AuditLog` (user_id, action, ip_address, user_agent, status, data, created_at)

**Services :**
- `AuditService.log(user_id, action, status, data, request)`

**Signals :**
- `post_save(User)` → log si création
- `post_save(Subscription)` → log si créée/modifiée
- Login/logout → loggé dans les views

**Usage :**
```
AuditLog.objects.create(
    user_id=user.id,
    action="login_success",
    ip_address=request.META.get('REMOTE_ADDR'),
    user_agent=request.META.get('HTTP_USER_AGENT'),
    status="success",
    data={"email": user.email}
)
```

---

## Sécurité - Données non-persistantes en clair

### Règle 1 : Passwords JAMAIS en plaintext

**Storing :**
```
Database :
  users.password_hash = PBKDF2_SHA256(password, salt, 100000 iterations)

Never :
  ✗ Stocker password plaintext
  ✗ Log password (même dans debug logs)
  ✗ Envoyer password en plaintext (toujours HTTPS)
```

**Implementation Django :**
```
Django AbstractUser déjà hashé password automatiquement.
user.set_password(plaintext) → hashé + stocké
user.check_password(plaintext) → vérifie via hashing

Tests doivent vérifier :
  assert not User.objects.get(email=email).password == plaintext
```

### Règle 2 : Tokens JAMAIS stockés full en plaintext

**Access Token :**
```
N'est PAS stocké en DB.
JWT signé, contient claims, expiry 15 min.
Client le stocke en localStorage.
```

**Refresh Token :**
```
Stocké en DB MAIS :
  - Pas la valeur complète
  - Seulement le hash SHA256(refresh_token)
  - Quand client l'envoie, on hash et compare

Implementation :
  Stocker : RefreshToken.token_hash = SHA256(token)
  Vérifier : SHA256(client_token) == stored_hash
```

**Implementation :**
```python
import hashlib

token = "eyJhbGc..."  # JWT généré
token_hash = hashlib.sha256(token.encode()).hexdigest()

RefreshToken.objects.create(
    user=user,
    token_hash=token_hash,
    expires_at=now + timedelta(days=30)
)

# Later, client envoie token
received_token = request.data['refresh_token']
received_hash = hashlib.sha256(received_token.encode()).hexdigest()
stored = RefreshToken.objects.get(token_hash=received_hash)
```

**Tests :**
```python
def test_refresh_token_not_stored_plaintext():
    token = ... # généré
    stored_token = RefreshToken.objects.get(user=user)
    # Vérifier que stored != plaintext
    assert stored_token.token_hash != token
    assert stored_token.token_hash == hashlib.sha256(token.encode()).hexdigest()
```

### Règle 3 : Email Verification Tokens

```
Token = JWT signé, expiry 24h, contient user_id + email + nonce
Pas stocké en DB (JWT self-contained).
Backend vérifie signature uniquement.
Token invalidé après usage ? 
  Option 1 : TTL 24h, après on refuse
  Option 2 : Blacklist explicite (optionnel pour MVP)
```

### Règle 4 : Password Reset Tokens

```
Token = JWT signé, expiry 1h
Pas stocké en DB.
One-time use : marquer user.password_reset_token_used = TRUE après
  (ou invalider tout ancien refresh tokens)
```

**Implementation :**
```python
# Generate
reset_token = JWTHelper.sign({
    'user_id': user.id,
    'action': 'password_reset',
    'exp': now + timedelta(hours=1)
})

# Verify & use
payload = JWTHelper.verify(reset_token)
user = User.objects.get(id=payload['user_id'])
user.set_password(new_password)
user.save()

# Revoke all other tokens
RefreshToken.objects.filter(user=user).update(is_revoked=True)
```

### Règle 5 : API Keys / Stripe Secrets

```
Jamais en DB plaintext.
Jamais en code (hardcoded).
Toujours en environment variables (.env, not committed).
```

**Implementation :**
```python
# settings.py
import os
from dotenv import load_dotenv

load_dotenv()

STRIPE_SECRET_KEY = os.getenv('STRIPE_SECRET_KEY')
JWT_PRIVATE_KEY = os.getenv('JWT_PRIVATE_KEY')

# Never
❌ STRIPE_SECRET_KEY = 'sk_test_...' in code
❌ Logged anywhere
```

### Règle 6 : Sensitive Data in Logs

```
❌ Log passwords
❌ Log tokens
❌ Log Stripe keys
❌ Log email addresses (optionnel, peut être nécessaire pour audit)

Use logging.Filter ou masking:
```

**Implementation :**
```python
import logging

class SensitiveDataFilter(logging.Filter):
    def filter(self, record):
        # Masquer passwords, tokens
        if 'password' in record.msg:
            record.msg = record.msg.replace(record.msg, "***REDACTED***")
        if 'token' in record.msg:
            record.msg = record.msg.replace(record.msg, "***TOKEN***")
        return True

logger = logging.getLogger()
logger.addFilter(SensitiveDataFilter())
```

---

## Testing Strategy - Unit Tests MVP

### Test Suite 1 : Authentication Tests

```
tests/test_auth.py

✓ test_user_signup_success
  - POST /auth/register/ avec données valides
  - Vérifier User créé, is_email_verified = FALSE
  - Vérifier Organization créée
  - Vérifier email envoyé
  - Vérifier password hashé (not plaintext)

✓ test_user_signup_duplicate_email
  - POST /auth/register/ avec email existant
  - Vérifier 409 Conflict

✓ test_user_signup_weak_password
  - POST /auth/register/ avec password < 12 chars
  - Vérifier 400 Bad Request

✓ test_email_verification_success
  - POST /auth/verify-email/ avec token valide
  - Vérifier is_email_verified = TRUE

✓ test_email_verification_expired_token
  - POST /auth/verify-email/ avec token expiré
  - Vérifier 400 Bad Request

✓ test_login_success
  - POST /auth/login/ avec credentials valides
  - Vérifier access_token et refresh_token retournés
  - Vérifier tokens sont JWTs valides
  - Vérifier claims (user_id, org_id, products, scopes)

✓ test_login_invalid_credentials
  - POST /auth/login/ avec password faux
  - Vérifier 401 Unauthorized
  - Vérifier message générique (pas révéler si user existe)

✓ test_login_email_not_verified
  - POST /auth/login/ sans email_verified
  - Vérifier 403 Forbidden

✓ test_refresh_token_success
  - POST /auth/refresh/ avec refresh_token valide
  - Vérifier nouveau access_token
  - Vérifier refresh_token hash en DB

✓ test_refresh_token_expired
  - POST /auth/refresh/ avec refresh_token expiré
  - Vérifier 401 Unauthorized

✓ test_refresh_token_revoked
  - POST /auth/refresh/ après logout (is_revoked=TRUE)
  - Vérifier 401 Unauthorized

✓ test_logout_revokes_token
  - POST /auth/logout/
  - Vérifier RefreshToken.is_revoked = TRUE

✓ test_profile_view_authenticated
  - GET /auth/me/ avec access_token valide
  - Vérifier retourne user info (pas password!)

✓ test_profile_view_unauthenticated
  - GET /auth/me/ sans token
  - Vérifier 401 Unauthorized

✓ test_password_reset_request
  - POST /auth/password-reset/ avec email
  - Vérifier email envoyé (mocké)
  - Vérifier response 200 (même si user existe pas)

✓ test_password_reset_confirm_success
  - POST /auth/password-reset/confirm/ avec token + new password
  - Vérifier password changé (hashé)
  - Vérifier RefreshTokens révoqués

✓ test_password_reset_wrong_token
  - POST /auth/password-reset/confirm/ avec token invalide
  - Vérifier 400 Bad Request
```

**Important : Tests de sécurité des données :**

```python
def test_password_not_stored_plaintext():
    """Vérifier password jamais en clair en DB"""
    user = User.objects.create_user(
        email='test@example.com',
        password='TestPass123!'
    )
    stored_user = User.objects.get(id=user.id)
    assert stored_user.password != 'TestPass123!'
    assert stored_user.password.startswith('pbkdf2_sha256$')  # PBKDF2 hash

def test_password_not_logged():
    """Vérifier password pas loggé en plaintext"""
    with patch('logging.info') as mock_log:
        user.set_password('TestPass123!')
        # Vérifier que 'TestPass123!' n'apparaît pas dans les logs
        assert not any('TestPass123!' in str(call) for call in mock_log.call_args_list)

def test_refresh_token_not_full_plaintext():
    """Vérifier refresh token pas stocké full en clair"""
    token = "eyJhbGc..."
    refresh = RefreshToken.objects.create(
        user=user,
        token_hash=hashlib.sha256(token.encode()).hexdigest()
    )
    assert refresh.token_hash != token
    assert len(refresh.token_hash) == 64  # SHA256 hex = 64 chars
```

---

### Test Suite 2 : Billing Tests

```
tests/test_billing.py

✓ test_list_plans_unauthenticated
  - GET /v1/billing/plans/
  - Vérifier 200 (public endpoint)
  - Vérifier data contient plans

✓ test_subscribe_authenticated
  - POST /v1/billing/subscribe/ avec plan_id valide
  - Vérifier Subscription créée avec status='pending'
  - Vérifier Stripe session créée
  - Vérifier checkout_url retourné

✓ test_subscribe_duplicate
  - POST /v1/billing/subscribe/ pour product déjà abonné
  - Vérifier 409 Conflict

✓ test_list_subscriptions
  - GET /v1/billing/subscriptions/
  - Vérifier retourne subscriptions de l'org courant

✓ test_stripe_webhook_customer_subscription_created
  - POST /v1/billing/webhook/stripe/ avec webhook Stripe
  - Vérifier signature validée
  - Vérifier Subscription mise à jour
  - Vérifier status='active'

✓ test_stripe_webhook_invalid_signature
  - POST /v1/billing/webhook/stripe/ avec mauvaise signature
  - Vérifier 400 Bad Request
```

---

### Test Suite 3 : Authorization & Scopes

```
tests/test_authorization.py

✓ test_scope_based_access
  - Login → access_token avec scopes
  - Vérifier scopes basés sur Plans actifs
  - Plan BASIC → 'product:read'
  - Plan PRO → 'product:read', 'product:write'

✓ test_token_introspection
  - POST /oauth2/token/introspect/ avec token
  - Vérifier {active, scopes, user_id, products}

✓ test_token_introspection_expired
  - POST /oauth2/token/introspect/ avec token expiré
  - Vérifier {active: false}
```

---

### Test Suite 4 : CORS & Security Headers

```
tests/test_security.py

✓ test_cors_header_present
  - GET /v1/auth/me/ (any endpoint)
  - Vérifier header Access-Control-Allow-Origin présent
  - Vérifier valeur = whitelist d'origins

✓ test_cors_no_wildcard
  - Vérifier Access-Control-Allow-Origin != '*'
  - (ou si wildcard, vérifier Credentials: false)

✓ test_hsts_header
  - GET /
  - Vérifier Strict-Transport-Security header présent

✓ test_csp_header
  - GET /
  - Vérifier Content-Security-Policy header présent

✓ test_xframe_options
  - GET /
  - Vérifier X-Frame-Options: DENY
```

---

### Test Suite 5 : Rate Limiting

```
tests/test_rate_limiting.py

✓ test_rate_limit_signup_10_per_min
  - POST /auth/register/ 11 fois en 1 min du même IP
  - Vérifier 10e succès, 11e retourne 429

✓ test_rate_limit_login_10_per_min
  - POST /auth/login/ 11 fois en 1 min du même IP
  - Vérifier 429 après 10

✓ test_rate_limit_password_reset_3_per_hour
  - POST /auth/password-reset/ 4 fois même email en 1h
  - Vérifier 429 après 3
```

---

### Test Suite 6 : Audit Logging

```
tests/test_audit.py

✓ test_login_logged
  - POST /auth/login/ success
  - Vérifier AuditLog.objects.get(action='login_success')

✓ test_failed_login_logged
  - POST /auth/login/ invalid password
  - Vérifier AuditLog.objects.get(action='login_failed')

✓ test_signup_logged
  - POST /auth/register/
  - Vérifier AuditLog.objects.get(action='signup_initiated')

✓ test_subscription_change_logged
  - POST /v1/billing/subscribe/
  - Vérifier AuditLog.objects.get(action='subscription_created')

✓ test_audit_log_immutable
  - Créer AuditLog
  - Essayer le modifier
  - Vérifier impossible (ou log nouveau changement)
```

---

## Configuration Django (settings.py concepts)

### Security Settings

```
# HTTPS & TLS
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000  # 1 year
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True
CSRF_TRUSTED_ORIGINS = ['https://auth.example.com']

# CORS
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOWED_ORIGINS = [
    'https://saas1.example.com',
    'https://saas2.example.com',
    # Never use '*' if credentials/tokens involved
]
CORS_ALLOW_METHODS = ['GET', 'POST', 'OPTIONS']
CORS_ALLOW_HEADERS = ['Authorization', 'Content-Type']

# JWT
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=30),
    'ALGORITHM': 'RS256',
    'SIGNING_KEY': env('JWT_PRIVATE_KEY'),
    'VERIFYING_KEY': env('JWT_PUBLIC_KEY'),
}

# Password Hashing
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    # iterations = 100000 by default in Django 4.2+
]

# Database
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': env('DB_NAME'),
        'USER': env('DB_USER'),
        'PASSWORD': env('DB_PASSWORD'),
        'HOST': env('DB_HOST'),
        'PORT': env('DB_PORT', '5432'),
        'CONN_MAX_AGE': 600,
    }
}

# Redis Cache
CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': 'redis://127.0.0.1:6379/1',
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
        }
    }
}

# Logging
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'filters': {
        'sensitive_data': {
            '()': 'utils.filters.SensitiveDataFilter',
        },
    },
    'handlers': {
        'file': {
            'level': 'INFO',
            'class': 'logging.FileHandler',
            'filename': '/var/log/auth_server.log',
            'filters': ['sensitive_data'],
        },
    },
    'loggers': {
        'django': {
            'handlers': ['file'],
            'level': 'INFO',
            'propagate': True,
        },
    },
}

# Email
EMAIL_BACKEND = 'sendgrid_backend.SendgridBackend'
SENDGRID_API_KEY = env('SENDGRID_API_KEY')
DEFAULT_FROM_EMAIL = 'noreply@auth.example.com'

# Stripe
STRIPE_PUBLIC_KEY = env('STRIPE_PUBLIC_KEY')
STRIPE_SECRET_KEY = env('STRIPE_SECRET_KEY')
STRIPE_WEBHOOK_SECRET = env('STRIPE_WEBHOOK_SECRET')

# Allowed hosts
ALLOWED_HOSTS = ['auth.example.com']

# Debug (MUST be False in production)
DEBUG = False
```

---

## MVP Backend - Checklist

- [ ] User model + password hashing PBKDF2
- [ ] Organization model (one-to-one)
- [ ] Email verification flow
- [ ] JWT token generation (RS256)
- [ ] Refresh token (hashed in DB)
- [ ] Login with email + password
- [ ] Password reset flow
- [ ] Token introspection endpoint
- [ ] Scopes based on Plans
- [ ] Product + Plan models
- [ ] Subscription model + status
- [ ] Stripe integration (checkout, webhooks)
- [ ] Audit logging (AuditLog model)
- [ ] Rate limiting (Redis)
- [ ] CORS configuration (whitelist)
- [ ] HTTPS + HSTS headers
- [ ] CSP headers
- [ ] Secrets in environment variables
- [ ] Database transactions (atomic)
- [ ] Unit tests (auth, billing, security)
- [ ] E2E tests (full flows)
- [ ] Load testing (1000 concurrent)
- [ ] Error handling (no leaks)

