# 4. Endpoints et Contrats API

## Principes généraux

**Conventions**
- Tous les endpoints retournent JSON
- Codes HTTP standards (200, 201, 400, 401, 403, 404, 409, 422, 500)
- Tokens JWT fournis en header : `Authorization: Bearer <token>`
- Réponses d'erreur : `{"error": "description", "code": "ERROR_CODE"}`
- Timestamps en ISO8601 UTC (ex: "2026-01-13T23:47:00Z")
- Pagination : `?page=1&limit=50` (max 100)

**Rate limiting**
- Auth endpoints : 10 req/min par IP (register, login)
- API endpoints : 1000 req/min par token
- Headers : `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`
- Dépassement : 429 Too Many Requests

**Versioning**
- `/v1/` pour tous les endpoints
- Versionning par URL (pas par header)
- Pas de breaking changes dans v1

---

## Groupe 1 : AUTHENTICATION

### POST /v1/auth/register/

**Responsabilité** : Créer un nouveau compte utilisateur

**Request**
```
{
  "email": "alice@example.com",
  "password": "SecurePass123!",
  "first_name": "Alice",
  "last_name": "Smith"
}
```

**Validations**
- email : format valide, <= 254 chars, unique
- password : >= 12 chars, 1 majuscule, 1 chiffre, 1 spécial
- first_name : <= 50 chars
- last_name : <= 50 chars

**Response 201**
```
{
  "id": "uuid",
  "email": "alice@example.com",
  "first_name": "Alice",
  "is_email_verified": false,
  "created_at": "2026-01-13T23:47:00Z"
}
```

**Response 400** (validation échouée)
```
{
  "error": "password does not meet requirements",
  "code": "PASSWORD_WEAK"
}
```

**Response 409** (email déjà utilisé)
```
{
  "error": "email already registered",
  "code": "EMAIL_CONFLICT"
}
```

**Logique**
1. Valider tous les champs
2. Vérifier email unique
3. Hasher password (PBKDF2, 100k iterations)
4. Créer User avec is_email_verified = FALSE
5. Créer Organization (slug généré)
6. Envoyer email de vérification (async)
7. Log audit : "signup_initiated"
8. Retourner le user (pas de token)

**Email de vérification**
- Contient lien : https://auth.example.com/verify?token=TOKEN&expires=TIMESTAMP
- Token : JWT signé, expires 24h
- Template : HTML + plaintext
- Sujet : "Verify your email for Auth Server"

---

### POST /v1/auth/verify-email/

**Responsabilité** : Confirmer la propriété de l'email

**Request**
```
{
  "token": "eyJhbGc..."
}
```

**Validations**
- token : JWT valide, pas expiré, signature correcte

**Response 200**
```
{
  "status": "verified",
  "email": "alice@example.com"
}
```

**Response 400** (token invalide/expiré)
```
{
  "error": "verification token expired",
  "code": "TOKEN_EXPIRED"
}
```

**Logique**
1. Décoder et valider token JWT
2. Extraire user_id du token
3. Vérifier user existe
4. Mettre à jour is_email_verified = TRUE
5. Log audit : "email_verified"
6. Retourner confirmation

---

### POST /v1/auth/login/

**Responsabilité** : Authentifier et émettre des tokens JWT

**Request**
```
{
  "email": "alice@example.com",
  "password": "SecurePass123!"
}
```

**Validations**
- email : format valide
- password : >= 1 char

**Response 200**
```
{
  "access_token": "eyJhbGc...",
  "refresh_token": "eyJhbGc...",
  "expires_in": 900,
  "token_type": "Bearer",
  "user": {
    "id": "uuid",
    "email": "alice@example.com",
    "first_name": "Alice"
  }
}
```

**Response 401** (credentials invalides)
```
{
  "error": "invalid email or password",
  "code": "AUTH_FAILED"
}
```

**Response 403** (email non vérifiée)
```
{
  "error": "email not verified",
  "code": "EMAIL_NOT_VERIFIED"
}
```

**Logique**
1. Valider email format
2. Chercher User par email
3. Vérifier is_active = TRUE
4. Vérifier is_email_verified = TRUE
5. Comparer password avec hash
6. Générer access_token (JWT, 15 min expiry)
7. Générer refresh_token (JWT, 30 jours expiry)
8. Ajouter claims au JWT : user_id, org_id, products, scopes
9. Sauvegarder refresh_token hash en DB
10. Mettre à jour last_login
11. Log audit : "login_success"
12. Retourner tokens

**JWT Access Token**
- Expires : 900 secondes (15 min)
- Algorithm : RS256 (asymétrique)
- Claims : user_id, org_id, email, products, scopes, iat, exp

**JWT Refresh Token**
- Expires : 2592000 secondes (30 jours)
- Algorithm : RS256
- Claims : user_id, jti (token ID), iat, exp
- Hash stocké en DB

---

### POST /v1/auth/refresh/

**Responsabilité** : Obtenir un nouveau access_token sans password

**Request**
```
{
  "refresh_token": "eyJhbGc..."
}
```

**Validations**
- refresh_token : JWT valide, pas expiré

**Response 200**
```
{
  "access_token": "eyJhbGc...",
  "expires_in": 900,
  "token_type": "Bearer"
}
```

**Response 401** (refresh_token invalide)
```
{
  "error": "refresh token invalid or expired",
  "code": "REFRESH_INVALID"
}
```

**Logique**
1. Décoder refresh_token
2. Vérifier signature
3. Chercher token_hash en DB
4. Vérifier is_revoked = FALSE
5. Vérifier expires_at > now()
6. Générer nouveau access_token avec même claims
7. Optionnel : rotation du refresh_token
8. Log audit : "token_refreshed"
9. Retourner access_token

**Rotation (optionnel)**
- Générer nouveau refresh_token
- Invalider l'ancien (is_revoked = TRUE)
- Retourner nouveau refresh_token
- Prévient le replay attacks

---

### GET /v1/auth/me/

**Responsabilité** : Récupérer le profil du user courant

**Headers requis**
```
Authorization: Bearer <access_token>
```

**Response 200**
```
{
  "id": "uuid",
  "email": "alice@example.com",
  "first_name": "Alice",
  "last_name": "Smith",
  "is_email_verified": true,
  "is_active": true,
  "created_at": "2026-01-13T23:47:00Z",
  "organization": {
    "id": "uuid",
    "name": "Alice's Workspace",
    "slug": "alices-workspace"
  }
}
```

**Response 401** (token manquant/invalide)
```
{
  "error": "missing or invalid authorization header",
  "code": "AUTH_REQUIRED"
}
```

**Logique**
1. Extraire token du header
2. Valider signature JWT
3. Vérifier expiration
4. Chercher User par user_id dans le token
5. Vérifier is_active = TRUE
6. Charger Organization associée
7. Retourner profil

---

### POST /v1/auth/logout/

**Responsabilité** : Invalider le refresh_token courant

**Headers requis**
```
Authorization: Bearer <access_token>
```

**Request**
```
{
  "refresh_token": "eyJhbGc..." (optionnel)
}
```

**Response 200**
```
{
  "status": "logged_out"
}
```

**Logique**
1. Valider access_token
2. Si refresh_token fourni : marquer is_revoked = TRUE
3. Supprimer session (si applicable)
4. Log audit : "logout"

---

### POST /v1/auth/password-reset/

**Responsabilité** : Demander reset de password

**Request**
```
{
  "email": "alice@example.com"
}
```

**Response 200** (succès, même si email inconnu)
```
{
  "status": "reset_email_sent"
}
```

**Logique**
1. Chercher User par email (ne pas révéler si existe)
2. Si trouve : générer reset token (JWT, 1h expiry)
3. Envoyer email avec lien reset
4. Log audit : "password_reset_requested"
5. Retourner succès (toujours, même si email inconnu - sécurité)

**Email de reset**
- Lien : https://auth.example.com/reset?token=TOKEN
- Template simple
- Sujet : "Reset your password"

---

### POST /v1/auth/password-reset/confirm/

**Responsabilité** : Confirmer et appliquer le nouveau password

**Request**
```
{
  "token": "eyJhbGc...",
  "password": "NewSecurePass123!"
}
```

**Validations**
- token : JWT valide, pas expiré
- password : >= 12 chars, requirements

**Response 200**
```
{
  "status": "password_reset_success"
}
```

**Logique**
1. Valider token
2. Valider password
3. Chercher User par user_id dans token
4. Hasher nouveau password
5. Mettre à jour password_hash
6. Révoquer tous les refresh_tokens existants (force relogin)
7. Log audit : "password_reset_confirmed"
8. Retourner succès

---

## Groupe 2 : BILLING & PLANS

### GET /v1/billing/plans/

**Responsabilité** : Lister tous les plans disponibles à la souscription

**Headers requis**
```
Authorization: Bearer <access_token>
```

**Query params**
```
?product_code=SAAS1  (optionnel, filtrer par produit)
```

**Response 200**
```
{
  "data": [
    {
      "id": "uuid",
      "product": {
        "code": "SAAS1",
        "name": "HR Management System"
      },
      "code": "BASIC",
      "name": "Basic Plan",
      "description": "For small teams",
      "price": "99.99",
      "currency": "USD",
      "interval": "month",
      "features": ["feature1", "feature2"],
      "is_active": true
    }
  ],
  "pagination": {
    "page": 1,
    "limit": 50,
    "total": 15
  }
}
```

**Logique**
1. Valider access_token
2. Chercher Plans où is_active = TRUE
3. Optionnel : filtrer par product_code
4. Charger Product pour chaque Plan
5. Retourner liste paginée

---

### POST /v1/billing/subscribe/

**Responsabilité** : Initier une nouvelle souscription (redirection Stripe)

**Headers requis**
```
Authorization: Bearer <access_token>
```

**Request**
```
{
  "plan_id": "uuid"
}
```

**Validations**
- plan_id : existe, is_active = TRUE
- User : email verified
- Organization : is_active = TRUE
- Pas de souscription existante pour ce product

**Response 201**
```
{
  "subscription_id": "uuid",
  "checkout_url": "https://checkout.stripe.com/pay/cs_live_...",
  "expires_at": "2026-01-14T00:47:00Z"
}
```

**Response 409** (déjà abonné)
```
{
  "error": "already subscribed to this product",
  "code": "SUBSCRIPTION_EXISTS"
}
```

**Logique**
1. Valider access_token
2. Chercher Plan
3. Vérifier pas de souscription existante pour product_id
4. Créer Subscription avec status="pending"
5. Créer/récupérer Stripe Customer
6. Créer Stripe Checkout Session
7. Sauvegarder stripe_session_id et stripe_customer_id
8. Log audit : "subscription_initiated"
9. Retourner checkout_url (utilisateur redirigé)

**Session Stripe**
- Mode : "subscription"
- Success URL : https://app.example.com/billing/success?session={CHECKOUT_SESSION_ID}
- Cancel URL : https://app.example.com/billing/cancel
- Metadata : subscription_id
- Auto Tax (si applicable)

---

### GET /v1/billing/subscriptions/

**Responsabilité** : Lister les souscriptions actuelles d'une Organisation

**Headers requis**
```
Authorization: Bearer <access_token>
```

**Query params**
```
?status=active  (optionnel)
```

**Response 200**
```
{
  "data": [
    {
      "id": "uuid",
      "product": {
        "code": "SAAS1",
        "name": "HR Management System"
      },
      "plan": {
        "code": "PRO",
        "name": "Professional Plan",
        "price": "199.99"
      },
      "status": "active",
      "is_active": true,
      "current_period_start": "2026-01-13T00:00:00Z",
      "current_period_end": "2026-02-13T00:00:00Z",
      "auto_renew": true,
      "started_at": "2026-01-13T10:30:00Z",
      "cancelled_at": null
    }
  ],
  "pagination": {
    "page": 1,
    "limit": 50,
    "total": 3
  }
}
```

**Logique**
1. Valider access_token
2. Chercher Organization par org_id dans token
3. Chercher Subscriptions pour cette org
4. Optionnel : filtrer par status
5. Charger Product et Plan pour chaque
6. Retourner liste paginée

---

### POST /v1/billing/subscriptions/:id/cancel/

**Responsabilité** : Annuler une souscription (effective fin de période)

**Headers requis**
```
Authorization: Bearer <access_token>
```

**Response 200**
```
{
  "id": "uuid",
  "status": "cancelled",
  "cancelled_at": "2026-01-13T23:47:00Z",
  "current_period_end": "2026-02-13T00:00:00Z"
}
```

**Response 404** (souscription non trouvée)

**Logique**
1. Valider access_token
2. Chercher Subscription par ID
3. Vérifier appartenance à l'org courant
4. Appeler Stripe pour annuler (at_period_end)
5. Mettre à jour status = "cancelled"
6. Sauvegarder cancelled_at = now()
7. is_active reste TRUE jusqu'au period_end
8. Log audit : "subscription_cancelled"
9. Retourner souscription mise à jour

---

### GET /v1/billing/invoices/

**Responsabilité** : Lister les factures d'une Organisation

**Headers requis**
```
Authorization: Bearer <access_token>
```

**Query params**
```
?page=1&limit=50
```

**Response 200**
```
{
  "data": [
    {
      "id": "uuid",
      "stripe_invoice_id": "in_1234...",
      "amount": "199.99",
      "currency": "USD",
      "status": "paid",
      "period_start": "2026-01-13T00:00:00Z",
      "period_end": "2026-02-13T00:00:00Z",
      "paid_at": "2026-01-13T10:30:00Z",
      "pdf_url": "https://invoices.stripe.com/..."
    }
  ],
  "pagination": {
    "page": 1,
    "limit": 50,
    "total": 12
  }
}
```

**Logique**
1. Valider access_token
2. Chercher Invoices pour l'org courant
3. Trier par created_at DESC
4. Retourner liste paginée

---

## Groupe 3 : OAUTH2 / TOKEN INTROSPECTION

### POST /v1/oauth2/token/introspect/

**Responsabilité** : Valider un token JWT pour les APIs clients

**Accès** : Public (sans authentification)

**Request**
```
{
  "token": "eyJhbGc..."
}
```

**Response 200** (token valide)
```
{
  "active": true,
  "token_type": "access",
  "user_id": "uuid",
  "org_id": "uuid",
  "email": "alice@example.com",
  "products": ["SAAS1", "SAAS2"],
  "scopes": ["saas1:read", "saas1:write", "saas2:read"],
  "exp": 1673647800,
  "iat": 1673646000
}
```

**Response 200** (token expiré/invalide)
```
{
  "active": false
}
```

**Logique**
1. Extraire token du request
2. Décoder JWT (vérifier signature RS256)
3. Vérifier expiration
4. Si valide : extraire claims
5. Chercher Subscriptions actives pour org_id
6. Recalculer scopes basé sur Plans
7. Retourner active=true avec claims
8. Si invalide/expiré : retourner active=false
9. Pas de log (endpoint très fréquent)

**Scopes générés**
- Plan BASIC → `{product_code}:read`
- Plan PRO → `{product_code}:read`, `{product_code}:write`
- Plan ENTERPRISE → `{product_code}:admin`

---

### POST /v1/oauth2/token/revoke/

**Responsabilité** : Révoquer explicitement un token (logout)

**Headers requis**
```
Authorization: Bearer <access_token>
```

**Request**
```
{
  "token": "eyJhbGc..." (optionnel, révoque le token fourni)
}
```

**Response 200**
```
{
  "status": "revoked"
}
```

**Logique**
1. Valider access_token
2. Si token fourni : chercher token_hash en DB
3. Mettre à jour is_revoked = TRUE
4. Si pas de token : révoquer le current access_token (blacklist)
5. Log audit : "token_revoked"

---

## Groupe 4 : ADMIN (future)

### GET /v1/admin/users/

**Responsabilité** : Lister tous les users (admin seulement)

**Future** : Implémenté après MVP, avec role-based access control (RBAC)

---

## Codes d'erreur standardisés

| Code | HTTP | Signification |
|------|------|---------------|
| AUTH_REQUIRED | 401 | Token manquant ou invalide |
| AUTH_FAILED | 401 | Credentials incorrects |
| EMAIL_NOT_VERIFIED | 403 | Email non vérifié |
| INSUFFICIENT_PERMISSIONS | 403 | Insufficient scopes |
| NOT_FOUND | 404 | Resource n'existe pas |
| CONFLICT | 409 | Resource existe déjà |
| VALIDATION_ERROR | 422 | Validations échouées |
| RATE_LIMIT_EXCEEDED | 429 | Trop de requêtes |
| SERVER_ERROR | 500 | Erreur serveur interne |
| SUBSCRIPTION_EXISTS | 409 | Souscription existante |
| PLAN_NOT_FOUND | 404 | Plan n'existe pas |
| STRIPE_ERROR | 503 | Erreur Stripe |

