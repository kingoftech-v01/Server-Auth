# 2. Flux Métier et Obligations Logiques

## Vue d'ensemble des flux critiques

Chaque flux doit respecter des obligations strictes pour assurer la cohérence, la sécurité et la scalabilité du système.

## Flux 1 : Inscription d'un utilisateur

### Séquence logique

```
1. Utilisateur soumet : email, password, first_name, last_name
2. Validation des données
3. Création de l'enregistrement User
4. Création de l'Organization liée
5. Génération du token de confirmation
6. Envoi de l'email ASYNCHRONE
7. Réponse au client
```

### Obligations à respecter

**Validation**
- Email doit être unique (pas de doublon)
- Email doit être au format correct (RFC 5321)
- Password doit avoir minimum 8 caractères
- Password doit contenir lettres + chiffres (pas seulement alphanumériques)
- first_name et last_name non vides

**Stockage du password**
- JAMAIS en plaintext
- Hash avec PBKDF2 (Django default) ou Argon2 (plus sécurisé)
- Salt généré automatiquement
- Itérations minimum : 260,000 (standard OWASP)

**Création du compte**
- User.is_active = FALSE initialement
- User.is_email_verified = FALSE
- Organization créée automatiquement
- Timestamp created_at enregistré

**Token de confirmation**
- Basé sur signature cryptographique (HMAC-SHA256)
- Valide seulement 24 heures
- Utilise le SECRET_KEY du serveur (jamais révélé)
- Unpublicizable : token unique par utilisateur

**Email asynchrone**
- NE DOIT PAS bloquer la réponse HTTP
- Queuer dans Celery/RabbitMQ
- Retry automatique (exponential backoff)
- Timeout après 5 tentatives
- Tracer les erreurs d'email

**Réponse au client**
- Statut 201 Created
- Pas de message détaillé "cet email existe" (fuite d'info)
- Réponse : "Vérifiez votre email"

### Points de défaillance et gestion

| Scénario | Obligation |
|----------|-----------|
| Email déjà enregistré | Retourner 400 "Email already registered" (sans révéler si actif) |
| Password faible | 400 "Password does not meet requirements" |
| Email invalid | 400 "Invalid email format" |
| Timeout lors création DB | Rollback automatique (transaction atomique) |
| Email ne peut pas être envoyé | 201 quand même (user peut re-demander) |
| User clique lien 25h après | Token invalide, suggérer "Renvoyer l'email" |

---

## Flux 2 : Vérification d'email

### Séquence logique

```
1. User clique le lien email avec token + user_id
2. Auth Server valide le token (signature HMAC)
3. Vérifier que l'utilisateur existe et n'est pas déjà vérifié
4. Marquer User.is_email_verified = TRUE
5. Marquer User.is_active = TRUE
6. Répondre "Email verified"
```

### Obligations à respecter

**Validation du token**
- Décoder le token avec la même clé (SECRET_KEY)
- Vérifier le timestamp (max 24h)
- Vérifier l'intégrité (HMAC valide)
- Pas de révocation nécessaire

**Idempotence**
- Si user déjà vérifié → 200 OK (pas d'erreur)
- Si token expiré → 400 "Token expired" (avec lien "renvoyer email")
- Si user_id invalide → 400 "Invalid link"

**État du User**
- Une fois email vérifié → is_email_verified = TRUE
- Immédiatement is_active = TRUE
- User peut maintenant se connecter

**Audit**
- Logger cette action (audit_log entry)
- Timestamp du moment de vérification

---

## Flux 3 : Login et génération de JWT

### Séquence logique

```
1. User envoie email + password
2. Rechercher User par email
3. Comparer password avec hash stocké
4. Vérifier User.is_active = TRUE
5. Vérifier User.is_email_verified = TRUE
6. Rechercher toutes Subscriptions actives
7. Générer access token JWT (15 min)
8. Générer refresh token JWT (7 jours)
9. Ajouter claims custom (products, scopes)
10. Stocker le refresh token en DB
11. Retourner tokens
```

### Obligations à respecter

**Recherche du User**
- Sensible à la casse : "User@example.com" != "user@example.com" (considérer insensible, normaliser)
- Pas révéler si l'email existe ou pas (éviter timing attacks)
- Retourner 401 "Invalid credentials" pour tout problème

**Comparaison du password**
- Utiliser timing-safe comparison (not string ==)
- Toujours hasher le password entrant avant comparer
- Vérifier avec le hash stocké

**Vérifications d'état**
- is_email_verified OBLIGATOIRE (sinon 401)
- is_active OBLIGATOIRE (sinon 401)
- Pas de connexion sans email vérifié

**Calcul des claims**
- Rechercher toutes les Subscriptions où organization_id = user.organization.id ET is_active = TRUE
- Pour chaque subscription :
  - Ajouter product.code à la liste "products"
  - Ajouter les scopes selon le plan (basic = read, pro/enterprise = read+write)
- Si pas de subscription active : products = [], scopes = []

**Access Token**
- Expiration : 15 minutes max
- Signature : RS256 (clé privée du serveur)
- Claims : user_id, email, organization_id, products, scopes, exp, iat, token_type
- Pas de password, pas de données sensibles

**Refresh Token**
- Expiration : 7 jours
- Format : opaque (pas JWT lisible)
- Stocké en DB avec hash (jamais plaintext)
- Utilisé UNIQUEMENT pour obtenir nouveau access token

**Réponse au client**
- 200 OK
- access_token (JWT complet)
- refresh_token (UUID ou token aléatoire)
- expires_in (secondes, ex: 900)
- user (email, id - pas de password!)

**Audit**
- Logger successful login
- Enregistrer IP address et User-Agent
- Timestamp de la connexion

### Points de défaillance

| Scénario | Obligation |
|----------|-----------|
| Email n'existe pas | 401 "Invalid credentials" |
| Password invalide | 401 "Invalid credentials" |
| Email non vérifié | 401 "Email not verified" |
| Compte désactivé | 401 "Account disabled" |
| Subscription expirée | Access token quand même (validation au refresh) |
| Brute force détecté | Rate limit + 429 Too Many Requests |

---

## Flux 4 : Refresh Token

### Séquence logique

```
1. Client envoie refresh_token
2. Rechercher le token en DB
3. Vérifier qu'il n'est pas expiré
4. Vérifier qu'il n'est pas révoqué
5. Vérifier que l'utilisateur existe toujours
6. Vérifier que l'organization a subscriptions actives
7. Générer nouveau access token
8. Optionnel : rotater le refresh token (créer un nouveau)
9. Retourner nouveau access token
```

### Obligations à respecter

**Lookup du token**
- Chercher par token_hash (pas token plaintext en DB!)
- Cas sensible
- Si pas trouvé → 401 Unauthorized

**Validations d'état**
- expires_at > now() (pas expiré)
- is_revoked = FALSE (pas révoqué)
- User.is_active = TRUE (compte pas supprimé)
- Organization.subscription_set.filter(is_active=True).exists() (au moins 1 sub active)

**Si subscription expirée**
- Retourner 403 Forbidden "Subscription expired"
- Ne pas générer de nouveau token
- Client doit re-acheter ou renouveler

**Génération du nouveau token**
- Accès token avec refresh des claims (re-fetch subscriptions)
- Expiration : 15 min à partir de maintenant
- Signature : RS256

**Optionnel : Rotation**
- Créer un nouveau refresh token
- Marquer l'ancien comme révoqué
- Retourner le nouveau refresh token
- Avantage : limite la durée de vie d'un token volé

**Réponse**
- 200 OK
- Nouveau access_token
- Nouveau refresh_token (si rotation)
- expires_in

**Audit**
- Logger le refresh (pas critique, mais utile pour détection anomalies)

### Points de défaillance

| Scénario | Obligation |
|----------|-----------|
| Token expiré | 401 "Refresh token expired" |
| Token pas en DB | 401 "Invalid refresh token" |
| Token révoqué | 401 "Token revoked" |
| Subscription expirée | 403 "Subscription expired" |
| User supprimé | 401 "User not found" |

---

## Flux 5 : Création d'une souscription Stripe

### Séquence logique

```
1. Client envoie plan_id
2. Valider que le plan existe
3. Valider que l'user n'a pas déjà une sub pour ce produit
4. Créer Subscription en DB (status=pending, is_active=FALSE)
5. Appeler Stripe API pour créer Checkout Session
6. Stocker stripe_session_id dans la Subscription
7. Retourner l'URL Stripe au client
8. Client redirigé vers Stripe
9. [Utilisateur paie]
10. Stripe envoie webhook
```

### Obligations à respecter

**Validation initiale**
- Plan doit exister
- Plan doit être is_active = TRUE
- Product doit être is_active = TRUE
- User ne doit pas avoir de Subscription active pour ce product (unique constraint)
- User.organization doit exister

**Création de la Subscription**
- status = "pending" (pas encore active)
- is_active = FALSE (pas d'accès jusqu'au webhook)
- stripe_session_id = NULL (sera rempli après Stripe)
- stripe_subscription_id = NULL (sera rempli après webhook)
- created_at = timestamp courant

**Appel Stripe**
- Passer payment_method_types = ["card"]
- Mode = "subscription" (recurring, pas one-time)
- Line item :
  - currency : de Plan.currency
  - unit_amount : Plan.price * 100 (en cents)
  - recurring : interval (month/year), interval_count = 1
  - product_data : nom du produit + plan
- customer_email = user.email
- client_reference_id = subscription.id (pour identifier au webhook)
- metadata : user_id, organization_id, subscription_id, product_code
- success_url : redirection après paiement (client gère)
- cancel_url : redirection si annulation

**Réponse au client**
- 200 OK
- checkout_url (lien Stripe)
- session_id (pour tracking)

**Audit**
- Logger "subscription_checkout_initiated"

### Attentes Stripe

**Lors du paiement**
- Stripe crée un Customer
- Stripe crée une Subscription
- Stripe crée une Invoice

**Après paiement réussi**
- Stripe envoie webhook à /billing/webhook/stripe/
- Event type : "customer.subscription.created"
- Payload inclus : subscription.id (Stripe), customer.id, metadata

---

## Flux 6 : Webhook Stripe

### Séquence logique

```
1. Stripe envoie POST /billing/webhook/stripe/
2. Vérifier la signature du webhook (très critique!)
3. Décoder le payload JSON
4. Basé sur event.type :
   - customer.subscription.created → activer la subscription
   - customer.subscription.updated → mettre à jour la date d'expiration
   - customer.subscription.deleted → désactiver la subscription
5. Mettre à jour la Subscription en DB
6. Envoyer email de confirmation ASYNC
7. Répondre 200 OK
```

### Obligations à respecter

**Vérification de signature**
- Stripe envoie un header : Stripe-Signature
- Contient : t, v1, v0 (timestamp, version, signature HMAC)
- Webhook secret doit correspondre au endpoint
- Recalculer la signature : HMAC-SHA256(payload, secret)
- Comparer avec la signature reçue
- SI SIGNATURE INVALIDE : retourner 400 et ne PAS traiter
- Vérifier aussi le timestamp (pas plus de 5 min d'écart)

**Idempotence**
- Même webhook peut arriver 2x par erreur (réseau)
- Utiliser une unique constraint sur stripe_subscription_id
- Si arrive 2x : UPSERT au lieu de créer
- Pas d'erreur si déjà traité

**Event : customer.subscription.created**
- Récupérer subscription.id (Stripe)
- Récupérer customer.id (Stripe)
- Récupérer metadata pour trouver subscription_id local
- Mettre à jour Subscription locale :
  - stripe_subscription_id = subscription.id
  - stripe_customer_id = customer.id
  - status = "active"
  - is_active = TRUE
  - current_period_end = from subscription.current_period_end

**Event : customer.subscription.updated**
- Chercher Subscription par stripe_subscription_id
- Mettre à jour : current_period_end, status
- Si annulation : is_active = FALSE

**Event : customer.subscription.deleted**
- Chercher Subscription par stripe_subscription_id
- Mettre à jour :
  - status = "cancelled"
  - is_active = FALSE
  - cancelled_at = timestamp

**Erreur dans le webhook**
- Si la Subscription n'existe pas : retourner 200 quand même (idempotence)
- Si autre erreur : logger et retourner 500 (Stripe va retry)

**Audit**
- Logger chaque webhook event
- Stocker le payload entier (pour debug)

---

## Flux 7 : Token Introspection (pour les APIs)

### Séquence logique

```
1. API externe envoie : Bearer JWT_TOKEN
2. API valide localement (signature + expiration)
3. API extrait les claims (user_id, products, scopes)
4. API vérifie : product demandé dans la liste ?
5. API vérifie : scope requis dans la liste ?
6. Si OUI : requête acceptée
7. Si NON : 403 Forbidden
```

### Obligations à respecter

**Validation locale (PAS d'appel au serveur auth)**
- JWT doit être signé avec RS256
- Clé publique du serveur auth distribuée aux APIs
- Vérifier la signature avant tout
- Vérifier l'expiration (exp claim)

**Extraction des claims**
- user_id (sub claim)
- email
- organization_id
- products (liste des produits accessibles)
- scopes (liste des permissions)
- exp (timestamp d'expiration)
- iat (timestamp d'émission)

**Vérification des droits**
- Pour un endpoint protégé par "saas1:read" :
  - Vérifier que "saas1:read" ou "saas1:write" est dans scopes
- Pour un endpoint protégé par "saas1:write" :
  - Vérifier que "saas1:write" est dans scopes (pas juste read)

**Gestion de l'expiration**
- Si exp < now() : 401 Unauthorized
- Client envoie le refresh_token au serveur auth
- Obtient un nouveau access_token

**Audit côté API**
- Logger les accès refusés (pour détection d'anomalies)
- Tracker les utilisateurs en 403 répétés

---

## Obligations globales pour tous les flux

### Timing
- Requêtes login : max 5 par minute par IP (rate limit)
- Vérification email : max 3 re-envois par jour
- Refresh token : pas de limite (utilisé souvent)

### Atomicité
- Inscription : User + Organization créées ensemble (transaction)
- Webhook : Subscription mise à jour atomiquement
- Aucune donnée incohérente possible

### Auditabilité
- Tous les événements sensibles loggés (login, logout, subscription change, password reset)
- IP address, User-Agent, timestamp
- User_id pour lier les actions

### Hashage et Encoding
- Password : PBKDF2 avec 260k+ itérations
- Refresh tokens : SHA256 hash stocké en DB
- JWT : RS256 (pas symétrique)

### Expirations
- Access token : 15 minutes
- Refresh token : 7 jours
- Email verification : 24 heures
- Password reset : 1 heure
- Session : 30 jours (si cookie-based)

