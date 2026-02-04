# 5. MVP - Minimum Viable Product (8 semaines de développement)

## Objectif

Créer une version minimaliste du serveur d'auth capable de :
1. Inscription/login avec JWT
2. Gestion basique des abonnements (Stripe)
3. Introspection de token pour les APIs
4. Suffisant pour démarrer les 5 APIs clients

## Phase 1 : Semaines 1-2 - Setup & Auth de base

### Livrable

- Serveur Django déployable
- Inscription / Login / Token Refresh
- JWT tokens (RS256)
- Email verification basique
- Tests unitaires

### Modèles

```python
# models.py - MVP version
class User(AbstractUser):
    email = models.EmailField(unique=True)
    is_email_verified = models.BooleanField(default=False)

class Organization(models.Model):
    owner = models.OneToOneField(User, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
```

### Endpoints

```
POST   /auth/register/           # Signup
POST   /auth/verify-email/       # Verify email (token)
POST   /auth/login/              # Login → JWT tokens
POST   /auth/refresh/            # Refresh token
GET    /auth/me/                 # Get user profile
```

### Fichiers clés

```
auth_server/
├── core/settings.py            # Django config (Redis, JWT, DB)
├── apps/auth_api/
│   ├── models.py              # User, Organization
│   ├── views.py               # Register, Login, Refresh
│   ├── serializers.py         # Validation
│   └── urls.py
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

### Code exemple

```python
# apps/auth_api/views.py - MVP
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken as SimpleJWTRefreshToken
from django.core.signing import TimestampSigner
from .serializers import RegisterSerializer, LoginSerializer

class RegisterView(APIView):
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        user = serializer.save()
        
        # Générer token de confirmation
        signer = TimestampSigner(settings.SECRET_KEY)
        token = signer.sign(str(user.id))
        
        # TODO: Envoyer email avec token
        
        return Response({
            'message': 'Check your email to verify',
            'user_id': user.id
        }, status=201)

class LoginView(APIView):
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        user = serializer.validated_data['user']
        refresh = SimpleJWTRefreshToken.for_user(user)
        
        return Response({
            'access_token': str(refresh.access_token),
            'refresh_token': str(refresh),
            'expires_in': 900,
            'user': {
                'id': user.id,
                'email': user.email,
            }
        })

class RefreshTokenView(APIView):
    def post(self, request):
        try:
            refresh = SimpleJWTRefreshToken(request.data.get('refresh_token'))
            return Response({
                'access_token': str(refresh.access_token),
                'expires_in': 900
            })
        except Exception:
            return Response({'error': 'Invalid token'}, status=401)
```

### Tests

```python
# tests/test_auth_mvp.py
import pytest
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model

User = get_user_model()

@pytest.mark.django_db
def test_register():
    client = APIClient()
    response = client.post('/auth/register/', {
        'email': 'test@example.com',
        'password': 'TestPass123!',
        'password_confirm': 'TestPass123!',
        'first_name': 'Test',
        'last_name': 'User'
    })
    assert response.status_code == 201
    assert User.objects.count() == 1

@pytest.mark.django_db
def test_login():
    user = User.objects.create_user(
        email='test@example.com',
        password='TestPass123!',
        first_name='Test'
    )
    user.is_active = True
    user.is_email_verified = True
    user.save()
    
    client = APIClient()
    response = client.post('/auth/login/', {
        'email': 'test@example.com',
        'password': 'TestPass123!'
    })
    assert response.status_code == 200
    assert 'access_token' in response.json()
```

---

## Phase 2 : Semaines 3-4 - Stripe Intégration

### Livrable

- Stripe API intégrée
- Checkout Session création
- Webhook handling (basique)
- Subscription model

### Modèles

```python
class Product(models.Model):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=100)

class Plan(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    code = models.CharField(max_length=50)
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    stripe_price_id = models.CharField(max_length=255, blank=True)

class Subscription(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE)
    
    status = models.CharField(max_length=20)  # pending, active, cancelled
    is_active = models.BooleanField(default=False)
    
    stripe_subscription_id = models.CharField(max_length=255, blank=True)
    expires_at = models.DateTimeField(null=True)
```

### Endpoints

```
GET    /billing/plans/               # Liste des plans
POST   /billing/subscribe/           # Créer une subscription (→ Stripe)
GET    /billing/subscriptions/       # Mes abonnements
POST   /billing/webhook/stripe/      # Webhook Stripe (secret)
```

### Code exemple

```python
# apps/billing/views.py - MVP
import stripe

class PlansListView(APIView):
    def get(self, request):
        plans = Plan.objects.filter(is_active=True)
        return Response([{
            'id': p.id,
            'name': p.name,
            'price': float(p.price),
        } for p in plans])

class SubscribeView(APIView):
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        plan_id = request.data.get('plan_id')
        plan = Plan.objects.get(id=plan_id)
        org = request.user.organization
        
        # Créer subscription en attente
        subscription = Subscription.objects.create(
            organization=org,
            product=plan.product,
            plan=plan,
            status='pending'
        )
        
        # Créer Stripe Checkout
        session = stripe.checkout.Session.create(
            payment_method_types=['card'],
            line_items=[{
                'price_data': {
                    'currency': 'usd',
                    'product_data': {'name': plan.name},
                    'unit_amount': int(plan.price * 100),
                    'recurring': {
                        'interval': 'month',
                        'interval_count': 1
                    }
                },
                'quantity': 1
            }],
            mode='subscription',
            success_url=f'{settings.FRONTEND_URL}/success',
            cancel_url=f'{settings.FRONTEND_URL}/cancel',
            customer_email=request.user.email,
            client_reference_id=str(subscription.id),
        )
        
        subscription.stripe_session_id = session.id
        subscription.save()
        
        return Response({'checkout_url': session.url})

@csrf_exempt
def stripe_webhook(request):
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
    
    try:
        event = stripe.Webhook.construct_event(
            payload,
            sig_header,
            settings.STRIPE_WEBHOOK_SECRET
        )
    except Exception:
        return JsonResponse({'error': 'Invalid'}, status=400)
    
    if event['type'] == 'customer.subscription.created':
        data = event['data']['object']
        metadata = data.get('metadata', {})
        
        sub = Subscription.objects.get(id=metadata['subscription_id'])
        sub.stripe_subscription_id = data['id']
        sub.status = 'active'
        sub.is_active = True
        sub.save()
    
    return JsonResponse({'status': 'success'})
```

---

## Phase 3 : Semaines 5-6 - Introspection & Scopes

### Livrable

- JWT avec custom claims (products, scopes)
- Token introspection endpoint
- Permission classes pour APIs

### Modifications

```python
# apps/auth_api/views.py - Ajouter scopes au JWT
class LoginView(APIView):
    def post(self, request):
        # ... validation ...
        
        refresh = SimpleJWTRefreshToken.for_user(user)
        
        # Ajouter products et scopes
        org = user.organization
        active_subs = org.subscription_set.filter(is_active=True)
        products = [s.product.code for s in active_subs]
        
        scopes = []
        for sub in active_subs:
            if sub.plan.code == 'basic':
                scopes.append(f'{sub.product.code.lower()}:read')
            else:
                scopes.extend([f'{sub.product.code.lower()}:read', 
                              f'{sub.product.code.lower()}:write'])
        
        refresh['products'] = products
        refresh['scopes'] = scopes
        
        access = refresh.access_token
        access['products'] = products
        access['scopes'] = scopes
        
        return Response({
            'access_token': str(access),
            'refresh_token': str(refresh),
            'expires_in': 900
        })
```

### Endpoints

```
POST   /oauth2/token/introspect/    # Valider token (pour les APIs)
```

### Code exemple

```python
# apps/auth_api/views.py - Introspection
import jwt

class TokenIntrospectView(APIView):
    def post(self, request):
        token_str = request.data.get('token')
        
        try:
            payload = jwt.decode(
                token_str,
                settings.JWT_PUBLIC_KEY,
                algorithms=['RS256']
            )
            
            return Response({
                'active': True,
                'scope': ' '.join(payload.get('scopes', [])),
                'sub': payload.get('sub'),
                'products': payload.get('products', []),
                'exp': payload.get('exp'),
            })
        except jwt.ExpiredSignatureError:
            return Response({'active': False})
        except jwt.InvalidTokenError:
            return Response({'active': False})
```

### Usage sur API client

```python
# Sur API 1 (example)
def permission_required(required_scope):
    def decorator(view_func):
        def wrapper(request, *args, **kwargs):
            # Token validé par middleware
            scopes = getattr(request, 'token_scopes', [])
            if required_scope not in scopes:
                return Response({'error': 'Forbidden'}, status=403)
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator

@permission_required('saas1:read')
def get_data(request):
    return Response({'data': [1, 2, 3]})
```

---

## Phase 4 : Semaines 7-8 - Finalisation & Tests

### Livrable

- Tests d'intégration complets
- Documentation API (OpenAPI/Swagger)
- Error handling robuste
- Logs et monitoring basiques
- Déploiement Docker

### Checklist

```
Authentication:
  ✓ Register (email verification)
  ✓ Login (JWT)
  ✓ Refresh token
  ✓ User profile
  
Billing:
  ✓ List plans
  ✓ Create subscription (Stripe Checkout)
  ✓ List user subscriptions
  ✓ Webhook handling
  
OAuth2:
  ✓ Token introspection
  ✓ Custom claims (products, scopes)
  
Infrastructure:
  ✓ Docker Compose (PostgreSQL, Redis)
  ✓ Environment variables
  ✓ Logging
  
Tests:
  ✓ Auth endpoints (80% coverage)
  ✓ Billing endpoints (70% coverage)
  ✓ Webhook handling
  
Documentation:
  ✓ OpenAPI schema
  ✓ README avec setup instructions
  ✓ API docs (Swagger)
```

### Fichiers finaux (MVP)

```
auth_server/
├── core/
│   ├── settings.py
│   ├── urls.py
│   └── asgi.py
├── apps/
│   ├── auth_api/
│   │   ├── models.py          (User, Organization, RefreshToken)
│   │   ├── views.py           (Register, Login, Refresh, Introspect)
│   │   ├── serializers.py
│   │   ├── urls.py
│   │   └── tests.py
│   └── billing/
│       ├── models.py          (Product, Plan, Subscription)
│       ├── views.py           (Plans, Subscribe, Webhook)
│       ├── stripe_handlers.py
│       ├── urls.py
│       └── tests.py
├── utils/
│   ├── jwt_helpers.py
│   └── decorators.py
├── tests/
│   ├── conftest.py
│   └── test_*.py
├── migrations/
├── .env.example
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── manage.py
└── README.md
```

### Configuration Docker minimale

```yaml
# docker-compose.yml - MVP
version: '3.9'
services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: auth_db
      POSTGRES_PASSWORD: postgres
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine

  auth_server:
    build: .
    command: gunicorn core.wsgi:application --bind 0.0.0.0:8000
    environment:
      DEBUG: "False"
      SECRET_KEY: ${SECRET_KEY}
      STRIPE_SECRET_KEY: ${STRIPE_SECRET_KEY}
    ports:
      - "8000:8000"
    depends_on:
      - postgres
      - redis

volumes:
  postgres_data:
```

### Déploiement

```bash
# Cloner et setup
git clone <repo>
cd auth_server

# Créer .env
cp .env.example .env
# Éditer .env avec clés réelles

# Démarrer
docker-compose up -d

# Migrations
docker-compose exec auth_server python manage.py migrate

# Créer admin
docker-compose exec auth_server python manage.py createsuperuser

# Accéder à
# http://localhost:8000/auth/register/
# http://localhost:8000/api/docs/
```

### Ensuite : Évolutions non-MVP

- Celery pour emails async
- Webhooks Stripe avancés
- Admin dashboard
- Rate limiting
- Audit logs complets
- Monitoring (Sentry)
- Cache strategy
- Backup strategy

## Résumé MVP

| Week | Focus | Output |
|------|-------|--------|
| 1-2  | Auth basics | Register, Login, JWT tokens |
| 3-4  | Stripe | Subscription creation, Webhook |
| 5-6  | OAuth2 | Introspection, Custom claims |
| 7-8  | Polish | Tests, Docs, Deployment |

**Total**: ~50 endpoints → 15 endpoints MVP

**Dépendances**: Django + DRF + SimpleJWT + Stripe + PostgreSQL + Redis

**Infrastructure**: Docker Compose (4 services)

**Tests**: 80%+ coverage sur auth, 70%+ sur billing

**Prêt pour**: 5 APIs clients qui utiliseront les tokens et introspection
