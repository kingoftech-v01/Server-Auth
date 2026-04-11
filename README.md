# Auth Server - Zumodra

Serveur d'authentification et de facturation centralisé pour applications SaaS multi-tenant.

## Fonctionnalités

- **Authentification JWT** (RS256 asymétrique)
  - Inscription avec vérification email
  - Connexion / Déconnexion
  - Refresh token avec rotation
  - Reset de mot de passe

- **Gestion des abonnements** (Stripe)
  - Plans et produits configurables
  - Checkout Stripe intégré
  - Webhooks Stripe automatisés
  - Portail de facturation

- **OAuth2 Token Introspection**
  - Endpoint public pour validation de tokens
  - Scopes basés sur les plans d'abonnement

## Stack Technique

- **Framework**: Django 5.0 + Django REST Framework 3.14
- **Base de données**: PostgreSQL 16 (alpine)
- **Cache / Sessions**: Redis 7 via django-redis
- **Auth**: `django-oauth-toolkit` (OAuth2) + `djangorestframework-simplejwt` + `PyJWT` (RS256 signing)
- **Tasks async**: Celery 5.3 + django-celery-beat + django-celery-results
- **Paiements**: Stripe API
- **Email**: SendGrid (optionnel)
- **Apps Django**: `users`, `organizations`, `billing`, `auth_api`

## Installation

### Prérequis

- Docker & Docker Compose
- Python 3.12+ (pour développement local)
- Compte Stripe (mode test)
- Compte SendGrid (optionnel)

### Configuration

1. **Cloner et configurer les variables d'environnement**

```bash
cp .env.example .env
# Éditer .env avec vos clés
```

2. **Générer les clés JWT**

```bash
mkdir -p keys
openssl genrsa -out keys/private.pem 2048
openssl rsa -in keys/private.pem -pubout -out keys/public.pem
```

3. **Démarrer les services**

```bash
docker-compose up -d
```

4. **Exécuter les migrations**

```bash
docker-compose exec auth_server python manage.py migrate
```

5. **Créer un superutilisateur**

```bash
docker-compose exec auth_server python manage.py createsuperuser
```

## Endpoints API

### Authentication (`/v1/auth/`)

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| POST | `/register/` | Créer un compte |
| POST | `/verify-email/` | Vérifier l'email |
| POST | `/login/` | Connexion |
| POST | `/refresh/` | Rafraîchir le token |
| GET | `/me/` | Profil utilisateur |
| POST | `/logout/` | Déconnexion |
| POST | `/password-reset/` | Demander reset |
| POST | `/password-reset/confirm/` | Confirmer reset |

### Billing (`/v1/billing/`)

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/plans/` | Lister les plans |
| POST | `/subscribe/` | S'abonner (→ Stripe) |
| GET | `/subscriptions/` | Mes abonnements |
| POST | `/subscriptions/:id/cancel/` | Annuler |
| GET | `/invoices/` | Mes factures |
| POST | `/webhook/stripe/` | Webhook Stripe |

### OAuth2 (`/v1/oauth2/`)

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| POST | `/token/introspect/` | Valider un token |
| POST | `/token/revoke/` | Révoquer un token |

## Développement

### Tests

```bash
docker-compose exec auth_server pytest tests/ -v --cov=apps
```

### Logs

```bash
docker-compose logs -f auth_server
docker-compose logs -f celery_worker
```

### Shell Django

```bash
docker-compose exec auth_server python manage.py shell
```

## Structure du Projet

```
auth_server/
├── core/                 # Configuration Django
│   ├── settings.py
│   ├── urls.py
│   ├── celery.py
│   └── wsgi.py
├── apps/
│   ├── users/           # Modèle User
│   ├── organizations/   # Organizations
│   ├── billing/         # Stripe, Plans, Subscriptions
│   └── auth_api/        # Endpoints auth, JWT
├── utils/               # Helpers (JWT, validators)
├── tests/               # Tests pytest
├── keys/                # JWT RSA keys (gitignored)
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

## Sécurité

- Mots de passe hashés avec PBKDF2 (100k+ iterations)
- JWT signés avec RS256 (asymétrique)
- Refresh tokens hashés en base
- Rate limiting sur les endpoints auth
- CORS configuré en whitelist
- Headers de sécurité (HSTS, CSP, X-Frame-Options)
- Audit logging de toutes les actions sensibles

## Variables d'Environnement

| Variable | Description | Exemple |
|----------|-------------|---------|
| `SECRET_KEY` | Clé secrète Django | `your-secret-key` |
| `DEBUG` | Mode debug | `False` |
| `DB_*` | Config PostgreSQL | Voir .env.example |
| `REDIS_URL` | URL Redis | `redis://redis:6379/0` |
| `JWT_*_PATH` | Chemins clés JWT | `./keys/private.pem` |
| `STRIPE_*` | Clés Stripe | `sk_test_...` |
| `SENDGRID_API_KEY` | Clé SendGrid | `SG...` |

## Licence

Propriétaire - Zumodra
