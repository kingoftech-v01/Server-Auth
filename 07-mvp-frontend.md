# 7. MVP - Frontend (Auth Only)

## Vision générale

Le frontend du serveur d'auth au MVP est **ultra-minimal** et **auth-centric**. Il ne contient **aucune UI billing**, aucun checkout, aucun dashboard financier. Son rôle : gérer l'**identité et l'authentification** de l'utilisateur.

C'est un **SPA (Single Page Application)** ou un **template serveur léger** qui:
- Permet la création de compte (signup)
- Permet la vérification d'email
- Permet la connexion (login)
- Permet la réinitialisation de mot de passe
- Affiche le profil utilisateur et informations d'organisation

**Le reste (billing, subscriptions, checkout)** est géré soit :
- Par chaque SaaS client via ses propres UIs
- Par des APIs backend que les SaaS consomment
- Pas responsabilité du front auth

---

## Architecture Frontend - Stack technique

### Technologie recommandée

**Options:**
1. **React + Vite** (moderne, fast, nombreux packages)
2. **Vue 3 + Vite** (plus léger que React, bon DX)
3. **Simple HTML + vanilla JS + fetch** (MVP ultra-minimal, sans build)
4. **Django templates + HTMX** (si préférence backend)

Pour MVP, on recommande **Vue 3 + Vite** ou **React + Vite** pour la flexibilité.

### Structure des fichiers

```
auth-frontend/
├── src/
│   ├── components/
│   │   ├── AuthForm.vue (register, login, reset)
│   │   ├── ProfileCard.vue
│   │   └── VerifyEmail.vue
│   ├── pages/
│   │   ├── SignupPage.vue
│   │   ├── VerifyPage.vue
│   │   ├── LoginPage.vue
│   │   ├── ResetPasswordPage.vue
│   │   └── ProfilePage.vue
│   ├── services/
│   │   ├── authService.js (API calls to backend)
│   │   ├── tokenManager.js (storage, validation)
│   │   └── errorHandler.js
│   ├── stores/
│   │   └── userStore.js (Pinia ou Vuex)
│   ├── router/
│   │   └── index.js (route definitions)
│   ├── styles/
│   │   ├── base.css (design system colors)
│   │   └── components.css
│   └── App.vue
├── public/
├── .env.example
├── vite.config.js
└── package.json
```

### Dépendances clés

```
Runtime :
  - Vue 3 ou React
  - Vue Router ou React Router (navigation)
  - Pinia (Vue) ou Redux (React) (state)
  - Axios ou Fetch API (HTTP)
  - Zxcvbn (password strength checking)

Dev :
  - Vite (build tool)
  - ESLint (linting)
  - Prettier (formatting)

Testing :
  - Vitest ou Jest (unit tests)
  - Cypress ou Playwright (e2e tests)
```

---

## Flows utilisateur au MVP

### Flow 1 : Signup (Inscription)

```
User → Page signup
     ↓
  Remplit : email, password, first_name, last_name
     ↓
Frontend vérifie :
  - Email format valide (RFC 5322)
  - Password >= 12 chars, complexity (zxcvbn)
  - Affiche warning "password strength"
     ↓
POST /v1/auth/register/
Backend :
  - Valide (de nouveau)
  - Hash password
  - Crée User + Organization
  - Envoie email verification
  - Retourne 201 {user_id, email, created_at}
     ↓
Frontend :
  - Affiche "Check your email to verify"
  - Redirect vers page "attendre verification"
  - OU allow "Renvoyer email"
     ↓
User clique lien dans email
     ↓
Redirect : auth.example.com/verify?token=TOKEN
     ↓
Frontend parse token, affiche "Vérification..."
```

### Flow 2 : Email Verification

```
User reçoit email avec lien :
  https://auth.example.com/verify?token=JWT_TOKEN

Frontend :
  - Parse URL, extrait token
  - POST /v1/auth/verify-email/ {token}
     ↓
Backend valide JWT, update is_email_verified
  - Response 200 {status: "verified", email}
     ↓
Frontend :
  - Affiche "Email vérifiée! Vous pouvez vous connecter"
  - Redirect auto vers login après 3s
  - OU button "Aller au login"
```

### Flow 3 : Login

```
User → Page login
     ↓
  Remplit : email, password
     ↓
Frontend valide format (email, password)
     ↓
POST /v1/auth/login/
Backend valide credentials, retourne :
  {
    access_token: "eyJhbGc...",
    refresh_token: "eyJhbGc...",
    expires_in: 900,
    user: {id, email, first_name}
  }
     ↓
Frontend :
  - Sauvegarde access_token en localStorage
  - Sauvegarde refresh_token en HttpOnly cookie (si possible) OU localStorage
  - Set userStore.isLoggedIn = TRUE
  - Set userStore.user = {id, email, ...}
  - Redirect vers /profile (ou vers SaaS client)
     ↓
Success! User logué 15 min avec access_token
```

### Flow 4 : Token Refresh

```
Access token expire 15 min ↓

Frontend détecte expiration (beforehand ou sur erreur 401)
     ↓
POST /v1/auth/refresh/ {refresh_token}
Backend valide refresh_token en DB
  - Retourne nouveau access_token (900s)
  - Optionnel : nouveau refresh_token (rotation)
     ↓
Frontend mise à jour access_token
  - Retry la requête originale
     ↓
Continue seamless (user ne voit rien)
```

### Flow 5 : Password Reset

```
User clique "Forgot password" sur login page
     ↓
Redirect vers /reset-password
     ↓
Remplit email
     ↓
POST /v1/auth/password-reset/ {email}
Backend :
  - (Ne pas révéler si email existe)
  - Génère reset token JWT (1h expiry)
  - Envoie email avec lien
  - Response 200 {status: "reset_email_sent"}
     ↓
Frontend :
  - Affiche "Check your email for reset link"
     ↓
User reçoit email, clique lien
  https://auth.example.com/reset?token=TOKEN
     ↓
Frontend :
  - Affiche form : nouveau_password, confirmer_password
  - Valide password strength
     ↓
POST /v1/auth/password-reset/confirm/ {token, password}
Backend :
  - Valide token
  - Hash nouveau password
  - Update user
  - Revoke tous les refresh_tokens (force relogin)
  - Response 200 {status: "password_reset_success"}
     ↓
Frontend :
  - Affiche "Password reset successful!"
  - Redirect vers login après 2s
```

### Flow 6 : Logout

```
User clique "Logout" button
     ↓
Frontend :
  - POST /v1/auth/logout/ {refresh_token} (optionnel, back revoque)
  - Clear localStorage (remove access_token)
  - Clear HttpOnly cookies si applicable
  - Set userStore.isLoggedIn = FALSE
  - Redirect vers /login
```

### Flow 7 : View Profile

```
User logué → Clique "Mon compte"
     ↓
GET /v1/auth/me/
Headers : Authorization: Bearer {access_token}
Backend :
  - Valide token
  - Cherche User
  - Retourne {id, email, first_name, last_name, organization}
     ↓
Frontend affiche :
  - Email
  - Nom/Prénom
  - Organization name
  - Link "Edit profile" (future)
```

---

## Sécurité côté Frontend (MVP)

### Token Storage Strategy

**Recommandé pour MVP :**
```
Access Token (court-lived, 15 min) :
  - Stockage : localStorage
  - Raison : besoin frequent, refresh automatique OK
  - Risque XSS : mitigé par Content-Security-Policy

Refresh Token (long-lived, 30j) :
  - Stockage : HttpOnly cookie OU localStorage
  - Si HttpOnly : plus sûr contre XSS
  - Si localStorage : compatible CORS mais risque XSS
  - Choix : HttpOnly preferable, sinon localStorage avec CSP strict
```

### Content Security Policy (CSP)

**Header que le backend DOIT envoyer :**

```
Content-Security-Policy: 
  default-src 'self';
  script-src 'self';
  style-src 'self' 'unsafe-inline';
  img-src 'self' data: https:;
  font-src 'self';
  connect-src 'self' https://api.auth.example.com;
  frame-ancestors 'none';
  object-src 'none';
  base-uri 'self';
```

**Impact côté frontend :**
- Pas de scripts inline (move to external files)
- Pas de eval() ou new Function()
- Pas de imports dynamiques non vérifiés
- Reduce XSS attack surface

### XSS Prevention

**Règles côté frontend :**

1. **Jamais de innerHTML pour du contenu user** :
   ```
   ❌ document.getElementById('name').innerHTML = user.first_name
   ✅ document.getElementById('name').textContent = user.first_name
   
   (Vue auto-escape, React idem)
   ```

2. **Templating sécurisé** :
   ```
   ✅ {{ user.email }}  (auto-escape Vue/React)
   ❌ <div v-html="user.email"></div>  (dangereux)
   ```

3. **URLs sûres** :
   ```
   ❌ <a href={`javascript:${userInput}`}>
   ✅ <a href={`https://example.com/${encodeURIComponent(userInput)}`}>
   ```

### CORS (Frontend Perspective)

**Frontend effectue requêtes vers :**
```
https://auth.example.com/v1/auth/...
https://auth.example.com/v1/oauth2/...
```

**Backend envoie CORS headers :**
```
Access-Control-Allow-Origin: https://saas1.example.com
Access-Control-Allow-Origin: https://saas2.example.com
Access-Control-Allow-Methods: GET, POST, OPTIONS
Access-Control-Allow-Headers: Content-Type, Authorization
Access-Control-Allow-Credentials: true
Access-Control-Max-Age: 3600
```

**Frontend ne fait rien de spécial**, browser gère le preflight (OPTIONS).

**Important :** Ne jamais utiliser `Access-Control-Allow-Origin: *` si tokens/credentials sont impliqués.

### Error Handling

**Règles de sécurité :**
- Jamais afficher erreurs techniques au user (ex: "Database connection failed")
- User voit seulement : "Invalid email or password" (ne pas distinguer email existe ou pas)
- Backend logs les vrais détails
- Frontend affiche messages génériques

**Exemple bon :**
```
401 Unauthorized → "Invalid credentials"
403 Forbidden → "Not allowed"
429 Too Many Requests → "Too many attempts, try again later"
500 Internal Server Error → "Something went wrong, try again"
```

### Password Strength Indicator

**Utiliser Zxcvbn library :**
```javascript
// Frontend
import zxcvbn from 'zxcvbn'

function checkPasswordStrength(password) {
  const result = zxcvbn(password)
  // result.score : 0-4 (bad to strong)
  // result.feedback : suggestions
  return {score: result.score, feedback: result.feedback}
}
```

**UI Feedback :**
```
Score 0-1 : Red "Very weak password"
Score 2   : Orange "Weak password"
Score 3   : Yellow "Good password"
Score 4   : Green "Strong password"

+ Show feedback : "Consider adding numbers" etc
```

**Backend fait sa propre validation indépendante** (jamais faire confiance au frontend).

---

## Pages & Components (MVP minimal)

### Page 1: SignupPage

**Route :** `/signup`

**Composants :**
- AuthForm (email, password, first_name, last_name)
- PasswordStrengthIndicator (Zxcvbn)
- SubmitButton
- Link "Already have account? Login"

**Validations frontend :**
- Email : format, length
- Password : length >= 12, complexity
- First/Last name : length

**Logique :**
1. User input
2. Frontend validate
3. POST /v1/auth/register/
4. Si 201 : show "Check email"
5. Si 400/409 : show error
6. Optionnel : "Renvoyer email" button

### Page 2: VerifyEmailPage

**Route :** `/verify?token=...`

**Composants :**
- Status message
- Button "Verified! Go to login" (si success)
- Button "Resend email" (si fail)

**Logique :**
1. Parse URL token
2. POST /v1/auth/verify-email/ {token}
3. Si 200 : show success
4. Si 400 : show error + resend button

### Page 3: LoginPage

**Route :** `/login`

**Composants :**
- AuthForm (email, password)
- SubmitButton
- Link "Forgot password?"
- Link "Don't have account? Signup"

**Validations frontend :**
- Email format
- Password non-empty

**Logique :**
1. User input
2. POST /v1/auth/login/
3. Si 200 : save tokens, redirect /profile
4. Si 401 : show "Invalid credentials"
5. Si 403 : show "Email not verified"
6. Si 429 : show "Too many attempts"

### Page 4: ResetPasswordPage

**Route :** `/reset-password` (forgot) et `/reset?token=...` (confirm)

**Forgot form :**
- Email input
- POST /v1/auth/password-reset/
- Show "Check email"

**Reset form (avec token) :**
- New password input
- Confirm password input
- Password strength indicator
- POST /v1/auth/password-reset/confirm/
- Show "Success! Redirecting to login"

### Page 5: ProfilePage

**Route :** `/profile` (protected, requires auth)

**Composants :**
- UserInfo card (email, name, created_at)
- OrganizationInfo card (name, slug)
- Logout button
- Edit button (future)

**Logique :**
1. GET /v1/auth/me/ (avec access_token)
2. Display user + org info
3. Logout button → clear storage + redirect /login

---

## State Management (Pinia/Redux)

### Pinia Store (Vue)

```
Store: userStore
  State:
    - user : {id, email, first_name, last_name, org_id}
    - isLoggedIn : boolean
    - isLoading : boolean
    - error : string

  Actions:
    - signup({email, password, first_name, last_name})
    - verifyEmail({token})
    - login({email, password})
    - refreshToken()
    - logout()
    - fetchProfile()
    - resetPassword({email})
    - confirmReset({token, password})

  Getters:
    - isAuthenticated (computed)
    - userEmail (computed)
```

### Error Handling Store

```
Store: errorStore
  State:
    - message : string
    - type : 'error' | 'warning' | 'success'
    - dismissed : boolean

  Actions:
    - showError(message)
    - clearError()
```

---

## API Integration (Service Layer)

### authService.js

**Responsabilité :** Appels API backend

```
Functions:
  - signup(email, password, first_name, last_name)
    POST /v1/auth/register/

  - verifyEmail(token)
    POST /v1/auth/verify-email/

  - login(email, password)
    POST /v1/auth/login/
    (sauvegarde tokens)

  - refreshToken(refreshToken)
    POST /v1/auth/refresh/

  - logout(refreshToken)
    POST /v1/auth/logout/

  - getProfile()
    GET /v1/auth/me/

  - resetPassword(email)
    POST /v1/auth/password-reset/

  - confirmReset(token, password)
    POST /v1/auth/password-reset/confirm/
```

### tokenManager.js

**Responsabilité :** Gestion tokens (localStorage, cookies)

```
Functions:
  - saveAccessToken(token)
    localStorage.setItem('access_token', token)

  - getAccessToken()
    return localStorage.getItem('access_token')

  - saveRefreshToken(token)
    localStorage.setItem('refresh_token', token)
    OR setCookie('refresh_token', token, {HttpOnly, SameSite})

  - getRefreshToken()
    localStorage.getItem('refresh_token')

  - removeTokens()
    clear localStorage + cookies

  - isTokenExpired(token)
    decode JWT, check exp claim

  - attachAuthHeader(request)
    add Authorization: Bearer {token} to headers
```

### errorHandler.js

**Responsabilité :** Convertir erreurs API en messages user

```
Functions:
  - handleError(response)
    if 401 → "Invalid credentials"
    if 403 → "Email not verified"
    if 409 → "Email already registered"
    if 422 → "Invalid input"
    if 429 → "Too many attempts"
    if 500 → "Something went wrong"
```

---

## Routing & Navigation Protection

### Route Guards

**Concept :** Protéger routes qui nécessitent auth

```
Routes:
  /signup → PUBLIC
  /login → PUBLIC
  /verify → PUBLIC
  /reset-password → PUBLIC
  /profile → PRIVATE (require auth)

Guard logic:
  if route === PRIVATE && !isLoggedIn → redirect /login
  if route === /login && isLoggedIn → redirect /profile
```

---

## Testing Strategy (Frontend MVP)

### Unit Tests - Components

```
Test signup form:
  ✓ Email input accepts text
  ✓ Password strength shown
  ✓ Submit button disabled if invalid
  ✓ API called on submit

Test login form:
  ✓ Email/password inputs work
  ✓ Submit on form submit or button click
  ✓ Error message displayed on 401

Test profile page:
  ✓ Fetches user on mount
  ✓ Shows user info
  ✓ Logout button clears tokens
```

### Integration Tests

```
✓ Signup → Verify email → Login → See profile
✓ Login with invalid credentials → show error
✓ Token expires → refresh automatically
✓ Logout → tokens cleared, redirect to login
```

### E2E Tests (Cypress/Playwright)

```
✓ Full signup flow
✓ Full login flow
✓ Password reset flow
✓ Session persistence on page reload
```

---

## Deployment (Frontend MVP)

### Build & Deploy

```
npm run build
→ Generates dist/ folder (static files)

Deploy to :
  - Netlify (simple, free tier)
  - Vercel (Next.js if React)
  - AWS S3 + CloudFront (control CORS headers)
  - Docker container + Nginx

Environment variables:
  VITE_AUTH_API_URL=https://auth.example.com
  VITE_REDIRECT_URL=https://auth.example.com/profile
```

### HTTPS & Security Headers

**Frontend served over HTTPS only.**

**Server must send :**
```
Strict-Transport-Security: max-age=31536000; includeSubDomains
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Content-Security-Policy: [as above]
```

---

## MVP Front - Checklist

- [ ] Signup page + email verification
- [ ] Login page + password input
- [ ] Password reset flow (forgot + confirm)
- [ ] Profile page (view only)
- [ ] Token storage (localStorage + optional HttpOnly cookie)
- [ ] Token refresh auto
- [ ] Logout functionality
- [ ] Error messages (generic, no leaks)
- [ ] Password strength indicator (Zxcvbn)
- [ ] Route guards (public/private)
- [ ] CSP header from backend
- [ ] CORS config checked (no *)
- [ ] XSS mitigations (no innerHTML, escape)
- [ ] Unit tests (components, services)
- [ ] E2E tests (full flows)
- [ ] Load test (100 concurrent signups)
- [ ] Responsive design (mobile + desktop)

