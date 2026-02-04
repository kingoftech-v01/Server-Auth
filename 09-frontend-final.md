# 9. Frontend - Version Finale (Post-MVP)

## Vision générale

La version finale du frontend d'auth est une **application d'entreprise complète** qui étend le MVP avec :

1. **Multi-device session management** : Liste des devices/sessions actives, revocation
2. **Advanced security** : MFA (TOTP), device fingerprinting, suspicious activity alerts
3. **Full profile management** : Éditer infos, changer password, manage preferences
4. **Admin dashboard** (optionnel) : Vue d'ensemble des subscriptions, audit logs, billing
5. **Advanced analytics** : Tracking events, user journey, performance metrics
6. **Internationalization** : Multi-langue (i18n)
7. **Progressive Web App** : Offline support, installable, notifications

Cette version supporte **1M+ users concurrent** avec performance optimale (< 200ms p95).

---

## Nouvelles pages et fonctionnalités

### Page 1 : Device Management

**Route** : `/settings/devices`

**Responsabilité** : Afficher et gérer les sessions actives.

**Composants** :
- Liste des devices actuels (device name, IP, location, last seen)
- Current device marqué "This device"
- Bouton "Sign out" par device
- Bouton "Sign out all devices"

**Logique** :
```
GET /v1/auth/devices/
  Retourne: [
    {
      device_id: uuid,
      device_name: "Chrome on macOS",
      ip_address: "203.0.113.45",
      location: "Montreal, QC, CA" (geolocation optionnel),
      last_seen: "2026-01-13T23:50:00Z",
      is_current: true
    }
  ]

POST /v1/auth/devices/:device_id/revoke/
  Revoke device específique

POST /v1/auth/devices/revoke-all/
  Revoke tous les devices except current
```

**Implementation** :
- Device fingerprinting : hash(user_agent, IP, device_info)
- Persist device sessions en DB avec TTL 30 jours
- Detect new device → optional confirmation email

---

### Page 2 : MFA Setup (TOTP)

**Route** : `/settings/security/mfa`

**Steps** :

1. **Setup page** :
   - Text "Enable 2-factor authentication"
   - QR code pour scanner avec Google Authenticator
   - Manual entry code si can't scan
   - Input field pour tester TOTP code

2. **Backup codes** :
   - Affiche 10 backup codes
   - Download button (PDF)
   - Confirmation checkbox "I saved these codes"

3. **Activation** :
   - POST /v1/auth/mfa/setup/ → génère secret + QR
   - POST /v1/auth/mfa/verify/ {totp_code} → valide
   - Response : {status: "mfa_enabled", backup_codes: [...]}

**Logique côté frontend** :
```
1. User clicks "Enable 2FA"
2. GET /v1/auth/mfa/setup-challenge/
   Backend returns : {secret: "JBSWY3DPEBLW64TMMQ....", qr_code_url: "..."}
3. Display QR + manual secret
4. User scans avec Google Authenticator
5. User enters 6-digit code
6. POST /v1/auth/mfa/setup-confirm/ {totp_code}
7. Backend validates code
8. Display backup codes, user downloads
9. MFA enabled!
```

---

### Page 3 : Account Activity / Audit Log

**Route** : `/settings/activity`

**Responsabilité** : Afficher l'historique d'activités du compte.

**Composants** :
- Timeline of events : login, logout, password change, MFA enabled, device added
- Filters : event type, date range
- Search

**Logique** :
```
GET /v1/auth/activity/?limit=50&offset=0
  Retourne : [
    {
      event_id: uuid,
      action: "login_success",
      device: "Chrome on macOS",
      ip_address: "203.0.113.45",
      location: "Montreal, QC",
      timestamp: "2026-01-13T23:50:00Z",
      status: "success" | "failure"
    }
  ]
```

---

### Page 4 : Suspicious Activity Alert

**Route** : `/settings/security`

**Responsabilité** : Afficher alertes de tentatives suspectes.

**Affiche** :
- "Failed login attempts : 0"
- "Password changed : Jan 10, 2026"
- "New device added : Jan 5, 2026"
- "Unusual location detected" (si applicable)

**Logique** :
```
Backend analyse patterns :
  - Failed login from new IP → alert
  - Login from 2 different countries en < 1 hour → alert
  - Multiple password reset attempts → alert
  
Frontend affiche warnings avec links :
  "Confirm this was you" / "Secure account now"
```

---

### Page 5 : Advanced Profile Management

**Route** : `/settings/profile`

**Nouvelle fonctionnalité** : Éditer plus de champs

**Fields** :
- First name / Last name
- Avatar upload (optionnel)
- Bio (optionnel)
- Time zone
- Notification preferences (email: login alerts, billing, security)
- Language preference

**Logique** :
```
PATCH /v1/auth/me/ {first_name, last_name, timezone, language, ...}
Backend :
  - Update user fields
  - Log audit event
  - Return updated user
```

---

### Page 6 : Organization Management (Advanced)

**Route** : `/settings/organization`

**Nouvelles fonctionnalités** :
- **Add team members** (si organization peut avoir multiple owners/admins)
  - Invite par email
  - Set roles (owner, admin, member)
  - Remove members

- **Organization settings**
  - Name, description, logo upload
  - Slug (immuable)
  - Delete organization

**Logique** :
```
POST /v1/organizations/:org_id/members/ {email, role}
  Sends invitation email, creates pending member

GET /v1/organizations/:org_id/members/
  Lists all members

DELETE /v1/organizations/:org_id/members/:member_id/
  Removes member
```

**Permissions** :
- Only org owner can manage members

---

### Page 7 : Subscription Management (Enhanced)

**Route** : `/billing/subscriptions` (optionnel pour auth server)

**Nouvelles fonctionnalités** :
- Upgrade/downgrade plan
- Cancel subscription (avec reason)
- View invoice history (clickable PDFs)
- Usage metrics (optionnel, if tracking available)

**Logique** :
```
PATCH /v1/billing/subscriptions/:subscription_id/ {plan_id}
  Upgrade/downgrade, calculate proration

GET /v1/billing/invoices/?limit=50
  Paginated invoice list

GET /v1/billing/invoices/:invoice_id/download/
  Download PDF
```

---

## Advanced Security Features

### Feature 1 : Device Fingerprinting

**Objectif** : Identifier devices uniques, detect suspicious login.

**Data collected** :
```
- User Agent (browser, OS)
- IP address
- WebGL info (optional)
- Canvas fingerprint (optional)
- Timezone

Hash : SHA256(user_agent + ip + webgl + timezone)
```

**Implementation** :
```javascript
// Frontend
import FingerprintJS from '@fingerprintjs/js'

const fingerprint = await FingerprintJS.load()
const result = await fingerprint.get()
const device_hash = result.visitorId

// Send with login : POST /v1/auth/login/ + device_hash
```

**Backend behavior** :
```
Store device_hash pour user
Si nouveau device_hash :
  - Create new device entry
  - Optional : send confirmation email
  - Optional : require MFA verification
```

---

### Feature 2 : Anomaly Detection

**Logique** :
```
On each login, analyse patterns :
  - Impossible travel : login from 2 countries < 1 hour apart
  - New IP + new device + changed password recently
  - High number of failed attempts before success

If suspicious :
  - Log with flag "suspicious_activity"
  - Send email notification to user
  - Optionally require MFA verification
```

**Implementation** :
```python
# Backend service
def check_suspicious_login(user, new_ip, new_device_hash):
    last_login = AuditLog.objects.filter(
        user=user, action='login_success'
    ).latest('created_at')
    
    if last_login:
        time_delta = now() - last_login.created_at
        location_delta = calculate_distance(last_ip, new_ip)
        
        # 1000 km in 1 hour = impossible travel
        if location_delta > 1000 and time_delta < 3600:
            return {"risk_level": "high", "reason": "impossible_travel"}
    
    if new_device_hash not in user.known_devices:
        return {"risk_level": "medium", "reason": "new_device"}
    
    return {"risk_level": "none"}
```

---

### Feature 3 : Password History & Constraints

**Rules** :
- Cannot reuse last 5 passwords
- Min age : 1 day after change
- Max age : 90 days (force change)

**Implementation** :
```python
class PasswordHistory(models.Model):
    user = ForeignKey(User)
    password_hash = CharField()
    created_at = DateTimeField(auto_now_add=True)

class PasswordPolicy(models.Model):
    min_length = IntegerField(default=12)
    require_uppercase = BooleanField(default=True)
    require_numbers = BooleanField(default=True)
    require_special = BooleanField(default=True)
    password_history_count = IntegerField(default=5)  # Don't reuse last 5
    password_max_age_days = IntegerField(default=90)
    min_change_interval_days = IntegerField(default=1)
```

---

### Feature 4 : Session Revocation & Forced Re-authentication

**Scenario** :
- User changes password
- User enables MFA
- User revokes all devices
- Suspicious activity detected

**Behavior** :
- All existing tokens invalidated
- User forced to login again
- Can logout all devices remotely

---

## Performance & Scalability (Frontend)

### Code Splitting & Lazy Loading

```
Main bundle : ~50KB
  - Auth flows
  - Core components

Lazy loaded (route-based) :
  - /settings → 30KB
  - /billing → 25KB
  - /admin (if included) → 40KB

Lazy loaded (dynamic) :
  - MFA setup modal
  - Device manager
```

### Caching Strategy

```
// Service Worker (PWA)
Cache:
  - HTML shell (always fresh)
  - CSS/JS (cache with version hash)
  - API responses (short TTL)
  
Network:
  - API calls (always fresh, cache fallback)
  - User data (cache first, then sync)
```

### Performance Metrics

**Targets** :
- LCP (Largest Contentful Paint) : < 2s
- FID (First Input Delay) : < 100ms
- CLS (Cumulative Layout Shift) : < 0.1
- Load time : < 3s (3G)

**Monitoring** :
```javascript
// Use Web Vitals
import {getCLS, getFID, getFCP, getLCP, getTTFB} from 'web-vitals'

getCLS(console.log)
getFID(console.log)
getLCP(console.log)
```

---

## Analytics & Event Tracking

### Events Tracked

```
Auth events :
  - signup_completed
  - email_verified
  - login_success
  - login_failed
  - logout
  - password_reset_requested
  - password_changed
  - mfa_enabled
  - device_added
  - device_revoked

Business events :
  - subscription_created
  - subscription_upgraded
  - subscription_cancelled
  - invoice_generated
  - invoice_paid

Security events :
  - suspicious_activity_detected
  - device_new_confirmation_sent
  - session_revoked
```

### Implementation

```javascript
// analyticsService.js
export function trackEvent(eventName, properties) {
  // Send to backend or 3rd party (Segment, Mixpanel, etc.)
  fetch('/v1/analytics/events', {
    method: 'POST',
    body: JSON.stringify({
      event: eventName,
      properties: properties,
      timestamp: new Date().toISOString(),
      user_id: userStore.user.id,
      session_id: sessionStore.sessionId
    })
  })
}

// Usage
trackEvent('signup_completed', {email_domain: 'example.com'})
```

---

## Internationalization (i18n)

### Languages Supported

- English (en)
- French (fr) - priorité pour Québec
- Spanish (es)
- German (de)
- Chinese Simplified (zh-CN)

### Implementation

```javascript
// i18n configuration
import i18n from 'i18next'

i18n.init({
  lng: navigator.language || 'en',
  resources: {
    en: { translation: require('./locales/en.json') },
    fr: { translation: require('./locales/fr.json') },
    ...
  }
})

// Usage in components
<h1>{t('auth.login.title')}</h1>
<p>{t('auth.login.subtitle')}</p>
```

### Translation Strategy

```
locales/
├── en.json
│   {
│     "auth.signup.title": "Create Account",
│     "auth.signup.email.label": "Email Address",
│     ...
│   }
├── fr.json
│   {
│     "auth.signup.title": "Créer un Compte",
│     "auth.signup.email.label": "Adresse E-mail",
│     ...
│   }
```

---

## Progressive Web App (PWA)

### Features

1. **Installable** : Add to home screen
2. **Offline** : Works offline (limited features)
3. **Push notifications** : Login alerts, security warnings
4. **Background sync** : Auto-retry failed requests

### Implementation

```javascript
// manifest.json
{
  "name": "Auth Server",
  "short_name": "Auth",
  "start_url": "/",
  "display": "standalone",
  "background_color": "#ffffff",
  "theme_color": "#2f80ed",
  "icons": [
    {
      "src": "/icon-192.png",
      "sizes": "192x192",
      "type": "image/png"
    }
  ]
}

// Service Worker
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open('v1').then((cache) => {
      return cache.addAll([
        '/',
        '/index.html',
        '/css/style.css',
        '/js/app.js'
      ])
    })
  )
})

self.addEventListener('fetch', (event) => {
  if (event.request.url.includes('/api/')) {
    event.respondWith(
      fetch(event.request).catch(() => {
        return caches.match(event.request)
      })
    )
  }
})
```

---

## Testing - Final Version

### Component Tests (80% coverage)

```
✓ test_mfa_setup_flow
✓ test_device_management
✓ test_suspicious_activity_alert
✓ test_profile_edit
✓ test_organization_member_invite
✓ test_subscription_upgrade
✓ test_audit_log_pagination
✓ test_language_switching
✓ test_offline_mode
```

### E2E Tests (realistic flows)

```
✓ Complete user journey: signup → verify → login → enable MFA → change password
✓ Multi-device login → revoke device
✓ Suspicious activity detected & confirmed
✓ Upgrade subscription → download invoice
✓ Language switch persists on reload
```

### Performance Tests

```
✓ Load time < 3s (3G)
✓ TTI < 2s
✓ Lighthouse score >= 90
```

---

## Security Updates (Final Version)

### OWASP Top 10 Coverage (Final)

| OWASP | MVP | Final | Implementation |
|-------|-----|-------|-----------------|
| A1: Broken AC | ✓ | ✓ | Token + scope validation |
| A2: Authn Failure | ✓ | ✓✓ | MFA, device fingerprint, anomaly |
| A3: Injection | ✓ | ✓ | Parameterized, no eval |
| A4: Insecure Design | ✓ | ✓✓ | Threat modeling, secure by default |
| A5: Security Miscfg | ✓ | ✓ | CORS strict, CSP, no debug |
| A6: Vulnerable & Outdated | ✓ | ✓ | Dependency scanning, automated updates |
| A7: ID & AuthN Failure | ✓ | ✓✓ | MFA, session mgmt, audit logs |
| A8: Data Integrity Failure | ✓ | ✓ | HTTPS, HMAC validation |
| A9: Logging & Monitoring | Partial | ✓✓ | Full audit trail, alerts |
| A10: SSRF | ✓ | ✓ | URL validation, no open redirects |

---

## Deployment (Final Version)

### Infrastructure

```
Global CDN (Cloudflare)
  ↓
API Servers (5+ auto-scaling)
  ↓
PostgreSQL (Master + 3 replicas)
  ↓
Redis Cluster (5+ nodes)
  ↓
Message Queue (SQS/Celery)

Regions: US-East, EU-West, AP-Southeast
```

### CI/CD

```
GitHub Actions :
  - Run tests on PR
  - Build + push Docker image
  - Deploy to staging
  - Run E2E tests
  - Deploy to production (approval)
  - Monitor Sentry/DataDog for errors
```

---

## Final Checklist

- [ ] MFA (TOTP) setup & verification
- [ ] Device management (fingerprinting, revocation)
- [ ] Session/Activity audit log
- [ ] Suspicious activity detection
- [ ] Advanced profile management
- [ ] Team member management
- [ ] Subscription management (upgrade/downgrade)
- [ ] Password history & constraints
- [ ] Event analytics tracking
- [ ] Multi-language support (i18n)
- [ ] PWA (installable, offline support)
- [ ] Push notifications (optional)
- [ ] Dark mode / Theme switching (optional)
- [ ] 90%+ unit test coverage
- [ ] 80%+ E2E test coverage
- [ ] Lighthouse score >= 90
- [ ] WCAG 2.1 AA compliance
- [ ] Security audit passed
- [ ] Load test 100k concurrent users
- [ ] Disaster recovery plan
- [ ] SLA monitoring (99.95% uptime)

