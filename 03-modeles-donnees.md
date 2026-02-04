# 3. Modèles de Données et Relations

## Structure générale des données

Le serveur d'auth maintient une vérité unique sur 3 dimensions :
1. **Qui** (User)
2. **Quoi** (Product + Plan)
3. **Relation** (Subscription)

## Table : USER

**Responsabilité** : Identité globale unique

**Champs principaux**
- id (UUID primary key)
- email (unique, lowercase)
- password_hash (PBKDF2)
- first_name
- last_name
- is_active (TRUE = peut se connecter)
- is_email_verified (TRUE = email confirmé)
- date_joined (timestamp de création)
- last_login (timestamp de la dernière connexion)
- updated_at (timestamp du dernier changement)

**Obligations**
- email UNIQUE sur toute la DB
- email LOWERCASE (normaliser avant insert)
- password JAMAIS en plaintext (toujours hashé)
- is_email_verified = TRUE obligatoire pour login
- is_active = FALSE possible si compte suspendu/supprimé
- Pas de soft delete (logical delete possible mais pas critique)

**Indices critiques**
- PRIMARY KEY (id)
- UNIQUE INDEX (email)
- INDEX (is_active, is_email_verified)
- INDEX (date_joined) pour analytics

**Cardinalité**
- Un User = Une Organization
- Un User = Zéro ou plusieurs AuditLogs
- Un User = Un RefreshToken (maximum)

---

## Table : ORGANIZATION

**Responsabilité** : Conteneur des subscriptions et workspace

**Champs principaux**
- id (UUID primary key)
- owner_id (FK vers User, NOT NULL)
- name (string, ex: "Alice's Workspace")
- slug (unique, URL-safe)
- description (optional)
- logo_url (optional)
- is_active (TRUE = peut avoir des subscriptions actives)
- created_at
- updated_at

**Obligations**
- owner_id toujours non-null
- owner_id immuable (une fois créé, pas de changement)
- slug unique et immuable
- slug généré automatiquement du name
- Une seule Organization par User (one-to-one relationship)
- Suppression d'une Org = suppression de toutes ses Subscriptions

**Indices critiques**
- PRIMARY KEY (id)
- FOREIGN KEY (owner_id) références User
- UNIQUE INDEX (slug)
- INDEX (owner_id)
- INDEX (created_at)

**Cardinalité**
- Une Organization = Un User (owner)
- Une Organization = Zéro ou plusieurs Subscriptions
- Une Organization = Zéro ou plusieurs Invoices

---

## Table : PRODUCT

**Responsabilité** : Représente un SaaS (ex: SAAS1, SAAS2)

**Champs principaux**
- id (UUID primary key)
- code (unique, ex: "SAAS1", "ANALYTICS")
- name (ex: "HR Management System")
- description (what does this product do)
- logo_url (optional)
- is_active (TRUE = on peut souscrire à ce produit)
- created_at
- updated_at

**Obligations**
- code UNIQUE et IMMUABLE
- code alphanumérique (^[A-Z0-9_]+$)
- code max 50 caractères
- Un Product = plusieurs Plans possibles

**Indices critiques**
- PRIMARY KEY (id)
- UNIQUE INDEX (code)
- INDEX (is_active)

**Cardinalité**
- Un Product = Zéro ou plusieurs Plans
- Un Product = Zéro ou plusieurs Subscriptions
- Un Product est partagé entre plusieurs Organizations

---

## Table : PLAN

**Responsabilité** : Niveau de service pour un Product

**Champs principaux**
- id (UUID primary key)
- product_id (FK vers Product, NOT NULL)
- code (ex: "BASIC", "PRO", "ENTERPRISE")
- name (ex: "Professional Plan")
- description (what's included)
- price (décimal, ex: 99.99)
- currency (ex: "USD")
- interval (ex: "month" ou "year")
- features (JSON array, ex: ["feature1", "feature2"])
- stripe_price_id (ex: "price_1234abc...")
- is_active (TRUE = peut souscrire)
- created_at
- updated_at

**Obligations**
- product_id NOT NULL
- (product_id, code) UNIQUE (un seul BASIC par produit)
- price >= 0
- interval in ("month", "year")
- stripe_price_id UNIQUE (si rempli)
- features JSON : structure cohérente
- Un Plan immuable une fois créé (pas de changement de price après souscriptions)

**Indices critiques**
- PRIMARY KEY (id)
- FOREIGN KEY (product_id)
- UNIQUE INDEX (product_id, code)
- UNIQUE INDEX (stripe_price_id) if not null
- INDEX (is_active, product_id)

**Cardinalité**
- Un Plan appartient à exactement un Product
- Un Plan = Zéro ou plusieurs Subscriptions

---

## Table : SUBSCRIPTION

**Responsabilité** : Lien entre un User et un Product + Plan

**Champs principaux**
- id (UUID primary key)
- organization_id (FK vers Organization, NOT NULL)
- product_id (FK vers Product, NOT NULL)
- plan_id (FK vers Plan, NOT NULL)
- status (enum: "pending", "active", "past_due", "cancelled", "expired")
- is_active (TRUE = actuellement utilisable)
- stripe_subscription_id (unique, ex: "sub_1234...")
- stripe_customer_id (ex: "cus_1234...")
- stripe_session_id (ex: "cs_live_1234...")
- current_period_start (datetime)
- current_period_end (datetime, quand l'abonnement expire)
- started_at (datetime)
- cancelled_at (datetime, nullable)
- auto_renew (TRUE = renouvellement automatique)
- created_at
- updated_at

**Obligations**
- organization_id, product_id, plan_id NOT NULL
- (organization_id, product_id) UNIQUE (une seule sub par product par org)
- stripe_subscription_id UNIQUE (si rempli)
- status dans l'enum spécifié
- is_active synchronisé avec status (active = TRUE, autres = FALSE)
- is_active = FALSE tant que le webhook Stripe n'a pas été reçu
- current_period_end utilisé pour déterminer l'expiration

**Indices critiques**
- PRIMARY KEY (id)
- FOREIGN KEY (organization_id)
- FOREIGN KEY (product_id)
- FOREIGN KEY (plan_id)
- UNIQUE INDEX (organization_id, product_id)
- UNIQUE INDEX (stripe_subscription_id) if not null
- INDEX (status, current_period_end) pour cleanup job
- INDEX (organization_id, is_active) pour lookup rapide
- INDEX (created_at) pour analytics

**Cardinalité**
- Une Subscription = une Organization, un Product, un Plan
- Une Organization = plusieurs Subscriptions (un par Product)
- Un Product = plusieurs Subscriptions (de plusieurs Organizations)

---

## Table : REFRESH_TOKEN

**Responsabilité** : Tokens de rafraîchissement stockés pour revocation

**Champs principaux**
- id (UUID primary key)
- user_id (FK vers User, NOT NULL)
- token_hash (SHA256 hash du token, UNIQUE)
- expires_at (datetime)
- is_revoked (TRUE = invalidé explicitement)
- created_at
- last_used (datetime nullable, quand utilisé pour refresh)

**Obligations**
- user_id NOT NULL
- token_hash UNIQUE
- Jamais stocker le token plaintext (toujours hash)
- expires_at > now() obligatoire pour valide
- is_revoked = FALSE obligatoire pour valide
- Une seule ligne active par User à la fois (optionnel : rotation)

**Indices critiques**
- PRIMARY KEY (id)
- FOREIGN KEY (user_id)
- UNIQUE INDEX (token_hash)
- INDEX (user_id, expires_at) pour lookup et cleanup

**Cardinalité**
- Un User = Un RefreshToken actif (maximum)
- Vieux tokens : archived ou supprimés après expiration

---

## Table : INVOICE

**Responsabilité** : Historique de facturation depuis Stripe

**Champs principaux**
- id (UUID primary key)
- organization_id (FK vers Organization, NOT NULL)
- subscription_id (FK vers Subscription, nullable)
- stripe_invoice_id (unique)
- stripe_pdf_url (lien vers PDF Stripe)
- amount (montant facturé)
- currency (ex: "USD")
- status (ex: "paid", "open", "draft")
- period_start (début de la période)
- period_end (fin de la période)
- paid_at (datetime nullable)
- created_at
- updated_at

**Obligations**
- organization_id NOT NULL
- stripe_invoice_id UNIQUE
- amount >= 0
- status reflète l'état réel chez Stripe
- paid_at rempli seulement si status = "paid"

**Indices critiques**
- PRIMARY KEY (id)
- FOREIGN KEY (organization_id)
- UNIQUE INDEX (stripe_invoice_id)
- INDEX (organization_id, created_at)

---

## Table : AUDIT_LOG

**Responsabilité** : Traçabilité de toutes les actions sensibles

**Champs principaux**
- id (UUID primary key)
- user_id (FK vers User, nullable)
- action (enum: "login", "logout", "password_reset", "email_verified", "subscription_created", etc.)
- ip_address (IPv4 or IPv6)
- user_agent (navigateur/client)
- status (ex: "success", "failure")
- error_message (nullable)
- data (JSON, contexte supplémentaire)
- created_at

**Obligations**
- action dans l'enum spécifié
- ip_address toujours enregistrée
- user_agent toujours enregistrée
- data peut contenir des détails (mais jamais password)
- Pas de suppression (immutable audit trail)

**Indices critiques**
- PRIMARY KEY (id)
- FOREIGN KEY (user_id)
- INDEX (user_id, created_at)
- INDEX (action, created_at)
- INDEX (ip_address, created_at)

**Rétention** : Garder 90 jours minimum, archiver après

---

## Table : STRIPE_CUSTOMER

**Responsabilité** : Lien local vers Stripe customers

**Champs principaux**
- id (UUID primary key)
- user_id (FK vers User, UNIQUE)
- stripe_customer_id (unique)
- created_at
- updated_at

**Obligations**
- user_id UNIQUE (un seul customer Stripe par user)
- stripe_customer_id UNIQUE
- Créé automatiquement lors du premier paiement

**Indices critiques**
- PRIMARY KEY (id)
- UNIQUE INDEX (user_id)
- UNIQUE INDEX (stripe_customer_id)

---

## Relations et contraintes intégrité

```
User (1) ─── (1) Organization
         │
         └─ (N) AuditLog
         └─ (1) RefreshToken
         └─ (1) StripeCustomer

Organization (1) ──── (N) Subscription
              │
              └─ (N) Invoice

Product (1) ──── (N) Plan
        │
        └─ (N) Subscription

Plan (1) ──── (N) Subscription

Subscription (1) ──── (N) Invoice
```

### Règles d'intégrité critique

| Relation | Règle |
|----------|-------|
| User → Organization | Delebit User → pas de suppression (historique) |
| Organization → Subscription | Delete Organization → Delete Subscriptions |
| Product → Subscription | Delete Product → Erreur (produit en utilisation) |
| Plan → Subscription | Delete Plan → Erreur (plan en utilisation) |
| Subscription → Invoice | Delete Subscription → Keep Invoices (historique) |

## Migrations de schéma importantes

### Avant 1M users
- Pas de sharding nécessaire
- Replication à 3 : Primary + 2 Standbys
- Indices simples suffisent

### À 1M users
- Considérer sharding par organization_id
- Mais : Stripe IDs doivent rester centralisés
- Solution : Subscription table shardée, User/Product centralisés

### Exemple sharding

```
Shard 0 : Subscriptions for org_id % 10 == 0
Shard 1 : Subscriptions for org_id % 10 == 1
...
Shard 9 : Subscriptions for org_id % 10 == 9
```

