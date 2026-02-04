# 2. Logique Métier et Flux d'Exécution

## 1. Inscription et Création de Compte

### Flow complet

```
1. Client POST /auth/register/
   Payload: { email, password, first_name, last_name }

2. Validation
   - Email valide?
   - Pas déjà en DB?
   - Password assez fort (min 8 chars, mixte)?
   
3. Hash du password avec PBKDF2 (Django default)

4. Créer l'objet User
   - user.email = email
   - user.set_password(password)
   - user.is_active = False (attend confirmation email)

5. Créer une Organization liée à cet user
   - organization.name = f"{first_name}'s Workspace"
   - organization.owner = user

6. Générer token de confirmation email
   - Token: signing.TimestampSigner(settings.SECRET_KEY).sign(user.id)
   - Valide 24h

7. Envoyer email async (Celery)
   - Subject: "Confirmez votre email"
   - Body: Link vers /auth/verify-email/?token=XXX&user_id=YYY

8. Répondre au client
   - Status: 201 Created
   - Body: { message: "Email de confirmation envoyé" }
```

### Code logique simplifié

```python
from django.core.signing import TimestampSigner
from django.contrib.auth import get_user_model

User = get_user_model()

class RegisterView(APIView):
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        # Créer user
        user = User.objects.create_user(
            email=serializer.validated_data['email'],
            password=serializer.validated_data['password'],
            first_name=serializer.validated_data['first_name']
        )
        user.is_active = False
        user.save()
        
        # Créer organization
        Organization.objects.create(
            name=f"{user.first_name}'s Workspace",
            owner=user
        )
        
        # Générer token de confirmation
        signer = TimestampSigner(settings.SECRET_KEY)
        token = signer.sign(str(user.id))
        
        # Task async
        send_verification_email.delay(user.id, token)
        
        return Response({'status': 'created'}, status=201)
```

## 2. Login et Génération de Tokens OAuth2

### Flow complet

```
1. Client POST /auth/login/
   Payload: { email, password }

2. Validation
   - User existe avec cet email?
   - Password correct? (timing-safe comparison)

3. Vérifier User.is_active
   - Si False: retourner 403 Forbidden + "Email non vérifié"

4. Générer JWT Access Token
   Payload:
   {
     "sub": "user_id_123",                    # Subject (user ID)
     "email": "user@example.com",
     "organization_id": "org_456",
     "products": ["SAAS1", "SAAS3"],         # Products auxquels il a accès
     "scopes": ["saas1:read", "saas3:write"],
     "plan": "pro",
     "exp": now + 15 minutes,
     "iat": now
   }
   
   Signature: RS256 (RSA private key du serveur Auth)

5. Générer Refresh Token
   - Créer une nouvelle instance RefreshToken en DB
   - Valide 7 jours
   - Stocker hashedValue en DB, retourner le plaintext au client

6. Optionnel: Envoyer webhook à Sentry
   - Log: User login successful

7. Répondre au client
   Status: 200 OK
   {
     "access_token": "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9...",
     "refresh_token": "refresh_7a9d8c2e1f4b...",
     "token_type": "Bearer",
     "expires_in": 900,                    # 15 minutes en secondes
     "user": {
       "id": "user_123",
       "email": "user@example.com",
       "organization": "org_456"
     }
   }
```

### Code logique

```python
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

class LoginView(APIView):
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        user = serializer.validated_data['user']
        
        # Générer JWT tokens
        refresh = RefreshToken.for_user(user)
        
        # Ajouter custom claims au token
        org = user.organization_set.first()
        subscriptions = org.subscription_set.filter(is_active=True)
        products = [sub.product.code for sub in subscriptions]
        
        refresh['organization_id'] = str(org.id)
        refresh['products'] = products
        refresh['plan'] = subscriptions.first().plan if subscriptions else 'free'
        
        access = refresh.access_token
        access['organization_id'] = str(org.id)
        access['products'] = products
        
        return Response({
            'access_token': str(access),
            'refresh_token': str(refresh),
            'token_type': 'Bearer',
            'expires_in': 900
        })
```

## 3. Refresh Token

### Flow complet

```
1. Client a un access token expiré
   - Tente une requête, reçoit 401 Unauthorized

2. Client POST /auth/refresh/
   Payload: { refresh_token: "refresh_xxx" }

3. Auth Server vérifie
   - Token existe en DB?
   - Pas expiré?
   - User toujours actif?
   - Subscription toujours active?

4. Si tout OK
   - Générer nouveau access token
   - Optionnel: Générer nouveau refresh token (rotation)

5. Si problème
   - Subscription expirée: retourner 403 Forbidden
   - Token invalide: retourner 401 Unauthorized

6. Répondre
   {
     "access_token": "eyJhbGciOi...",
     "refresh_token": "refresh_yyy",    # Nouveau si rotation
     "token_type": "Bearer",
     "expires_in": 900
   }
```

### Code logique

```python
class RefreshTokenView(APIView):
    def post(self, request):
        refresh_token_str = request.data.get('refresh_token')
        
        try:
            refresh = RefreshToken(refresh_token_str)
            
            # Vérifier abonnement toujours actif
            user = refresh['user_id']
            org_id = refresh.get('organization_id')
            
            subscriptions = Subscription.objects.filter(
                organization_id=org_id,
                is_active=True
            )
            
            if not subscriptions.exists():
                return Response(
                    {'error': 'Subscription expired'},
                    status=403
                )
            
            # Générer nouveau access token
            access = refresh.access_token
            
            return Response({
                'access_token': str(access),
                'refresh_token': str(refresh),
                'expires_in': 900
            })
            
        except TokenError as e:
            return Response({'error': str(e)}, status=401)
```

## 4. Création d'une Souscription (Stripe Checkout)

### Flow complet

```
1. User accède au page de souscription
   GET /billing/plans/
   ↓
   Auth Server retourne tous les plans disponibles

2. User choisit un plan
   POST /billing/subscribe/
   Payload: { plan_id: "PLAN_PRO_MONTHLY" }

3. Auth Server valide
   - Plan existe?
   - User n'a pas déjà un abonnement actif pour ce produit?

4. Créer une Subscription temporaire (pending_payment)
   subscription.status = "pending"
   subscription.stripe_session_id = None (sera défini après Stripe)

5. Créer Stripe Checkout Session
   stripe.checkout.Session.create(
     payment_method_types=['card'],
     line_items=[
       {
         'price_data': {
           'currency': 'usd',
           'product_data': {'name': 'PRO Plan'},
           'unit_amount': 9900,  # $99.00
           'recurring': {
             'interval': 'month',
             'interval_count': 1
           }
         },
         'quantity': 1
       }
     ],
     mode='subscription',
     success_url='https://saas1.com/checkout/success?session_id={CHECKOUT_SESSION_ID}',
     cancel_url='https://saas1.com/checkout/cancel',
     customer_email=user.email,
     client_reference_id=str(subscription.id),  # Lier à notre subscription
     metadata={
       'user_id': str(user.id),
       'organization_id': str(org.id),
       'product': 'SAAS1'
     }
   )

6. Retourner au client
   {
     "checkout_url": "https://checkout.stripe.com/..."
   }

7. User redirigé vers Stripe
   - Paie sa carte
   - Stripe créé un Stripe Customer
   - Stripe créé une Stripe Subscription

8. Stripe envoie webhook
   → POST /billing/webhook/stripe/
   Event type: "customer.subscription.created"
   Payload inclut: subscription.id (Stripe), customer.id (Stripe)

9. Auth Server traite le webhook
   - Vérifier signature du webhook
   - Chercher la Subscription correspondante (via client_reference_id)
   - Mise à jour:
     subscription.stripe_subscription_id = stripe_sub_id
     subscription.stripe_customer_id = stripe_customer_id
     subscription.status = "active"
     subscription.is_active = True
     subscription.started_at = now()
     subscription.current_period_end = from Stripe

10. Envoyer email de confirmation
    "Bienvenue, votre abonnement est actif"
```

### Code logique

```python
from django_stripe import models as stripe_models
import stripe

class SubscribeView(APIView):
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        serializer = SubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        plan = Plan.objects.get(id=serializer.validated_data['plan_id'])
        org = request.user.organization_set.first()
        
        # Créer Subscription temporaire
        subscription = Subscription.objects.create(
            organization=org,
            product=plan.product,
            plan=plan,
            status='pending',
            is_active=False
        )
        
        # Créer Stripe Session
        stripe_session = stripe.checkout.Session.create(
            payment_method_types=['card'],
            line_items=[
                {
                    'price_data': {
                        'currency': 'usd',
                        'product_data': {'name': plan.name},
                        'unit_amount': int(plan.price * 100),
                        'recurring': {
                            'interval': plan.interval,
                            'interval_count': 1
                        }
                    },
                    'quantity': 1
                }
            ],
            mode='subscription',
            success_url=f"{settings.FRONTEND_URL}/success",
            cancel_url=f"{settings.FRONTEND_URL}/cancel",
            customer_email=request.user.email,
            client_reference_id=str(subscription.id),
            metadata={
                'user_id': str(request.user.id),
                'organization_id': str(org.id),
                'product': plan.product.code
            }
        )
        
        subscription.stripe_session_id = stripe_session.id
        subscription.save()
        
        return Response({
            'checkout_url': stripe_session.url
        })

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
    except ValueError:
        return JsonResponse({'error': 'Invalid payload'}, status=400)
    except stripe.error.SignatureVerificationError:
        return JsonResponse({'error': 'Invalid signature'}, status=400)
    
    if event['type'] == 'customer.subscription.created':
        stripe_sub_id = event['data']['object']['id']
        stripe_customer_id = event['data']['object']['customer']
        metadata = event['data']['object']['metadata']
        
        # Trouver la Subscription locale
        subscription = Subscription.objects.get(
            id=metadata['subscription_id']  # Stocké en client_reference_id
        )
        
        # Mettre à jour
        subscription.stripe_subscription_id = stripe_sub_id
        subscription.stripe_customer_id = stripe_customer_id
        subscription.status = 'active'
        subscription.is_active = True
        subscription.started_at = now()
        subscription.save()
        
        # Email async
        send_welcome_email.delay(subscription.organization.user.id)
        
        return JsonResponse({'status': 'success'})
```

## 5. Introspection de Token (pour les APIs)

### Flow complet

```
1. API externe reçoit: Bearer eyJhbGci...

2. API appelle: POST /oauth2/token/introspect/
   Header: Authorization: Basic base64(client_id:client_secret)
   Payload: { token: "eyJhbGci..." }

3. Auth Server valide
   - Signature du JWT valide?
   - Token pas expiré?
   - Subscription toujours active?

4. Répondre
   {
     "active": true,
     "scope": "saas1:read saas1:write",
     "client_id": "api1",
     "username": "user@example.com",
     "token_type": "Bearer",
     "exp": 1234567890,
     "iat": 1234567000,
     "sub": "user_id_123",
     "organization_id": "org_456",
     "products": ["SAAS1"],
     "plan": "pro"
   }

   OR si token invalide:
   {
     "active": false
   }
```

### Code logique

```python
class TokenIntrospectView(APIView):
    authentication_classes = [ClientBasicAuthentication]
    
    def post(self, request):
        token_str = request.data.get('token')
        
        try:
            # Décoder et vérifier signature
            payload = jwt.decode(
                token_str,
                settings.JWT_PUBLIC_KEY,
                algorithms=['RS256']
            )
            
            # Vérifier si actif en DB
            user_id = payload.get('sub')
            org_id = payload.get('organization_id')
            
            # Vérifier Subscription
            has_active_sub = Subscription.objects.filter(
                organization_id=org_id,
                is_active=True,
                expires_at__gt=now()
            ).exists()
            
            if not has_active_sub:
                return Response({'active': False})
            
            return Response({
                'active': True,
                'scope': ' '.join(payload.get('scopes', [])),
                'client_id': 'api',
                'username': payload.get('email'),
                'token_type': 'Bearer',
                'exp': payload.get('exp'),
                'iat': payload.get('iat'),
                'sub': payload.get('sub'),
                'organization_id': org_id,
                'products': payload.get('products', []),
                'plan': payload.get('plan', 'free')
            })
            
        except jwt.ExpiredSignatureError:
            return Response({'active': False})
        except jwt.InvalidTokenError:
            return Response({'active': False})
```

## 6. Cycle de Vie d'une Souscription

### Expiration

```
Subscription.current_period_end = "2026-02-13"
Subscription.is_active = True

À chaque jour:
- Celery-beat check: subscriptions expirant bientôt
- Si expires_at < now():
  * Subscription.is_active = False
  * Envoyer email: "Votre abonnement a expiré"
  * Prochaine tentative d'accès: refresh token échoue
```

### Annulation

```
1. User POST /billing/subscriptions/{id}/cancel/

2. Auth Server valide ownership

3. Appeler Stripe API
   stripe.Subscription.delete(stripe_subscription_id)

4. Stripe envoie webhook
   Event: "customer.subscription.deleted"

5. Auth Server reçoit
   Subscription.is_active = False
   Subscription.cancelled_at = now()
   Subscription.status = 'cancelled'

6. Envoyer email
   "Abonnement annulé"
```

### Renouvellement

```
Stripe gère automatiquement via recurring subscription
À la date de renouvellement:
- Stripe tente de charger la carte
- Webhook: "customer.subscription.updated"
- Auth Server met à jour: current_period_end
```

## 7. Gestion des Droits et Scopes

### Calcul des Scopes

```
User → Organization → Subscription(s)

Pour user_id=123:

1. Chercher toutes les subscriptions actives
   org = user.organization_set.first()
   active_subs = org.subscription_set.filter(is_active=True)

2. Pour chaque subscription:
   - product.code = "SAAS1" → scopes = ["saas1:read", "saas1:write"]
   - product.code = "SAAS2" → scopes = ["saas2:read", "saas2:write"]

3. Plan peut aussi influencer:
   - Plan "basic" → scopes = ["saas1:read"]  (read only)
   - Plan "pro" → scopes = ["saas1:read", "saas1:write"]

4. Final scopes = union of all product scopes

Exemple:
{
  "scopes": ["saas1:read", "saas1:write", "saas3:read"],
  "products": ["SAAS1", "SAAS3"],
  "plan": "pro"
}
```

### Utilisation côté APIs

```python
# Sur API 1
@permission_required('saas1:read')
def get_data(request):
    pass

@permission_required('saas1:write')
def create_data(request):
    pass

# Le décorateur utilise les scopes du JWT
def permission_required(required_scope):
    def decorator(view_func):
        def wrapper(request, *args, **kwargs):
            scopes = request.auth.get('scopes', [])
            if required_scope not in scopes:
                return Response({'error': 'Forbidden'}, status=403)
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator
```
