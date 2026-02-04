# 1. Architecture du Serveur d'Auth Centralisé

## Vue d'ensemble globale

Le serveur d'auth est le cœur du système. Il gère l'authentification OAuth2/OIDC, la facturation, les abonnements et les droits d'accès pour 5 APIs indépendantes (SaaS).

```
┌──────────────────────────────────────────────────────────────────┐
│            AUTH & BILLING HUB (Django + OAuth2)                  │
│                    auth.company.com                              │
├──────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─────────────────┐  ┌──────────────────┐  ┌──────────────────┐│
│  │   Auth Module   │  │  Billing Module  │  │  User Module     ││
│  │                 │  │                  │  │                  ││
│  │ - Login/Signup  │  │ - Subscriptions  │  │ - User Profile   ││
│  │ - JWT/Tokens    │  │ - Stripe intégration  │ - Permissions││
│  │ - OAuth2        │  │ - Plans         │  │ - Roles         ││
│  │ - Sessions      │  │ - Webhooks      │  │ - Organizations  ││
│  └─────────────────┘  └──────────────────┘  └──────────────────┘│
│                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │            Shared Database (PostgreSQL)                     ││
│  │                                                             ││
│  │  - users            - subscriptions     - audit_logs        ││
│  │  - organizations    - products          - tokens           ││
│  │  - oauth2_tokens    - stripe_customers  - permissions      ││
│  │  - roles            - api_keys          - audit_trails     ││
│  └─────────────────────────────────────────────────────────────┘│
│                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │         External Services (Stripe, Email)                  ││
│  │  - Stripe API (Payment processing)                         ││
│  │  - SendGrid/Mailgun (Email notifications)                  ││
│  │  - Sentry (Error tracking)                                 ││
│  └─────────────────────────────────────────────────────────────┘│
└──────────────────────────────────────────────────────────────────┘
                              │
                ┌─────────────┼─────────────┐
                │             │             │
          ┌─────▼─────┐ ┌─────▼─────┐ ┌────▼──────┐
          │  API 1    │ │  API 2    │ │  API 3    │
          │ (SAAS 1)  │ │ (SAAS 2)  │ │ (SAAS 3)  │
          └───────────┘ └───────────┘ └───────────┘
                │             │             │
          (Resource Servers - OAuth2 validation)
```

## Architecture détaillée par couches

### 1. Couche de Transport (API REST)

**Endpoints principaux** :

```
POST   /auth/register/              → Création de compte
POST   /auth/login/                 → Authentification (retourne token)
POST   /auth/refresh/               → Renouvellement du token
POST   /auth/logout/                → Déconnexion
GET    /auth/me/                    → Profil utilisateur + abonnements
POST   /auth/token/introspect/      → Validation de token (pour les APIs)

POST   /billing/subscribe/          → Créer une souscription
GET    /billing/subscriptions/      → Lister les abonnements de l'user
POST   /billing/webhook/stripe/     → Webhook Stripe (événements paiement)
GET    /billing/invoices/           → Historique de facturation

GET    /oauth2/token/               → Endpoint OAuth2 standard (DOT)
GET    /oauth2/authorize/           → Endpoint autorisation OAuth2
POST   /oauth2/token/revoke/        → Revocation de token

POST   /admin/products/             → Créer un produit (SaaS)
POST   /admin/plans/                → Créer un plan tarifaire
```

### 2. Couche Métier (Models Django)

**Relations principales** :

```
User (1) ──┬──(N) Organization
           │       └─(1) Subscription
           │               └─(1) Product (SAAS1, SAAS2, etc.)
           │               └─(1) Plan (basic, pro, enterprise)
           │               └─(1) StripeCustomer
           │
           ├──(N) APIKey
           ├──(N) AuditLog
           ├──(N) Token
           └──(N) Permission

Organization (1) ──(N) Subscription
                 ──(N) User (members)

Product (1) ──(N) Plan
         ──(N) Subscription

StripeCustomer (1) ──(N) Subscription
```

### 3. Couche d'Authentification

**Flux OAuth2** :

```
1. Client (API externe) envoie username/password
   ↓
2. Auth Server valide credentials
   ↓
3. Auth Server génère JWT access token + refresh token
   ↓
4. Client reçoit tokens et les stocke
   ↓
5. Client inclut Bearer token dans chaque requête
   ↓
6. Auth Server valide le token (signature ou introspection)
   ↓
7. Si valide : requête acceptée
   Si expiré : client utilise refresh token
```

**Sécurité** :
- JWT signés avec RS256 (RSA)
- Refresh tokens opaques stockés en DB
- Access tokens avec TTL court (15 min)
- Refresh tokens avec TTL long (7 jours)
- Revocation possible des tokens

### 4. Couche de Facturation (Stripe)

**Cycle de vie d'une souscription** :

```
User crée un compte
   ↓
User choisit un plan (basic/pro/enterprise)
   ↓
Création de Stripe Customer
   ↓
Redirection vers Stripe Checkout (Hosted Session)
   ↓
User paie (ou entre données bancaires)
   ↓
Stripe webhook: "payment_intent.succeeded"
   ↓
Auth Server synchronise: Subscription.is_active = True
   ↓
User a accès à tous les SaaS (selon plan)
```

**Événements Stripe à écouter** :
- `customer.created`
- `customer.subscription.created`
- `customer.subscription.updated`
- `customer.subscription.deleted`
- `invoice.payment_succeeded`
- `invoice.payment_failed`

### 5. Couche de Permissions & Autorisation

**Règles de contrôle d'accès** :

```
User + Token + Product = Authorization

Exemple 1: User A demande accès à SAAS2
  ↓
Auth Server cherche: User A + Product=SAAS2 + Subscription.is_active=True
  ↓
OUI? → Retourne scopes: ['saas2:read', 'saas2:write']
   ↓
API 2 utilise ces scopes pour protéger ses endpoints

Exemple 2: User B a expiré
  ↓
Subscription.expires_at < now()
  ↓
Retourne scopes vides []
  ↓
API refuse accès → redirige vers achat
```

### 6. Séparation des responsabilités

```
┌─ Auth Server (Centralisé)
│  ├─ Gère TOUS les users
│  ├─ Émet tokens JWT/OAuth2
│  ├─ Valide les credentials
│  ├─ Gère les abonnements de TOUS les produits
│  ├─ Intégration avec Stripe
│  └─ Source de vérité pour autorisation
│
├─ API 1 (SAAS 1)
│  ├─ Reçoit token Bearer
│  ├─ Valide la signature du JWT
│  ├─ Extrait les scopes
│  ├─ Protège ses endpoints avec @permission_required('saas1:read')
│  └─ Ne stocke PAS les users, abonnements, etc.
│
├─ API 2, 3, 4, 5
│  └─ Identique à API 1
```

### 7. Flux sécurisé complet

```
1. USER SIGNUP:
   User → POST /auth/register/ (email, password)
   ↓
   Auth Server: hash(password), crée User, crée Organization
   ↓
   Envoie email de confirmation
   ↓
   User valide email
   ↓
   User → GET /billing/subscribe/ (choix du plan)

2. STRIPE CHECKOUT:
   User → POST /billing/subscribe/ (plan_id=PRO)
   ↓
   Auth Server: crée Session Stripe Checkout
   ↓
   User redirigé vers Stripe hosted page
   ↓
   User paie
   ↓
   Stripe webhook → POST /billing/webhook/stripe/
   ↓
   Auth Server: Subscription.is_active = True

3. USER ACCÈDE API:
   User → API 1: GET /data/ + Bearer <token>
   ↓
   API 1: Extrait token, vérifie signature
   ↓
   API 1: Décode payload, lit scopes
   ↓
   Si 'saas1:read' dans scopes → requête acceptée
   Si token expiré → user envoie refresh token au Auth Server
   ↓
   Auth Server: génère nouveau access token
   ↓
   User réessaye avec nouveau token

4. ABONNEMENT EXPIRE:
   Stripe: Subscription a expiré (ou annulation)
   ↓
   Webhook: customer.subscription.deleted
   ↓
   Auth Server: Subscription.is_active = False
   ↓
   Prochaine requête de l'user: token toujours valide (TTL 15 min)
   ↓
   Après expiration du token: refresh échoue (abonnement inactif)
   ↓
   API redirige vers page d'achat
```

## Bases de données impliquées

### Auth Server (PostgreSQL privé)

```
PUBLIC SCHEMA (données partagées):
- auth_user
- auth_group
- auth_permission
- oauth2_provider_*
- users_organization
- users_userprofile
- billing_product
- billing_plan
- billing_subscription
- billing_stripecustomer
- audit_log
- api_key
```

## Déploiement / Infrastructure

```
┌─────────────────────────────────────┐
│         Docker Compose               │
├─────────────────────────────────────┤
│ Service: auth_server (Django)       │
│   - Port: 8000 (interne)           │
│   - Gunicorn + Nginx                │
│   - ENV: production                 │
│                                     │
│ Service: postgres (DB)              │
│   - Port: 5432 (interne)           │
│   - Volume persistant               │
│                                     │
│ Service: redis (cache + sessions)   │
│   - Port: 6379 (interne)           │
│                                     │
│ Service: celery-worker (tâches)     │
│   - Email, webhooks async           │
│                                     │
│ Service: celery-beat (scheduler)    │
│   - Nettoyage tokens expiré        │
│   - Sync Stripe quotidien          │
│                                     │
│ Volume: /data/postgres              │
│ Volume: /data/backups               │
└─────────────────────────────────────┘

External (SaaS external):
├─ Stripe API
├─ SendGrid API
├─ Sentry API
```

## Points critiques de sécurité

1. **Secrets Management** : Les clés Stripe, JWT signing key, etc. → Environment variables, jamais en code
2. **HTTPS partout** : Tous les endpoints doivent être HTTPS
3. **CORS** : Autoriser ONLY les domaines des 5 APIs
4. **Rate limiting** : Protéger `/auth/login/` et `/auth/register/` contre brute force
5. **Token expiration** : Access tokens courts (15 min), refresh tokens longs (7 j)
6. **Audit logging** : Chaque action sensible logged (login, changement abonnement, etc.)
7. **JWT signing** : Utiliser RSA (asymétrique) pour que les APIs puissent valider sans appeler le serveur
8. **Webhook signatures** : Vérifier la signature Stripe sur chaque webhook
