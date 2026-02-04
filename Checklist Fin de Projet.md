# Checklist Complète de Fin de Projet - Zumodra Auth Server

## Introduction

Ce document contient une checklist détaillée et exhaustive permettant de valider que votre application multi-tenant SaaS est **production-ready**. Chaque section contient des critères mesurables, des procédures de test, et les raisons pour lesquelles chaque point est critique.

Ce checklist couvre **10 domaines majeurs** :
1. Produit fonctionnel et stable
2. Sécurité applicative validée
3. Protection des données et conformité
4. Validation d'entrée, sortie et injections
5. Résilience, performances et limites
6. Observabilité, logs et alertes
7. Infrastructure, déploiement et secrets
8. Facturation, intégrations et flux métier
9. UX, contenu et cohérence globale
10. Organisation interne et préparation incident

---

# Section 1 : Produit Fonctionnel et Stable

## Objectif

Garantir que tous les parcours utilisateur critiques fonctionnent sans erreur, que l'application est stable, que les performances sont acceptables et que les messages d'erreur ne révèlent pas d'informations sensibles.

## Pourquoi c'est critique

Un produit instable en production génère une mauvaise image de marque, perte de confiance, et peut violer les SLA avec les clients. Les utilisateurs qui rencontrent des erreurs cryptiques ou des crashes quittent l'application et ne reviennent pas.

## Critères de Validation

### 1.1 Tous les parcours critiques testés manuellement

**Parcours à tester** :
- Inscription (signup) : Email valide, email invalide, email déjà utilisé, passwords faibles
- Vérification d'email : Clic sur lien, expiration de token, renvoyer email
- Connexion (login) : Succès, mauvais password, email inexistant, account lockout après 5 tentatives
- Déconnexion (logout) : Token révoqué, redirection correcte
- Reset password : Request, clic sur lien, nouveau password, validation
- Création d'organisation : Succès, slug déjà utilisé
- Gestion des abonnements : Création, upgrade, downgrade, cancellation
- Changement de plan : Prorations calculées correctement
- Gestion des utilisateurs de l'organisation : Invite, remove, change rôle

**Procédure de test** :
1. Ouvrir l'app en mode incognito
2. Passer par chaque flux sans erreur
3. Vérifier emails reçus (vérification, reset)
4. Recharger la page en milieu de processus → doit continuer
5. Tester sur mobile et desktop
6. Tester sur 3 navigateurs au minimum (Chrome, Firefox, Safari)

**Résultat attendu** : Aucun crash, aucune erreur brute (stack trace), tous les emails reçus

### 1.2 Aucun blocant critique en production

**Définition de "blocant critique"** :
- L'utilisateur ne peut pas accéder aux fonctionnalités payantes
- Les données de facturation sont mal traitées
- Un login valide est rejeté
- Un payment réussit mais n'est pas enregistré
- Une page charge en > 10 secondes

**Procédure de validation** :
- Passer en revue tous les issues GitHub/Jira marqués comme "critical"
- Chaque issue doit avoir un statut : "fixed" ou "documented as expected behavior"
- Aucun issue critique sans plan de correction
- Feature flags pour contourner les bugs connus (en attendant fix)

**Résultat attendu** : 0 bloquants critiques non adressés

### 1.3 Erreurs gérées avec messages clairs

**Mauvaise pratique** :
Error: IntegrityError at /auth/register/
UNIQUE constraint failed: users.email
Traceback (most recent call last):
  ...

**Bonne pratique** :
Error: "Un compte avec cet email existe déjà. 
Voulez-vous vous connecter ou réinitialiser votre mot de passe?"

**Procédure de validation** :
- Ouvrir la console developer (F12)
- Déclencher des erreurs volontaires (mauvais email, password faible, etc.)
- Vérifier que NO stack trace n'apparaît
- Vérifier que l'utilisateur comprend ce qu'il faut faire

**Résultat attendu** : Messages utilisateur clairs, pas de détails techniques

### 1.4 Performances acceptables

**Targets** :
- Chargement initial : < 3 secondes
- Opérations courantes (login, créer org) : < 500ms
- Opérations lourdes (rapport, export) : < 2 secondes
- P95 latency : < 1000ms

**Procédure de test** :
Utiliser DevTools → Network tab :
1. Ouvrir l'app en mode incognito
2. Attendre le chargement complet
3. Vérifier le temps total (Network tab → DOMContentLoaded + Load)
4. Cliquer sur login
5. Passer par le formulaire
6. Vérifier le temps de réponse du POST /auth/login/
7. Répéter 3 fois, moyenne doit être < 500ms

**Monitoring en production** :
- Configurer APM (e.g., New Relic, DataDog, Sentry)
- Créer dashboard affichant : latency 50th/95th/99th percentiles
- Alerter si P95 > 1000ms
- Trending : courbe de latency au fil du temps

**Résultat attendu** : P95 latency < 1000ms, aucun timeout

---

# Section 2 : Sécurité Applicative Validée

## Objectif

Garantir que l'application est résistante aux attaques web courantes, que les authentifications sont robustes, que les tokens sont sécurisés et que les permissions sont correctement appliquées.

## Pourquoi c'est critique

Une faille de sécurité peut exposer les données de millions d'utilisateurs, causer une brèche réputationnelle majeure, entraîner des poursuites légales et la perte de clients. Les régulateurs (GDPR, etc.) imposent des standards de sécurité minimums.

## Critères de Validation

### 2.1 HTTPS partout, certificat valide

**Procédure de validation** :
1. Ouvrir l'app en HTTPS
2. Vérifier le certificat (clic sur cadenas) :
   - Domaine correct
   - Certificat valide jusqu'à dans les 30+ jours
   - CA reconnu (Let's Encrypt acceptable)
3. Ouvrir l'app en HTTP (http://app.example.com)
4. Vérifier que le navigateur refuse ou redirige en HTTPS
5. Vérifier HSTS header : `curl -I https://app.example.com | grep Strict`
   - Doit afficher : `Strict-Transport-Security: max-age=31536000`

**Monitoring** :
- Alerter 14 jours avant expiration du certificat
- Vérifier automatiquement chaque jour que le certificat est valide

**Résultat attendu** : Cadenas vert ✓, certificat > 30 jours de validité

### 2.2 Hachage des passwords sécurisé

**Procédure de validation** :
1. Créer un compte avec le mot de passe "Test@1234"
2. Accéder à la DB : `SELECT password_hash FROM users WHERE email = '...';`
3. Vérifier que le hash :
   - Ne ressemble pas au password d'origine
   - Est long (> 100 chars pour PBKDF2)
   - Commence par un préfixe d'algo (e.g., `pbkdf2_sha256$iterations$salt$hash`)

**Vérifier les paramètres** :
# Dans le code
from django.contrib.auth.hashers import PBKDF2PasswordHasher
hasher = PBKDF2PasswordHasher()
# Vérifier : iterations >= 100,000 (OWASP 2023)
print(hasher.iterations)  # Should be >= 100,000

**Test de temps de hachage** :
import time
from django.contrib.auth.models import User

start = time.time()
user = User.objects.create_user(
    username='test',
    password='TestPassword@1234'
)
elapsed = time.time() - start
print(f"Hash time: {elapsed*1000:.0f}ms")  # Doit être 100-200ms

**Résultat attendu** : Temps de hachage 100-200ms, paramètres modernes (PBKDF2, iterations >= 100k)

### 2.3 Vérification d'email obligatoire

**Procédure de validation** :
1. Créer un compte avec email `test@example.com`
2. Vérifier qu'on reçoit un email
3. Vérifier que le lien contient un token JWT
4. Essayer de login SANS cliquer le lien :
   - Doit être rejeté avec message "Email not verified"
5. Cliquer le lien
6. Vérifier que login fonctionne maintenant
7. Essayer de rerenvoyer un email → limite de 5/heure par IP

**Résultat attendu** : Email verification obligatoire avant login, tokens expirés à 24h

### 2.4 JWT tokens signés correctement

**Procédure de validation** :
1. Ouvrir DevTools → Application tab → Cookies / Storage
2. Trouver le token `access_token`
3. Décoder le JWT (utiliser jwt.io) :
   - Header doit afficher `"alg": "RS256"` (asymétrique, pas HS256)
   - Payload doit contenir `"exp"` (expiration)
   - Signature doit être valide
4. Vérifier les claims utiles dans le payload :
   {
     "sub": "user_id",
     "exp": timestamp (15 min dans le futur),
     "org_id": "org_id",
     "scopes": ["saas1:read", "saas1:write"]
   }
5. Attendre que le token expire (simuler avec modification)
6. Faire une requête API → doit être rejeté avec 401

**Vérifier la clé privée** :
# La clé privée doit être stockée en secret, pas en repo
ls -la /path/to/jwt_private_key.pem
# Permis : 600 (owner read/write seulement)
file /path/to/jwt_private_key.pem  # RSA PRIVATE KEY, 2048+ bits

**Résultat attendu** : RS256 signing, expiry 15min pour access token, 30j pour refresh token

### 2.5 Permissions et scopes testés

**Test de cas d'usage** :
1. Créer 2 utilisateurs : UserA (PRO plan), UserB (BASIC plan)
2. UserA tente d'accéder à la data de UserB → 403 Forbidden ✓
3. UserB tente d'accéder à features PRO (write, admin) → 403 Forbidden ✓
4. UserA peut créer/modifier records → 200 OK ✓
5. UserB peut lire seulement → GET OK, POST 403 ✓

**Code à valider** :
# Dans les endpoints
@permission_required('saas1:write')
def create_record(request):
    scopes = request.token_scopes
    if 'saas1:write' not in scopes:
        return HttpResponseForbidden("Insufficient permissions")
    ...

**Résultat attendu** : Permissions correctement appliquées à chaque endpoint

---

# Section 3 : Protection des Données et Conformité de Base

## Objectif

Garantir que les données sensibles sont protégées, que les sauvegardes fonctionnent, que la rétention est appropriée et que le processus de suppression est documenté.

## Pourquoi c'est critique

La perte de données = perte de confiance + responsabilité légale. GDPR impose la suppression sur demande. Les attaquants cherchent les données non chiffrées en base.

## Critères de Validation

### 3.1 Données sensibles identifiées et protégées

**Données sensibles** :
- Passwords : TOUJOURS hasher (jamais stocker plaintext)
- Tokens API (Stripe, etc.) : Ne JAMAIS logger, chiffrer en base si possible
- PII (email, adresse) : Peut rester plaintext (searchable) mais immuable après creation
- Subscription IDs : OK plaintext (interne)
- Billing details : À discuter avec équipe sécurité/legal

**Procédure de validation** :
1. Ouvrir la base de données
2. Vérifier la colonne `password` : contient des hashes, JAMAIS du plaintext
3. Vérifier que `stripe_secret_key` ou tokens similaires :
   - Existent PAS en DB directement (utiliser Stripe API)
   - OU sont chiffrés avec une clé séparée
4. Vérifier les logs : `grep -r "stripe_secret_key" logs/` → doit être VIDE

**Résultat attendu** : Aucun password plaintext, aucun secret exposé en logs

### 3.2 Sauvegardes chiffrées et testées

**Procédure de validation** :
1. Vérifier que la stratégie de backup est documentée (voir ./docs/backup-strategy.md)
2. Vérifier que les backups existent :
   aws s3 ls s3://backups-bucket/ --recursive | tail -10
   # Doit montrer des backups récents (< 24h)
3. Vérifier que le chiffrage S3 est activé :
   aws s3api get-bucket-encryption --bucket backups-bucket
   # Doit afficher SSE-S3 ou SSE-KMS
4. **Tester une restauration** (CRITIQUE) :
   - Prendre le backup le plus récent
   - Le restaurer sur une base de données de staging
   - Vérifier que les données sont intactes
   - Vérifier que les utilisateurs peuvent se connecter
   - Documenter le temps de restauration

**Résultat attendu** : Backups quotidiens, chiffrés, restauration testée

### 3.3 Politique de rétention des données

**Procédure de validation** :
1. Documenter par type de donnée :
   - User data : deleted immediately on account deletion
   - Audit logs : archived after 90 days to S3, deleted after 2 years
   - Invoices : kept for 7 years (tax requirement)
   - Session tokens : auto-deleted on expiry
   - Payment info : deleted immediately (never store, use Stripe)
2. Implémenter un script de nettoyage (cleanup job) :
   # Daily cron job
   0 2 * * * /app/scripts/cleanup-old-data.py
3. Vérifier que le script s'exécute sans erreur et logging des suppression

**Résultat attendu** : Politique documentée, script en place

### 3.4 Processus de suppression de compte

**Procédure de validation** :
1. Créer un utilisateur test
2. Générer quelques données (organizations, records, etc.)
3. Faire une demande de suppression (GDPR data subject right)
4. Vérifier que :
   - User account est marqué as deleted
   - Toutes les organizations orphelines sont supprimées
   - Audit logs sont anonymisés (user_id → null)
   - Mais les invoices/billings sont conservés (requirement légale)
5. Vérifier qu'on ne peut pas se reconnecter avec cet email

**Code à valider** :
# Dans le service de suppression
def delete_user(user_id):
    user = User.objects.get(id=user_id)
    
    # Delete personal data
    user.delete()
    
    # Anonymize audit logs
    AuditLog.objects.filter(user_id=user_id).update(user_id=None)
    
    # Keep invoices (legal requirement)
    Invoice.objects.filter(user_id=user_id).update(user_id=None)
    
    # Log the deletion
    audit_log("user_deleted", user_id=user_id)

**Résultat attendu** : Suppression fonctionne, données sensibles supprimées, audit trails conservées

---

# Section 4 : Validation d'Entrée, Sortie et Protection contre Injections

## Objectif

Garantir que l'application est résistante aux attaques par injection (SQL, XSS, etc.) et que les données utilisateur sont validées et échappées correctement.

## Pourquoi c'est critique

Les injections sont dans le Top 10 OWASP. Une faille SQL injection peut exposer TOUTE la base de données. Une faille XSS peut voler les tokens des utilisateurs.

## Critères de Validation

### 4.1 Validation stricte côté backend

**Procédure de validation** :
1. Ouvrir les routes sensibles dans le code (registration, créer org, etc.)
2. Vérifier que CHAQUE champ est validé :
   # ✓ Good : validation stricte
   email = forms.EmailField()
   name = forms.CharField(min_length=2, max_length=100)
   org_slug = forms.RegexField(r'^[a-z0-9-]{3,50}$')
   
   # ✗ Bad : pas de validation
   email = forms.CharField()  # Accepte n'importe quoi
   name = forms.CharField()  # Pas de limites
3. Tester avec des entrées malveillantes :
   Email : "admin'--" → doit être rejeté
   Name : "<script>alert('xss')</script>" → doit être rejeté
   Slug : "admin/" → doit être rejeté
4. Vérifier que les erreurs 400 Bad Request sont retournées (pas 500)

**Résultat attendu** : Validation stricte, erreurs 400 pour données invalides

### 4.2 Aucune SQL injection

**Procédure de validation** :
1. Chercher dans le code : `f"SELECT"`, `f'SELECT'`, `.format()`
   grep -r "f\"SELECT\|f'SELECT\|\.format(" --include="*.py" app/
   # Doit être VIDE (aucun match)
2. Vérifier que TOUTES les queries utilisent des parameterized queries :
   # ✓ Good
   User.objects.filter(email=email)
   cursor.execute("SELECT * FROM users WHERE email = %s", [email])
   
   # ✗ Bad (NEVER)
   cursor.execute(f"SELECT * FROM users WHERE email = '{email}'")
3. Test d'intrusion SQL :
   Email : "' OR '1'='1"
   - Si le login réussit → VULNERABILITY
   - Si rejeté avec "Invalid email" → ✓ Protected

**Résultat attendu** : Zéro résultats pour query dangereuses, test d'injection échoue

### 4.3 Protection XSS

**Procédure de validation** :
1. Vérifier que l'output encoding est en place (Django templates auto-escape) :
   <!-- ✓ Good : Django auto-échappe -->
   <p>{{ user.bio }}</p>
   
   <!-- ✗ Bad : jamais utiliser sans escaping -->
   <p>{{ user.bio|safe }}</p>  <!-- Seulement pour trusted HTML -->
2. Test d'injection XSS :
   - Créer un utilisateur avec bio = `<img src=x onerror="alert('xss')">`
   - Charger le profil
   - Vérifier qu'aucune alerte n'apparaît (elle aurait été échappée)
3. Vérifier le CSP header :
   curl -I https://app.example.com | grep -i "content-security-policy"
   # Doit afficher : Content-Security-Policy: default-src 'self'; ...

**Résultat attendu** : Auto-escaping activé, CSP header présent, test XSS échoue

### 4.4 CSRF protection

**Procédure de validation** :
1. Vérifier que les cookies refresh_token ont SameSite=Strict :
   curl -I -c cookies.txt https://app.example.com/auth/login
   # Dans les cookies :
   # refresh_token=...; SameSite=Strict; HttpOnly ✓
2. Vérifier que les POST requests depuis des formulaires requièrent un token CSRF :
   <form method="POST">
     {% csrf_token %}  <!-- Django CSRF middleware -->
     ...
   </form>

**Résultat attendu** : SameSite=Strict, CSRF tokens sur tous les formulaires

---

# Section 5 : Résilience, Performances et Limites

## Objectif

Garantir que l'application peut supporter la charge prévue, qu'elle gère les erreurs gracieusement et qu'elle est protégée contre les abus (rate limiting, DDoS).

## Pourquoi c'est critique

Une application qui plante sous charge perd des utilisateurs et des revenus. Un système sans rate limiting peut être abusé (thousands de comptes spam, attaque brute force).

## Critères de Validation

### 5.1 Rate limiting configuré

**Procédure de validation** :
1. Vérifier que les endpoints sensibles ont des limites :
   # auth/views.py
   @rate_limit('10/min')  # 10 requests per minute
   def register(request):
       ...
   
   @rate_limit('10/min')
   def login(request):
       ...
   
   @rate_limit('5/hour')  # Stricter pour reset password
   def reset_password_request(request):
       ...
2. Tester le rate limiting :
   # Faire 11 requêtes de login rapidement
   for i in {1..11}; do
     curl -X POST https://app.example.com/auth/login/ \
       -d '{"email":"test@example.com","password":"xxx"}'
   done
   
   # 11e requête doit retourner 429 Too Many Requests
3. Vérifier que la limite est par IP (pour requêtes non-authentifiées) :
   # Depuis 2 IP différentes
   # Chacune peut faire 10 requests avant limite

**Résultat attendu** : Requête 11+ retourne 429, headers X-RateLimit-Remaining affichés

### 5.2 Protection brute force

**Procédure de validation** :
1. Tenter 5 logins échoués :
   for i in {1..5}; do
     curl -X POST https://app.example.com/auth/login/ \
       -d '{"email":"user@example.com","password":"wrongpassword"}'
   done
   - Réponses 1-4 : "Invalid email or password"
   - Réponse 5 : Account temporairement verrouillé

2. Vérifier que le compte est automatiquement déverrouillé après 15 minutes :
   # Attendre 15 min, puis essayer à nouveau
   # Doit fonctionner

3. Vérifier que les tentatives sont loggées :
   # Dashboard admin
   # SELECT * FROM audit_log WHERE action = 'login_failed' AND user = 'user@example.com' ORDER BY created_at DESC LIMIT 10;
   # Doit afficher 5+ attempts

**Résultat attendu** : Account lockout après 5 attempts, auto-unlock après 15 min, logs d'essais

### 5.3 Tests de charge

**Procédure de validation** :
1. Définir le load target (exemple : 1000 utilisateurs simultanés)
2. Utiliser un outil de load testing (locust, k6, JMeter) :
   # load_test.py (Locust)
   from locust import HttpUser, task
   
   class AuthUser(HttpUser):
       @task
       def login(self):
           self.client.post('/auth/login/', json={
               'email': 'test@example.com',
               'password': 'password'
           })
3. Lancer le test : `locust -f load_test.py -u 1000 -r 50`
   - Courbe de montée en charge : 50 utilisateurs/secondes jusqu'à 1000
4. Monitorer pendant le test :
   - CPU : doit rester < 80%
   - Memory : doit rester < 80%
   - Latency : doit rester < 1000ms (p95)
   - Erreur rate : doit rester < 1%
5. Générer un rapport :
   - Utilisateurs max supportés : X
   - Latency p50 / p95 / p99 : Y / Z / W
   - Erreur rate : <1%

**Résultat attendu** : Target load supporté, latency < 1s, CPU/RAM < 80%

### 5.4 Dégradation progressive

**Procédure de validation** :
1. Vérifier que si la base de données est lente :
   - Requêtes simples (login) continuent de fonctionner
   - Requêtes lourdes (reports) retournent 503 Service Unavailable ou se timeoutent
2. Vérifier que si Redis est down :
   - Rate limiting temporairement disable (more permissive) mais continue de fonctionner
   - Cache misses, mais fonctionnalité core toujours OK
3. Vérifier que le service renvoit toujours une réponse (pas de timeout bloquant) :
   - Max timeout : 30 secondes
   - Si dépassé : retour 504 Gateway Timeout

**Résultat attendu** : Services dégradés gracieusement, pas de blocage infini

---

# Section 6 : Observabilité, Logs et Alertes

## Objectif

Garantir que vous pouvez voir ce qui se passe en production, identifier rapidement les problèmes et diagnostiquer les incidents.

## Pourquoi c'est critique

Sans observabilité, vous travaillez à l'aveugle. Un bug en production peut affecter des heures les utilisateurs avant que vous le découvriez. Les SLA imposent une notification dans les 60 min.

## Critères de Validation

### 6.1 Logging structuré

**Procédure de validation** :
1. Vérifier que les logs sont structurés (JSON, pas du texte libre) :
   {
     "timestamp": "2026-01-13T20:30:00Z",
     "level": "INFO",
     "action": "login_success",
     "user_id": "uuid-123",
     "email": "user@example.com",
     "ip_address": "203.0.113.45",
     "user_agent": "Mozilla/5.0...",
     "request_id": "req-456",  // correlation ID
     "duration_ms": 250
   }
2. Vérifier qu'il n'y a JAMAIS de password, token ou secret dans les logs :
   # Test dans les logs locaux
   grep -r "password\|token\|secret" logs/ | head
   # Doit être VIDE
3. Vérifier que les logs critiques sont présents :
   - Signups (qui, quand, depuis où)
   - Logins (succès et échecs)
   - Failed logins (5+ pour detection brute force)
   - Password changes
   - Token refreshes (optionnel, peut être trop verbose)
   - Subscription changes
   - Webhook deliveries (Stripe)

**Résultat attendu** : Logs JSON, aucun secret, tous les événements critiques loggés

### 6.2 Logs centralisés

**Procédure de validation** :
1. Vérifier que les logs ne sont pas SEULEMENT en fichiers locaux :
   # Les fichiers locaux sont OK comme fallback, mais doivent aussi être centralisés
   ls -la /var/log/app/  # Local files OK
2. Vérifier qu'il y a un système centralisé (ELK, DataDog, Splunk, Loki, etc.) :
   # Depuis le dashboard de logs centralisé
   # Pouvoir chercher : action:login_success user_id:123 last 24h
   # Doit trouver les logs
3. Vérifier que les logs sont archivés après 90 jours :
   # Anciens logs déplacés vers S3 (cheaper storage)
   aws s3 ls s3://logs-archive/ --recursive | head

**Résultat attendu** : Logs accessibles depuis un système centralisé

### 6.3 Dashboard et monitoring

**Procédure de validation** :
1. Vérifier que vous avez un dashboard avec les signaux clés :
   - Taux d'erreur (% de 5xx responses)
   - Latency (p50, p95, p99)
   - Throughput (requêtes/sec)
   - CPU/RAM utilisation
   - DB connection pool (used vs available)
   - Redis memory (used vs available)
   - Active users (connected sessions)
   - Failed logins (detection intrusion)
2. Vérifier que le dashboard est accessible et mis à jour en temps réel
3. Vérifier que vous pouvez filtrer par service, par endpoint, par utilisateur, etc.

**Résultat attendu** : Dashboard visible, métriques en temps réel

### 6.4 Alertes configurées

**Procédure de validation** :
1. Vérifier que les alertes suivantes sont configurées :
   - Service down (no response) → PAGE ONCALL
   - Taux d'erreur > 5% → ALERT
   - Latency p95 > 1000ms → ALERT
   - CPU > 80% → ALERT
   - DB connections > 90% of pool → ALERT
   - Redis memory > 90% → ALERT
   - Failed login spike (5x normal) → ALERT
   - Certificate expiry in 14 days → ALERT
   - Backup job failed → ALERT (check daily)
2. Vérifier que les alertes sont routées correctement :
   - Critical (page oncall, SMS, phone)
   - Warning (email, Slack)
3. Tester une alerte :
   # Forcer une erreur (exemple : kill un worker)
   kill -9 $(pgrep gunicorn | head -1)
   
   # Vérifier que vous recevez l'alerte dans les 2 minutes

**Résultat attendu** : Alertes configurées, testées, routed correctement

---

# Section 7 : Infrastructure, Déploiement et Secrets

## Objectif

Garantir que l'infrastructure est documentée, que les déploiements sont reproductibles et sûrs, et que les secrets ne sont jamais exposés.

## Pourquoi c'est critique

Une infra mal configurée = attaques faciles. Des secrets en clair = breach instantanée. Un déploiement non reproductible = perte de temps, erreurs humaines.

## Critères de Validation

### 7.1 Environnements séparés

**Procédure de validation** :
1. Vérifier que vous avez au minimum 3 environments :
   - Development (local machine)
   - Staging (proche production)
   - Production (utilisateurs réels)
2. Vérifier que les bases de données sont séparées :
   # Staging DB doit être une copie anonymisée de prod
   # (ou fixtures de test)
   # Jamais la même DB que prod
3. Vérifier que les secrets sont différents par environment :
   Prod SECRET_KEY   : super-secret-prod-123
   Staging SECRET_KEY : super-secret-staging-456
   Dev SECRET_KEY     : my-dev-key-789

**Résultat attendu** : Environments clairement séparés, secrets différents

### 7.2 Déploiement reproductible

**Procédure de validation** :
1. Vérifier que vous avez un script ou un pipeline CI/CD documenté :
   # Scripts/pipeline doit faire :
   1. Récupérer le code (git pull)
   2. Installer les dependencies (pip install, npm install)
   3. Run tests (pytest, jest)
   4. Build (si besoin : Docker build)
   5. Deploy (docker-compose up, kubectl apply, etc.)
   6. Run health checks
   7. Smoke tests
   8. Rollback si erreur
2. Tester le déploiement en staging :
   # Depuis une machine vierge
   git clone ...
   ./scripts/deploy.sh staging
   # Doit fonctionner sans intervention manuelle
3. Vérifier que le déploiement est idempotent (peut être rerun sans erreur)

**Résultat attendu** : Déploiement manuel documenté, pipeline CI/CD en place

### 7.3 Rollback possible

**Procédure de validation** :
1. Vérifier que vous pouvez revenir à la version précédente rapidement :
   # Pour Docker : garder l'image précédente
   docker images
   # Doit afficher : app:latest et app:previous-version
   
   # Rollback :
   docker-compose.prod.yml -> utiliser image:previous-version
   docker-compose up -d
2. Vérifier que la base de données peut être rollback si nécessaire :
   # Avant un déploiement, créer un snapshot
   aws rds create-db-snapshot --db-instance-identifier prod-db
   
   # En cas de problème de migration DB
   # Restore depuis le snapshot
3. Tester un rollback en staging :
   # Deploy version 2.0
   # Découvrir un bug
   # Rollback à 1.9
   # Vérifier que tout fonctionne

**Résultat attendu** : Rollback rapide (< 5 min), DB snapshotable

### 7.4 Secrets gérés sécurisément

**Procédure de validation** :
1. Vérifier que `.env` et `secrets/` ne sont JAMAIS commitées :
   grep -r "SECRET_KEY\|stripe_secret\|database_password" .gitignore
   # Doit lister ces fichiers
   
   git log --all --full-history -- ".env" | wc -l
   # Doit être 0 (aucun commit)
2. Vérifier que les secrets sont stockés dans un gestionnaire de secrets :
   - Environment variables (pour Docker : AWS Secrets Manager, Heroku Config, etc.)
   - Docker secrets (docker-compose.prod.yml)
   - K8s secrets (kubectl)
   - HashiCorp Vault
3. Vérifier que la clé privée JWT est protégée :
   ls -la /path/to/jwt_private_key.pem
   # Permis doit être 600 (owner read/write seulement)
   # Doit être sur une partition chiffrée
4. Test : Vérifier que vous pouvez accéder aux secrets en production :
   # Votre CI/CD pipeline doit pouvoir accéder aux secrets
   # Sans les exposer dans les logs
   echo "SECRET_KEY=$SECRET_KEY" | grep -v "SECRET_KEY="
   # Doit afficher "SECRET_KEY=" seulement (secret masqué)

**Résultat attendu** : Secrets jamais en clair, gestionnaire de secrets en place

---

# Section 8 : Facturation, Intégrations et Flux Métier

## Objectif

Garantir que tous les processus métier importants (paiements, abonnements, emails transactionnels) fonctionnent correctement et sans erreur.

## Pourquoi c'est critique

Un flux de paiement cassé = loss de revenue immédiat. Un email de bienvenue manquant = bad onboarding. Une situation impossible (org active sans plan) = confusion utilisateur.

## Critères de Validation

### 8.1 Intégration paiement testée

**Procédure de validation** :
1. Configurer Stripe en test mode :
   - Publishable key : pk_test_...
   - Secret key : sk_test_...
   - Webhook endpoint : https://staging.example.com/webhooks/stripe/
2. Créer un abonnement de test :
   # Depuis l'UI
   - Sign up
   - Sélectionner un plan payant
   - Entrer un numéro de test : 4242 4242 4242 4242
   - Expiration : 12/26 (futur)
   - CVV : 123
   - Vérifier que la subscription est créée
3. Vérifier que le webhook reçoit l'événement :
   # Dans les logs de Stripe (Dashboard → Webhooks)
   # Doit afficher : customer.subscription.created ✓
   
   # Dans les logs de l'app
   # Doit afficher : webhook_received, action=subscription_created ✓
4. Vérifier que l'utilisateur a accès au plan payant :
   - Aller dans /settings/billing/
   - Vérifier "Current Plan: PRO ✓"
   - Fonctionnalités PRO disponibles

**Résultat attendu** : Subscription créée, webhook reçu, permissions appliquées

### 8.2 Gestion des webhooks

**Procédure de validation** :
1. Vérifier que la signature du webhook est validée :
   # Dans le code
   signature = request.headers.get('Stripe-Signature')
   
   try:
       event = stripe.Webhook.construct_event(
           payload, signature, STRIPE_WEBHOOK_SECRET
       )
   except ValueError:
       return HttpResponse(status=400)  # Invalid signature
2. Vérifier que l'idempotence est gérée (même webhook reçu 2x) :
   # Vérifier que event_id n'existe déjà en DB
   if WebhookEvent.objects.filter(stripe_event_id=event.id).exists():
       return HttpResponse(status=200)  # Already processed
   
   # Sinon, traiter et créer entry
3. Tester le retry automatique :
   # Dans les logs : si erreur 500
   # Stripe devrait retrier en 1h, 6h, 24h, etc.

**Résultat attendu** : Signature validée, idempotence garantie, retries gérés

### 8.3 Emails transactionnels

**Procédure de validation** :
1. Tester chaque type d'email :
   - Welcome email (après signup)
   - Email verification
   - Password reset
   - Password changed
   - Payment failed
   - Subscription updated
   - Invoice PDF attached
2. Pour chaque email, vérifier :
   - ✓ Reçu dans inbox (pas dans spam)
   - ✓ Template correct (pas de {{ variables }} non-remplacées)
   - ✓ Liens fonctionnent
   - ✓ Domaine du sender est correct (pas noreply@localhost)
3. Vérifier que le domaine a SPF/DKIM/DMARC :
   nslookup -type=TXT example.com
   # Doit afficher : v=spf1 ...
   
   nslookup -type=TXT default._domainkey.example.com
   # Doit afficher : v=DKIM1; ...

**Résultat attendu** : Tous les emails reçus, SPF/DKIM/DMARC configurés

### 8.4 Scénarios business sensibles

**Procédure de validation** :
1. Tester : Paiement échoue
   - Créer une subscription
   - Marquer la carte comme invalide (Stripe test mode)
   - Vérifier que email "Payment failed" est envoyé
   - Vérifier que status est "past_due"
   - Vérifier que accès est bloqué (503 ou message)
2. Tester : Abonnement expire
   - Créer une subscription avec 1 day left
   - Attendre/forcer l'expiry
   - Vérifier que email "Subscription expired" est envoyé
   - Vérifier que status est "expired"
   - Vérifier que accès est bloqué
3. Tester : Downgrade plan (proration)
   - User a plan PRO (100 $/mois)
   - Downgrade à BASIC (30 $/mois)
   - Vérifier que proration est calculée correctement
   - Exemple : a payé 100$, days restant = 25/31
   - Crédit = 100 * (6/31) = ~19$

**Résultat attendu** : Scénarios gérés correctement, prorations calculées

---

# Section 9 : UX, Contenu et Cohérence Globale

## Objectif

Garantir que l'application est facile à utiliser, que le contenu est cohérent, et que les utilisateurs comprennent comment effectuer les actions principales.

## Pourquoi c'est critique

Une UX confuse = utilisateurs qui quittent l'app = churn. Un contenu incohérent = manque de professionnel. Une première connexion sans guidance = perte d'utilisateurs.

## Critères de Validation

### 9.1 Copy cohérente

**Procédure de validation** :
1. Définir un style guide interne :
   - Langue : Français (pour Québec) ou Anglais
   - Tutoiement vs vouvoiement (Québec : tutoiement OK)
   - Ton : professionnel mais amical
   - Exemple :
     ✓ "Créer une organisation" (verbe à l'infinitif)
     ✓ "Vous êtes connecté" (vous, vouvoiement)
     ✗ "Creation of organization" (mélange langues)
     ✗ "Tu es connecté" (inconsistent tutoiement)
2. Utiliser des outils d'inconsistency check :
   # Grep pour terms clés
   grep -r "E-mail\|Email" src/
   # Doit être cohérent (un seul format)
3. Tester en marketing eyes :
   - Un collègue non-tech lit toute l'UI
   - Vérifie que les instructions sont claires
   - Note les typos, grammaire

**Résultat attendu** : Copy cohérent, style guide documenté, 0 typos

### 9.2 Politique de confidentialité et CGU

**Procédure de validation** :
1. Vérifier que les documents existent :
   - Privacy Policy
   - Terms of Service
   - Data Processing Agreement (DPA)
2. Vérifier que ils sont accessibles :
   - Footer : lien vers /privacy/ et /terms/
   - Visible et lisible (pas 8pt font)
3. Vérifier qu'ils sont à jour :
   - Privacy : mentionner GDPR, data minimization
   - Terms : mentionner liability limits, SLA
   - Date de last update
4. Révision légale :
   - Faire réviser par un avocat (crucial si utilisateurs EU)
   - Documenter la révision

**Résultat attendu** : Documents présents, révisés légalement, accessibles

### 9.3 Onboarding

**Procédure de validation** :
1. Tester l'onboarding de zéro :
   - Créer un compte
   - Vérifier que les prochaines étapes sont claires :
     ✓ "Bienvenue! Voici les 3 prochaines étapes:"
     ✓ "1. Vérifier votre email (email reçu)"
     ✓ "2. Créer une organisation"
     ✓ "3. Inviter des membres"
   - Pas de guessing
2. Vérifier qu'une FAQ/Help existe :
   - Lien dans le menu
   - Réponses aux questions courantes
   - Contact support

**Résultat attendu** : Onboarding clair, FAQ présente, documentation de démarrage

### 9.4 Branding cohérent

**Procédure de validation** :
1. Vérifier le branding :
   - Logo affiché partout (header, favicon)
   - Couleurs cohérentes (header, buttons, links)
   - Font cohérente (pas 5 fonts différentes)
   - Favicon présent (browser tab)
   - Titre de page (page <title>)
2. Tester sur mobile et desktop
3. Vérifier l'accessibilité des couleurs (contrast ratio >= 4.5:1)

**Résultat attendu** : Branding cohérent, accessible, professionnel

---

# Section 10 : Organisation Interne et Préparation Incident

## Objectif

Garantir que vous avez les processus en place pour supporter les utilisateurs, répondre aux incidents et documenter les décisions importantes.

## Pourquoi c'est critique

Sans processus, les incidents créent du chaos. Les utilisateurs attendent en silence. Les erreurs se répètent. Les décisions ne sont jamais documentées.

## Critères de Validation

### 10.1 Processus client onboarding

**Procédure de validation** :
1. Documenter le processus de onboarding :
   Fichier : docs/onboarding.md
   Contenant :
   - Qui contacter (account manager si applicable)
   - Comment créer un compte
   - Comment configurer l'SSO (si disponible)
   - Comment ajouter des utilisateurs
   - Comment configurer les webhooks
   - Temps d'onboarding estimé
   - Checklist post-onboarding
2. Teste sur un nouveau utilisateur :
   - Peut-il suivre le guide sans aide?
   - Combien de temps prend-il?
   - Quelles sont les questions?

**Résultat attendu** : Document clair, nouveau client peut se débrouiller en 30 min

### 10.2 Support utilisateur

**Procédure de validation** :
1. Définir les canaux de support :
   - Email : support@example.com
   - Help desk : intercom, zendesk, ou équivalent
   - SLA de réponse : < 24h
2. Vérifier que les tickets sont trackés et priorisés :
   - Critical (app down) → réponse < 1h
   - Important (feature broken) → réponse < 4h
   - Normal (question) → réponse < 24h
3. Archiver et analyser les tickets :
   - Questions fréquentes → ajouter en FAQ
   - Bugs récurrents → créer issue
   - Feature requests → ajouter au roadmap

**Résultat attendu** : Support channel actif, SLA définis, analyse régulière

### 10.3 Plan d'incident

**Procédure de validation** :
1. Documenter le plan d'incident :
   Fichier : docs/incident-response.md
   
   Sections :
   - Qui est oncall (name, phone, timezone)
   - Escalation chain (si oncall ne répond pas)
   - Comment déclarer un incident (severity levels)
   - Où regarder en premier (monitoring, logs, status page)
   - Comment communiquer aux utilisateurs
   - Postmortem template
2. Vérifier que les contacts oncall sont à jour :
   - Oncall doit pouvoir accéder à prod dans 2 min
   - Oncall doit avoir les docs (runbooks) accessibles
   - Oncall doit avoir accès à tous les outils (logs, metrics, DB)
3. Tester le plan :
   - Simuler un incident (kill un worker, drop une table test)
   - Vérifier que oncall répond en < 5 min
   - Vérifier que la root cause peut être trouvée en < 30 min
   - Vérifier que une communication est envoyée aux utilisateurs

**Résultat attendu** : Plan documenté, contacts à jour, testé

### 10.4 Inventaire des dépendances

**Procédure de validation** :
1. Documenter les dépendances critiques :
   Fichier : docs/dependencies.md
   
   Exemple :
   - PostgreSQL (primary DB)
     Provider: AWS RDS
     Backup: automated, 30-day retention
     Recovery time: < 30 min (from snapshot)
   
   - Redis (caching, rate limit)
     Provider: AWS ElastiCache
     Failure mode: cache miss, slower response time (acceptable)
   
   - Stripe (payments)
     Provider: external, Stripe Inc.
     Failure mode: can't process payments, notify user "try again later"
     Fallback: offline payment via invoice
   
   - SendGrid (emails)
     Provider: external, SendGrid Inc.
     Failure mode: emails delayed, retry queue
2. Pour chaque dépendance :
   - Quand elle tombe : impact estimé
   - Comment la monitorer : health check URL
   - Qui contacter : support email / phone
   - SLA du provider

**Résultat attendu** : Dépendances listées, impacts documentés, contacts notés

### 10.5 Check final deux personnes

**Procédure de validation** :
1. Avant le lancement en production :
   - Personne 1 : review configuration prod
     ✓ DNS pointe vers le bon serveur
     ✓ SSL certificate valide et auto-renew configuré
     ✓ Backups actives et testées
     ✓ Monitoring et alertes actives
     ✓ Secrets en place (SECRET_KEY, API keys, etc.)
     ✓ Rate limits configurés
   
   - Personne 2 : audit de sécurité final
     ✓ Aucun mot de passe en clair en config
     ✓ Aucun secret en logs
     ✓ HTTPS partout
     ✓ JWT signing correctement configuré
     ✓ Permissions testées
2. Documenter les findings et résolutions
3. Signer un checklist de release

**Résultat attendu** : Deux personnes à jour, aucun finding non résolu

---

# Résumé Final

Ce checklist couvre **10 domaines majeurs** pour garantir que votre application est **production-ready** :

1. **Produit** : Stable, performant, messages clairs
2. **Sécurité** : HTTPS, auth robustes, tokens sécurisés
3. **Données** : Protégées, backups testées, suppression documentée
4. **Input/Output** : Validé, échappé, immunisé contre injections
5. **Résilience** : Rate limits, load tests, dégradation progressive
6. **Observabilité** : Logs, dashboard, alertes
7. **Infrastructure** : Secrets sécurisés, déploiements reproductibles, rollback possible
8. **Métier** : Paiements testés, webhooks gérés, emails transactionnels
9. **UX** : Copy cohérente, branding professionnel, onboarding clair
10. **Organisation** : Processes documentés, plan d'incident, contacts oncall

**Avant le lancement en production : vérifier que chaque section est à ✓**

---

# Appendice A : Template d'Audit de Sécurité

**À exécuter 2 semaines avant launch** :

Date: _______________
Auditeur 1: _______________
Auditeur 2: _______________

Section 1 : Produit
[ ] Tous les parcours testés manuellement (3+ fois)
[ ] Aucun error message révélant infos sensibles
[ ] P95 latency < 1000ms (mesuré: ___ ms)
[ ] 0 bloquants critiques

Section 2 : Sécurité
[ ] HTTPS everywhere, cadenas vert ✓
[ ] TLS 1.3 minimum, aucun 1.2
[ ] Passwords hasher avec PBKDF2, 100k+ iterations
[ ] Email verification before login
[ ] JWT RS256, token expiry configuré (access: 15m, refresh: 30d)
[ ] Rate limit 10/min on /auth/login/
[ ] CSRF protection enabled
[ ] XSS protection : auto-escaping confirmed
[ ] SQL injection : 0 f-strings in queries

Section 3 : Données
[ ] Backup tested in last 7 days (restore time: ___ min)
[ ] Secrets in env vars, not hardcoded
[ ] .env not in git history
[ ] Audit logs: 0 passwords/tokens present

Section 4 : Input/Output
[ ] Input validation strict (test: empty, null, xss payload)
[ ] Output encoding : Django templates auto-escape confirmed
[ ] No dangerouslySetInnerHTML usage

Section 5 : Résilience
[ ] Rate limiting tested (11th request → 429)
[ ] Load test 1000 users : p95 latency ___ ms, error rate ___ %
[ ] Graceful degradation: tested with DB down

Section 6 : Observabilité
[ ] Logging : JSON structured, 0 secrets in logs
[ ] Centralized logging : dashboard accessible
[ ] Health checks : endpoint responding
[ ] Alerts configured and tested

Section 7 : Infrastructure
[ ] Secret management : all secrets externalized
[ ] CI/CD pipeline exists and tested
[ ] Rollback procedure documented and tested
[ ] DNS configured, TTL reasonable

Section 8 : Métier
[ ] Stripe integration tested with real small payment
[ ] Webhooks signature validation confirmed
[ ] 3 transactional emails tested (signup, reset, payment failed)
[ ] SPF/DKIM/DMARC configured

Section 9 : UX
[ ] Privacy policy : reviewed by legal (date: ___)
[ ] Onboarding : new user can signup in < 15min without help
[ ] Branding : coherent across all pages
[ ] Mobile : responsive, tested

Section 10 : Organisation
[ ] Oncall contact : _______________
[ ] Support email : support@example.com
[ ] Incident plan : documented at docs/incident-response.md
[ ] Dependencies inventory : docs/dependencies.md
[ ] Dependencies : all health checks responding

Signature Auditeur 1: _________________ Date: _____
Signature Auditeur 2: _________________ Date: _____

APPROVED FOR PRODUCTION ✓

---

# Appendice B : Checklist Pré-Déploiement (Juste avant lancer)

**À exécuter 4 heures avant le lancement** :

Vérifications d'infrastructure (30 min)
[ ] DNS A record pointe vers le bon serveur IP
[ ] SSL certificate : expiration > 30 jours (current: ___ days)
[ ] Database : backup pris dans la dernière heure
[ ] Redis : connected and responding
[ ] Queue (Celery/SQS) : active workers running (_ workers)
[ ] CDN : cache TTL reasonable (300s for assets)

Vérifications de sécurité (20 min)
[ ] No hardcoded secrets in code (grep -r "SECRET_KEY" src/)
[ ] Environment variables : all required vars set in prod
[ ] Private keys : 600 permissions (ls -la shows: _______)
[ ] Security headers : test via https://securityheaders.com
  - HSTS ✓
  - CSP ✓
  - X-Frame-Options ✓
  - X-Content-Type-Options ✓

Vérifications métier (20 min)
[ ] Stripe keys : using LIVE keys (not test_sk_...)
[ ] Webhook endpoints : registered in Stripe dashboard
[ ] Email service : using prod config
[ ] Analytics : enabled if tracked

Vérifications de contenu (10 min)
[ ] Logo : displaying correctly
[ ] Footer : links to privacy/terms work
[ ] Error pages : 404/500 pages properly themed
[ ] Copy : no placeholder text like "TODO" or "[INSERT TEXT]"

Simulation utilisateur (10 min)
[ ] Sign up: works end-to-end
[ ] Verify email: link in email works
[ ] Login: successful
[ ] Create org: successful
[ ] Subscribe: (if applicable) payment works
[ ] Change password: email received, login works

Notifications (10 min)
[ ] Status page : updated to "Ready for launch"
[ ] Customer email : sent if this is major release
[ ] Team chat : announcement sent
[ ] Oncall : notified that launch is happening
[ ] Monitoring : monitoring team alerted

Ready to deploy? YES [ ] NO [ ]

If NO: document blockers
_________________________________________________________________
_________________________________________________________________

Deployer name: _________________ Time: _____
Approval name: _________________ Time: _____

**This comprehensive checklist provides a complete framework to validate production readiness across all critical areas.**