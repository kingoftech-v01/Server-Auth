# 4. Projet Final - Spécifications Complètes du Serveur d'Auth

## Overview

Ce document décrit le serveur d'authentification et facturation centralisé qui sera la source de vérité pour 5 APIs SaaS indépendantes.

**Objectif**: Un utilisateur crée un compte unique, paie une fois, et accède à tous les SaaS auxquels il a souscrit.

## Modules Principaux

### 1. Module Authentification (`apps/auth_api/`)

#### Endpoints

```
POST   /auth/register/              Créer un compte
POST   /auth/email-verify/          Vérifier l'email
POST   /auth/login/                 Connexion (retourne JWT)
POST   /auth/refresh/               Renouveler le token
POST   /auth/logout/                Déconnexion
POST   /auth/password-reset/        Demande reset password
POST   /auth/password-reset-confirm/ Confirmer reset password
GET    /auth/me/                    Profil de l'user connecté
POST   /auth/me/update/             Mettre à jour le profil
POST   /oauth2/token/introspect/    Valider un token (pour les APIs)
```

#### Models

```python
# apps/auth_api/models.py

class RefreshToken(models.Model):
    """Stocke les refresh tokens pour revocation"""
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    token = models.CharField(max_length=500, unique=True)
    token_hash = models.CharField(max_length=64, db_index=True)  # Pour lookup sécurisé
    expires_at = models.DateTimeField()
    is_revoked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used = models.DateTimeField(null=True)
    
    class Meta:
        indexes = [
            models.Index(fields=['token_hash', 'expires_at']),
        ]

class APIKey(models.Model):
    """Clés API pour client authentication (optionnel)"""
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    key = models.CharField(max_length=40, unique=True, db_index=True)
    name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    last_used = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True)

class AuditLog(models.Model):
    """Logs de tous les événements importants"""
    ACTION_CHOICES = [
        ('login', 'Login'),
        ('logout', 'Logout'),
        ('password_reset', 'Password Reset'),
        ('subscription_created', 'Subscription Created'),
        ('subscription_cancelled', 'Subscription Cancelled'),
        ('token_refresh', 'Token Refresh'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=50, choices=ACTION_CHOICES)
    ip_address = models.GenericIPAddressField()
    user_agent = models.TextField()
    data = models.JSONField(default=dict)  # Contexte supplémentaire
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['action', 'created_at']),
        ]
```

#### Serializers

```python
# apps/auth_api/serializers.py

from rest_framework import serializers
from django.contrib.auth import get_user_model

User = get_user_model()

class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(min_length=8, write_only=True)
    password_confirm = serializers.CharField(min_length=8, write_only=True)
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100)
    
    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({'password': 'Passwords do not match'})
        if User.objects.filter(email=attrs['email']).exists():
            raise serializers.ValidationError({'email': 'Email already registered'})
        return attrs
    
    def create(self, validated_data):
        user = User.objects.create_user(
            email=validated_data['email'],
            password=validated_data['password'],
            first_name=validated_data['first_name'],
            last_name=validated_data['last_name'],
            is_active=False
        )
        return user

class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    
    def validate(self, attrs):
        user = User.objects.filter(email=attrs['email']).first()
        if not user or not user.check_password(attrs['password']):
            raise serializers.ValidationError('Invalid credentials')
        if not user.is_active:
            raise serializers.ValidationError('Email not verified')
        return {'user': user}

class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'date_joined']
        read_only_fields = ['id', 'date_joined']
```

#### Views

```python
# apps/auth_api/views.py

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.status import HTTP_201_CREATED, HTTP_400_BAD_REQUEST
from rest_framework_simplejwt.tokens import RefreshToken as SimpleJWTRefreshToken
from django.core.signing import TimestampSigner, BadSignature, SignatureExpired
from .serializers import RegisterSerializer, LoginSerializer, UserProfileSerializer
from .tasks import send_verification_email
from .models import AuditLog

class RegisterView(APIView):
    """Création de compte"""
    
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        user = serializer.save()
        
        # Générer token de confirmation
        signer = TimestampSigner(settings.SECRET_KEY)
        token = signer.sign(str(user.id))
        
        # Task async pour envoyer email
        send_verification_email.delay(user.id, token)
        
        # Audit log
        AuditLog.objects.create(
            user=user,
            action='register',
            ip_address=self.get_client_ip(request),
            user_agent=request.META.get('HTTP_USER_AGENT', '')
        )
        
        return Response({
            'message': 'Verification email sent',
            'user_id': user.id
        }, status=HTTP_201_CREATED)

class EmailVerifyView(APIView):
    """Vérifier l'email"""
    
    def get(self, request):
        token = request.query_params.get('token')
        user_id = request.query_params.get('user_id')
        
        try:
            signer = TimestampSigner(settings.SECRET_KEY)
            signed_user_id = signer.unsign(token, max_age=86400)  # 24h
            
            if str(user_id) != signed_user_id:
                return Response({'error': 'Invalid token'}, status=400)
            
            user = User.objects.get(id=user_id)
            user.is_active = True
            user.save()
            
            AuditLog.objects.create(
                user=user,
                action='email_verified',
                ip_address=self.get_client_ip(request),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
            
            return Response({'message': 'Email verified successfully'})
            
        except (BadSignature, SignatureExpired, User.DoesNotExist):
            return Response({'error': 'Invalid or expired token'}, status=400)

class LoginView(APIView):
    """Connexion"""
    
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        user = serializer.validated_data['user']
        
        # Générer JWT tokens
        refresh = SimpleJWTRefreshToken.for_user(user)
        
        # Récupérer les subscriptions actives
        org = user.organization_set.first()
        subscriptions = org.subscription_set.filter(is_active=True)
        products = [sub.product.code for sub in subscriptions]
        scopes = []
        
        for sub in subscriptions:
            if sub.plan.code == 'basic':
                scopes.extend([f'{sub.product.code.lower()}:read'])
            elif sub.plan.code in ['pro', 'enterprise']:
                scopes.extend([f'{sub.product.code.lower()}:read', f'{sub.product.code.lower()}:write'])
        
        # Ajouter custom claims
        refresh['organization_id'] = str(org.id)
        refresh['products'] = products
        refresh['plan'] = subscriptions.first().plan.code if subscriptions else 'free'
        refresh['scopes'] = scopes
        
        access = refresh.access_token
        access['organization_id'] = str(org.id)
        access['products'] = products
        access['plan'] = subscriptions.first().plan.code if subscriptions else 'free'
        access['scopes'] = scopes
        
        # Audit log
        AuditLog.objects.create(
            user=user,
            action='login',
            ip_address=self.get_client_ip(request),
            user_agent=request.META.get('HTTP_USER_AGENT', '')
        )
        
        return Response({
            'access_token': str(access),
            'refresh_token': str(refresh),
            'token_type': 'Bearer',
            'expires_in': 900,
            'user': UserProfileSerializer(user).data
        })

class RefreshTokenView(APIView):
    """Renouveler le token"""
    
    def post(self, request):
        refresh_token = request.data.get('refresh_token')
        
        try:
            refresh = SimpleJWTRefreshToken(refresh_token)
            
            # Vérifier que l'abonnement est toujours actif
            org_id = refresh.get('organization_id')
            subscriptions = Subscription.objects.filter(
                organization_id=org_id,
                is_active=True,
                expires_at__gt=now()
            )
            
            if not subscriptions.exists():
                return Response({'error': 'Subscription expired'}, status=403)
            
            # Générer nouveau access token
            access = refresh.access_token
            
            return Response({
                'access_token': str(access),
                'refresh_token': str(refresh),
                'token_type': 'Bearer',
                'expires_in': 900
            })
            
        except Exception as e:
            return Response({'error': str(e)}, status=401)

class UserProfileView(APIView):
    """Profil utilisateur"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        serializer = UserProfileSerializer(request.user)
        return Response(serializer.data)
    
    def put(self, request):
        serializer = UserProfileSerializer(
            request.user,
            data=request.data,
            partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

class TokenIntrospectView(APIView):
    """OAuth2 introspection endpoint (pour les APIs)"""
    
    def post(self, request):
        token_str = request.data.get('token')
        
        try:
            # Décoder et vérifier signature
            payload = jwt.decode(
                token_str,
                settings.JWT_PUBLIC_KEY,
                algorithms=['RS256']
            )
            
            # Vérifier abonnement dans cache ou DB
            org_id = payload.get('organization_id')
            cache_key = f'subscription:{org_id}'
            has_active_sub = cache.get(cache_key)
            
            if has_active_sub is None:
                has_active_sub = Subscription.objects.filter(
                    organization_id=org_id,
                    is_active=True,
                    expires_at__gt=now()
                ).exists()
                cache.set(cache_key, has_active_sub, 3600)  # Cache 1h
            
            if not has_active_sub:
                return Response({'active': False})
            
            return Response({
                'active': True,
                'scope': ' '.join(payload.get('scopes', [])),
                'sub': payload.get('sub'),
                'organization_id': org_id,
                'products': payload.get('products', []),
                'plan': payload.get('plan', 'free'),
                'exp': payload.get('exp'),
                'iat': payload.get('iat'),
            })
            
        except jwt.ExpiredSignatureError:
            return Response({'active': False})
        except jwt.InvalidTokenError:
            return Response({'active': False})
    
    def get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip
```

### 2. Module Facturation (`apps/billing/`)

#### Endpoints

```
POST   /billing/plans/                Lister tous les plans
GET    /billing/plans/{id}/           Détails d'un plan
POST   /billing/subscribe/            Créer une souscription (Stripe)
GET    /billing/subscriptions/        Lister mes abonnements
GET    /billing/subscriptions/{id}/   Détails d'un abonnement
POST   /billing/subscriptions/{id}/cancel/  Annuler un abonnement
GET    /billing/invoices/             Historique de facturation
POST   /billing/webhook/stripe/       Webhook Stripe (secret)
POST   /billing/billing-portal/       Link vers Stripe Customer Portal
```

#### Models

```python
# apps/billing/models.py

class Product(models.Model):
    """Représente un SaaS (ex: SAAS1, SAAS2)"""
    code = models.CharField(max_length=50, unique=True)  # 'SAAS1', 'SAAS2', etc.
    name = models.CharField(max_length=100)
    description = models.TextField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Plan(models.Model):
    """Plans tarifaires"""
    INTERVAL_CHOICES = [
        ('month', 'Monthly'),
        ('year', 'Yearly'),
    ]
    
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    code = models.CharField(max_length=50)  # 'BASIC', 'PRO', 'ENTERPRISE'
    name = models.CharField(max_length=100)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='USD')
    interval = models.CharField(max_length=10, choices=INTERVAL_CHOICES, default='month')
    features = models.JSONField(default=list)  # ['feature1', 'feature2']
    stripe_price_id = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['product', 'code']

class StripeCustomer(models.Model):
    """Lien vers Stripe customer"""
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    stripe_customer_id = models.CharField(max_length=255, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Subscription(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('active', 'Active'),
        ('past_due', 'Past Due'),
        ('cancelled', 'Cancelled'),
        ('expired', 'Expired'),
    ]
    
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT)
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    is_active = models.BooleanField(default=False)
    
    stripe_subscription_id = models.CharField(max_length=255, blank=True, unique=True)
    stripe_customer_id = models.CharField(max_length=255, blank=True)
    stripe_session_id = models.CharField(max_length=255, blank=True)
    
    started_at = models.DateTimeField(null=True)
    current_period_start = models.DateTimeField(null=True)
    current_period_end = models.DateTimeField(null=True)
    expires_at = models.DateTimeField(null=True)
    cancelled_at = models.DateTimeField(null=True)
    
    auto_renew = models.BooleanField(default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = ['organization', 'product']
        indexes = [
            models.Index(fields=['organization', 'is_active']),
            models.Index(fields=['status', 'expires_at']),
            models.Index(fields=['stripe_subscription_id']),
        ]

class Invoice(models.Model):
    """Factures"""
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    subscription = models.ForeignKey(Subscription, on_delete=models.SET_NULL, null=True)
    
    stripe_invoice_id = models.CharField(max_length=255, unique=True)
    stripe_pdf_url = models.URLField(blank=True)
    
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='USD')
    status = models.CharField(max_length=20)  # 'paid', 'draft', 'open'
    
    period_start = models.DateTimeField()
    period_end = models.DateTimeField()
    
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True)
```

#### Serializers

```python
# apps/billing/serializers.py

class PlanSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name', read_only=True)
    
    class Meta:
        model = Plan
        fields = ['id', 'code', 'name', 'description', 'price', 'currency', 
                  'interval', 'features', 'product_name']

class SubscriptionSerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source='plan.name', read_only=True)
    product_name = serializers.CharField(source='product.name', read_only=True)
    
    class Meta:
        model = Subscription
        fields = ['id', 'product_name', 'plan_name', 'status', 'is_active',
                  'started_at', 'current_period_end', 'expires_at', 'created_at']
        read_only_fields = fields

class InvoiceSerializer(serializers.ModelSerializer):
    subscription_product = serializers.CharField(source='subscription.product.name', read_only=True)
    
    class Meta:
        model = Invoice
        fields = ['id', 'stripe_pdf_url', 'amount', 'currency', 'status',
                  'period_start', 'period_end', 'subscription_product', 'paid_at']
        read_only_fields = fields
```

#### Views

```python
# apps/billing/views.py

import stripe
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
from django.core.cache import cache
from django.utils.timezone import now
from .models import Plan, Subscription, Invoice, StripeCustomer, Product
from .serializers import PlanSerializer, SubscriptionSerializer, InvoiceSerializer
from .stripe_handlers import handle_subscription_created, handle_subscription_deleted
from .tasks import send_subscription_confirmation_email

stripe.api_key = settings.STRIPE_SECRET_KEY

class PlansListView(APIView):
    """Lister tous les plans"""
    
    def get(self, request):
        plans = Plan.objects.filter(is_active=True).select_related('product')
        serializer = PlanSerializer(plans, many=True)
        return Response(serializer.data)

class SubscribeView(APIView):
    """Créer une souscription Stripe"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        plan_id = request.data.get('plan_id')
        
        try:
            plan = Plan.objects.get(id=plan_id)
        except Plan.DoesNotExist:
            return Response({'error': 'Plan not found'}, status=404)
        
        org = request.user.organization_set.first()
        
        # Vérifier si déjà abonné à ce produit
        existing = Subscription.objects.filter(
            organization=org,
            product=plan.product,
            is_active=True
        ).first()
        
        if existing:
            return Response({'error': f'Already subscribed to {plan.product.name}'}, status=400)
        
        # Créer subscription temporaire
        subscription = Subscription.objects.create(
            organization=org,
            product=plan.product,
            plan=plan,
            status='pending',
            is_active=False
        )
        
        # Créer Stripe Checkout Session
        try:
            stripe_session = stripe.checkout.Session.create(
                payment_method_types=['card'],
                line_items=[
                    {
                        'price_data': {
                            'currency': plan.currency.lower(),
                            'product_data': {
                                'name': f'{plan.product.name} - {plan.name}',
                                'description': plan.description,
                            },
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
                success_url=f"{settings.FRONTEND_URL}/billing/success?session_id={{CHECKOUT_SESSION_ID}}",
                cancel_url=f"{settings.FRONTEND_URL}/billing/cancel",
                customer_email=request.user.email,
                client_reference_id=str(subscription.id),
                metadata={
                    'user_id': str(request.user.id),
                    'organization_id': str(org.id),
                    'subscription_id': str(subscription.id),
                    'product': plan.product.code
                }
            )
            
            subscription.stripe_session_id = stripe_session.id
            subscription.save()
            
            return Response({
                'checkout_url': stripe_session.url,
                'session_id': stripe_session.id
            })
            
        except stripe.error.StripeError as e:
            subscription.delete()
            return Response({'error': str(e)}, status=400)

class SubscriptionsListView(APIView):
    """Lister les abonnements de l'utilisateur"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        org = request.user.organization_set.first()
        subscriptions = Subscription.objects.filter(
            organization=org
        ).select_related('plan', 'product')
        
        serializer = SubscriptionSerializer(subscriptions, many=True)
        return Response(serializer.data)

class SubscriptionDetailView(APIView):
    """Détails d'un abonnement"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request, subscription_id):
        try:
            subscription = Subscription.objects.get(
                id=subscription_id,
                organization__owner=request.user
            )
        except Subscription.DoesNotExist:
            return Response({'error': 'Not found'}, status=404)
        
        serializer = SubscriptionSerializer(subscription)
        return Response(serializer.data)

class CancelSubscriptionView(APIView):
    """Annuler un abonnement"""
    permission_classes = [IsAuthenticated]
    
    def post(self, request, subscription_id):
        try:
            subscription = Subscription.objects.get(
                id=subscription_id,
                organization__owner=request.user
            )
        except Subscription.DoesNotExist:
            return Response({'error': 'Not found'}, status=404)
        
        if not subscription.stripe_subscription_id:
            return Response({'error': 'No Stripe subscription'}, status=400)
        
        try:
            stripe.Subscription.delete(subscription.stripe_subscription_id)
            subscription.status = 'cancelled'
            subscription.cancelled_at = now()
            subscription.auto_renew = False
            subscription.save()
            
            return Response({'message': 'Subscription cancelled'})
        
        except stripe.error.StripeError as e:
            return Response({'error': str(e)}, status=400)

class InvoicesListView(APIView):
    """Lister les factures"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        org = request.user.organization_set.first()
        invoices = Invoice.objects.filter(organization=org).order_by('-created_at')
        
        serializer = InvoiceSerializer(invoices, many=True)
        return Response(serializer.data)

@csrf_exempt
def stripe_webhook(request):
    """Webhook Stripe - Gérer les événements"""
    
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
    
    event_type = event['type']
    
    try:
        if event_type == 'customer.subscription.created':
            handle_subscription_created(event['data']['object'])
        
        elif event_type == 'customer.subscription.updated':
            handle_subscription_updated(event['data']['object'])
        
        elif event_type == 'customer.subscription.deleted':
            handle_subscription_deleted(event['data']['object'])
        
        elif event_type == 'invoice.payment_succeeded':
            handle_invoice_payment_succeeded(event['data']['object'])
        
        elif event_type == 'invoice.payment_failed':
            handle_invoice_payment_failed(event['data']['object'])
        
        return JsonResponse({'status': 'success'})
    
    except Exception as e:
        import sentry_sdk
        sentry_sdk.capture_exception(e)
        return JsonResponse({'error': str(e)}, status=500)
```

### 3. Module Utilisateurs (`apps/users/`)

#### Models

```python
# apps/users/models.py

from django.contrib.auth.models import AbstractUser

class User(AbstractUser):
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)
    is_email_verified = models.BooleanField(default=False)
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']
    
    class Meta:
        ordering = ['-date_joined']
        indexes = [
            models.Index(fields=['email']),
        ]

class Organization(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    logo = models.URLField(blank=True)
    website = models.URLField(blank=True)
    members = models.ManyToManyField(User, related_name='organizations_member')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
```

## Tâches Asynchrones (Celery)

```python
# apps/billing/tasks.py

from celery import shared_task
from django.utils.timezone import now
from .models import Subscription, Product
from apps.auth_api.tasks import send_email

@shared_task
def check_subscription_expiry():
    """Chaque jour: vérifier les abonnements expirés"""
    expired = Subscription.objects.filter(
        expires_at__lte=now(),
        is_active=True
    ).update(is_active=False, status='expired')
    
    return f'Marked {expired} subscriptions as expired'

@shared_task
def sync_stripe_subscriptions():
    """Toutes les 4h: synchroniser avec Stripe"""
    import stripe
    
    subscriptions = Subscription.objects.filter(
        stripe_subscription_id__isnull=False,
        is_active=True
    )
    
    for sub in subscriptions:
        try:
            stripe_sub = stripe.Subscription.retrieve(sub.stripe_subscription_id)
            
            # Mettre à jour
            sub.status = stripe_sub.status
            sub.current_period_start = datetime.fromtimestamp(stripe_sub.current_period_start)
            sub.current_period_end = datetime.fromtimestamp(stripe_sub.current_period_end)
            sub.save()
            
        except Exception as e:
            logger.error(f'Sync failed for {sub.id}: {e}')
    
    return f'Synced {subscriptions.count()} subscriptions'

@shared_task
def send_subscription_confirmation_email(subscription_id):
    """Envoyer email de confirmation"""
    from .models import Subscription
    from django.core.mail import send_mail
    
    try:
        subscription = Subscription.objects.get(id=subscription_id)
        user = subscription.organization.owner
        
        send_mail(
            f'Welcome to {subscription.product.name}',
            f'Your subscription to {subscription.plan.name} is now active!',
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            html_message=f'<h1>Welcome!</h1><p>Your {subscription.plan.name} plan is active.</p>'
        )
    except Subscription.DoesNotExist:
        pass
```

## Tests

```python
# tests/test_auth.py

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from factory import Factory, SubFactory, Faker

User = get_user_model()

class UserFactory(Factory):
    class Meta:
        model = User
    
    email = Faker('email')
    first_name = Faker('first_name')
    last_name = Faker('last_name')
    password = 'testpass123'

@pytest.mark.django_db
class TestRegister:
    def setup_method(self):
        self.client = APIClient()
    
    def test_register_success(self):
        response = self.client.post('/auth/register/', {
            'email': 'test@example.com',
            'password': 'TestPass123!',
            'password_confirm': 'TestPass123!',
            'first_name': 'Test',
            'last_name': 'User'
        })
        
        assert response.status_code == 201
        assert User.objects.filter(email='test@example.com').exists()

@pytest.mark.django_db
class TestLogin:
    def setup_method(self):
        self.client = APIClient()
        self.user = UserFactory()
        self.user.set_password('testpass123')
        self.user.is_active = True
        self.user.save()
    
    def test_login_success(self):
        response = self.client.post('/auth/login/', {
            'email': self.user.email,
            'password': 'testpass123'
        })
        
        assert response.status_code == 200
        assert 'access_token' in response.json()
```

## Déploiement

Le serveur d'auth est déployé via Docker Compose avec PostgreSQL, Redis, Celery Worker et Celery Beat.

Voir document 3 pour la configuration Docker complète.
