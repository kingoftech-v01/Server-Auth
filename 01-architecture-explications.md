# 1. Architecture du Serveur d'Auth - Explications et Logique

## Vue d'ensemble conceptuelle

Le serveur d'auth est le **cœur du système** qui gère 3 responsabilités critiques :

1. **Authentification centralisée** : Un seul point d'entrée pour tous les utilisateurs
2. **Gestion des abonnements** : Source de vérité unique pour tous les produits
3. **Autorisation distribuée** : Les 5 APIs valident les tokens sans appeler le serveur

## Principes d'architecture

### 1. Séparation des préoccupations

**Le serveur Auth NE DOIT PAS** :
- Stocker les données métier des APIs (ex: données utilisateur dans SAAS1, SAAS2)
- Implémenter la logique métier de chaque produit
- Gérer les caches locaux aux APIs

**Le serveur Auth DOIT** :
- Gérer les identités globales (User)
- Gérer les abonnements (Subscription)
- Émettre les tokens (JWT)
- Valider les tokens (introspection)

**Les 5 APIs DOIVENT** :
- Stocker UNIQUEMENT leurs données métier
- Valider les tokens localement (signature JWT)
- Accepter les scopes comme règles d'accès

### 2. Flux de données global

```
┌─────────────────────────────────────────────────────────────┐
│ Utilisateur crée un compte                                  │
│ → Email verification                                        │
│ → Account activé                                            │
└──────────────────┬──────────────────────────────────────────┘
                   │
┌──────────────────▼──────────────────────────────────────────┐
│ Auth Server stocke : User + Organization                    │
│ État : "compte actif, pas d'abonnement"                     │
└──────────────────┬──────────────────────────────────────────┘
                   │
┌──────────────────▼──────────────────────────────────────────┐
│ User choisit un plan (ex: SAAS1 PRO)                        │
│ → Redirigé vers Stripe Checkout                             │
│ → Paie la carte bancaire                                    │
└──────────────────┬──────────────────────────────────────────┘
                   │
┌──────────────────▼──────────────────────────────────────────┐
│ Stripe envoie webhook : "subscription.created"              │
│ → Auth Server crée Subscription                             │
│ → is_active = TRUE                                          │
│ → Stripe ID stocké                                          │
└──────────────────┬──────────────────────────────────────────┘
                   │
┌──────────────────▼──────────────────────────────────────────┐
│ User demande un JWT (login)                                 │
│ → Auth Server crée token avec :                             │
│    - user_id                                                │
│    - products = ["SAAS1"]  (basé sur subscriptions actives)│
│    - scopes = ["saas1:read", "saas1:write"]               │
│    - exp = 15 minutes                                       │
└──────────────────┬──────────────────────────────────────────┘
                   │
┌──────────────────▼──────────────────────────────────────────┐
│ User va sur SAAS1 avec : Bearer JWT_TOKEN                  │
│ SAAS1 API :                                                 │
│ 1. Extrait le JWT (pas d'appel au serveur auth)           │
│ 2. Vérifie signature (clé publique du serveur auth)        │
│ 3. Lit les scopes                                          │
│ 4. Accepte ou refuse la requête                            │
└─────────────────────────────────────────────────────────────┘
```

### 3. Responsabilité des modèles

**User** : Identité globale
- Email unique
- Password hashé
- Metadata (first_name, last_name)
- État (is_active, is_email_verified)

**Organization** : Conteneur des subscriptions
- Owner (lien au User)
- Name (workspace)
- Plusieurs Subscriptions possibles

**Subscription** : Lie un utilisateur à un produit + plan
- organization_id
- product_id (SAAS1, SAAS2, etc.)
- plan_id (basic, pro, enterprise)
- status (pending, active, cancelled)
- is_active (TRUE = l'utilisateur a accès)
- stripe_subscription_id (pour synchronisation)

**Product** : Représente un SaaS
- code ("SAAS1", "SAAS2")
- name ("HR Management", "Analytics", etc.)

**Plan** : Niveau de service
- code ("BASIC", "PRO", "ENTERPRISE")
- price
- features (JSON list)
- stripe_price_id (pour Stripe)

### 4. Routage logique des endpoints

**Endpoints "publics" (pas d'auth requis)** :
- POST /auth/register/
- POST /auth/login/
- POST /auth/password-reset/

**Endpoints "auth requis" (utilisateur connecté)** :
- GET /auth/me/
- POST /auth/logout/
- GET /billing/plans/
- POST /billing/subscribe/
- GET /billing/subscriptions/

**Endpoints "machine-à-machine" (pour les APIs)** :
- POST /oauth2/token/introspect/ (validation de token)
- Authentification : Basic Auth (client_id:client_secret) ou Bearer token

**Endpoints "admin" (protégés)** :
- POST /admin/products/
- POST /admin/plans/
- GET /admin/subscriptions/

## Logique métier des principaux flux

### Flux 1 : Inscription

```
Utilisateur envoie : email, password, first_name, last_name
        ↓
Auth Server valide :
  - Email n'existe pas déjà ?
  - Password assez fort ? (min 8 chars, lettres + chiffres)
  - Email au format correct ?
        ↓
Si validé :
  - Hash le password (PBKDF2 ou Argon2)
  - Crée User avec is_active = FALSE
  - Crée Organization vide
  - Génère token de confirmation (valide 24h)
  - Envoie email ASYNC
        ↓
Retour : 201 Created + "Check your email"
        ↓
User clique le lien email :
  - Valide le token signé
  - Signe le User : is_active = TRUE
  - Peut maintenant se connecter
```

**Obligations** :
- Password JAMAIS en plaintext (toujours hashé)
- Email verification OBLIGATOIRE (pas d'accès sans)
- Lien de vérification expire après 24h
- Rate limit sur les tentatives de register

### Flux 2 : Connexion et génération de JWT

```
Utilisateur envoie : email, password
        ↓
Auth Server valide :
  - User existe ?
  - Password correct ? (timing-safe comparison)
  - User.is_active = TRUE ?
  - User.is_email_verified = TRUE ?
        ↓
Si validé :
  - Crée JWT access token (15 min d'expiration)
  - Crée JWT refresh token (7 jours d'expiration)
  - Recherche toutes les Subscriptions actives
  - Ajoute claims custom au JWT :
    {
      "user_id": "xyz",
      "email": "user@example.com",
      "products": ["SAAS1", "SAAS3"],
      "scopes": ["saas1:read", "saas1:write", "saas3:read"],
      "exp": 1234567890,
      "iat": 1234566990
    }
        ↓
Retour : 200 OK + access_token + refresh_token
```

**Obligations** :
- Jamais retourner le password en réponse
- Vérifier is_email_verified (email doit être validé)
- JWT DOIT être signés (RS256 avec clé privée du serveur)
- Access tokens courts (15 min max)
- Refresh tokens séparés du access token

### Flux 3 : Refresh token

```
Access token expiré (401 Unauthorized)
        ↓
Client envoie : refresh_token
        ↓
Auth Server valide :
  - Refresh token existe en DB ?
  - Pas expiré (7 jours) ?
  - User.is_active = TRUE ?
  - Organization a des Subscriptions actives ?
        ↓
Si validé :
  - Génère nouveau access token
  - Peut optionnellement rotater le refresh token
        ↓
Retour : 200 OK + nouveau access_token
```

**Obligations** :
- Refresh tokens DOIVENT être stockés en DB (pour revocation)
- Si subscription expire → refresh échoue
- Si user désactivé → refresh échoue
- Rotation du refresh token augmente la sécurité

### Flux 4 : Création d'une souscription

```
User choisit un plan (ex: SAAS1 - PRO - $99/mois)
        ↓
Auth Server valide :
  - Plan existe ?
  - User n'a pas déjà une subscription active pour ce produit ?
        ↓
Crée Subscription en DB :
  - status = "pending"
  - is_active = FALSE
  - stripe_session_id = NULL (sera défini après Stripe)
        ↓
Appel Stripe API :
  - Crée Checkout Session
  - Mode = "subscription" (recurring)
  - Line item : prix, intervalle (month), nom du plan
  - Metadata : user_id, organization_id, subscription_id
        ↓
Retour au client : lien Stripe checkout
        ↓
User paie sur Stripe
        ↓
Stripe envoie webhook : "customer.subscription.created"
        ↓
Auth Server reçoit webhook :
  - Vérifie signature (très important!)
  - Récupère Subscription via metadata
  - Met à jour :
    - stripe_subscription_id = donnée Stripe
    - status = "active"
    - is_active = TRUE
    - current_period_end = calculé depuis Stripe
```

**Obligations** :
- Vérifier TOUJOURS la signature du webhook Stripe
- Idempotence : si même webhook arrive 2x → pas d'erreur
- Subscription pas active AVANT le webhook (max sécurité)
- Metadata doit contenir subscription_id pour retrouver l'enregistrement

### Flux 5 : Utilisation du token sur une API

```
User a token JWT valide + subscription active
        ↓
User appelle API 1 :
  GET /api/data/ + Header: Authorization: Bearer JWT
        ↓
API 1 (SAAS1) :
  1. Extrait le JWT du header
  2. Vérifie la signature avec clé publique du serveur auth
     (pas d'appel réseau au serveur auth!)
  3. Décode le JWT et extrait les claims
  4. Vérifie : "saas1:read" dans scopes ?
  5. Si OUI → accès accordé
     Si NON → 403 Forbidden
        ↓
Si token expiré (signature invalide) :
  Client reçoit 401 Unauthorized
        ↓
Client envoie refresh_token au serveur auth
  → Obtient nouveau access_token
  → Réessaye la requête
```

**Obligations** :
- API DOIT valider localement (pas appel à auth server)
- Clé publique du serveur auth DOIT être distribuée aux APIs
- Signature DOIT être RS256 (RSA asymétrique)
- Scopes dictent les permissions

## Scalabilité et performance

### Comment supporter 1 million d'utilisateurs?

#### Problème 1 : Lectures massivement parallèles de tokens

**Solution** :
- JWT auto-validés (pas de DB lookup à chaque appel)
- Signature stockée dans le token
- APIs valident localement

**Bottleneck potentiel** : Introspection endpoint (si les APIs l'appellent)
**Prévention** : Cache agressif (Redis) + validation locale JWT

#### Problème 2 : Écritures lors du login

**Solution** :
- Pool de connexions DB (min 50, max 200)
- Cache au niveau Redis les subscriptions actives
- Invalidation du cache lors de changement de subscription

#### Problème 3 : Webhooks Stripe

**Solution** :
- Queuer les webhooks (Celery/RabbitMQ)
- Worker threads asynchrones
- Idempotence via unique constraint (stripe_subscription_id)

#### Problème 4 : Refresh tokens

**Solution** :
- Stocker en DB (pour revocation rapide)
- Index sur (user_id, expires_at)
- Cleanup job quotidien des tokens expirés

#### Problème 5 : Email async

**Solution** :
- Celery queue (ne pas bloquer le request)
- SendGrid API batch pour volumes
- Retry logic avec exponential backoff

### Stratégie de caching

```
Données à cacher (et TTL) :

1. Subscriptions actives par user
   - Clé : "subscriptions:{user_id}"
   - TTL : 1 heure
   - Invalidation : au changement de subscription

2. Plans disponibles
   - Clé : "plans:all"
   - TTL : 1 jour
   - Invalidation : manuel (admin change plan)

3. Clé publique JWT
   - Clé : "jwt:public_key"
   - TTL : 24h
   - Invalidation : rotation de clés

4. User profile basic
   - Clé : "user:{user_id}:profile"
   - TTL : 30 minutes
   - Invalidation : au changement de profil
```

### Stratégie de DB

**Sharding possible à 1M users?**
- Sharding par user_id (rang 0-999)
- Mais ATTENTION : Stripe customer IDs uniques → central
- Solution : Subscription table peut être shardée, User table non

**Indices critiques** :
```
User table :
  - PRIMARY KEY (id)
  - UNIQUE (email)
  - INDEX (is_active, is_email_verified)

Subscription table :
  - PRIMARY KEY (id)
  - UNIQUE (stripe_subscription_id)
  - INDEX (organization_id, is_active)
  - INDEX (product_id, status)
  - INDEX (expires_at)

RefreshToken table :
  - PRIMARY KEY (id)
  - UNIQUE (token_hash)
  - INDEX (user_id, expires_at)
```

### Réplication et failover

```
Configuration primaire :
  - Primary DB (PostgreSQL)
  - Read Replicas × 3
  - Load balancer devant replicas

Cache :
  - Redis Cluster (6 nœuds : 3 primaires + 3 repliques)
  - Auto-failover

Services :
  - Min 3 instances du serveur auth (load balanced)
  - Min 2 instances Celery worker
  - Min 1 instance Celery beat (avec failover)
```

## Résumé des règles architecturales

| Règle | Pourquoi | Comment |
|-------|----------|---------|
| Séparation Auth/Métier | Responsabilité unique | Auth = identités. APIs = données métier |
| JWT auto-validé | Performance à 1M users | Signature RS256 valide localement |
| Subscription = source de vérité | Pas de désync | Mise à jour atomique via webhook |
| Cache avec TTL | Réduire charge DB | Redis pour subscriptions, plans |
| Refresh tokens en DB | Revocation possible | Lookup rapide pour invalidation |
| Email async | Pas de blocage | Celery queue |
| Webhook signatures | Sécurité | Vérification obligatoire |
| Rate limiting | Brute force protection | Redis counters |
| Audit logging | Compliance | Tous les événements sensibles |

