"""
URL configuration for Auth API app.

Endpoints:
- POST /v1/auth/register/              - Create account
- POST /v1/auth/verify-email/          - Verify email
- POST /v1/auth/login/                 - Login
- POST /v1/auth/refresh/               - Refresh token
- GET  /v1/auth/me/                    - Get profile
- POST /v1/auth/logout/                - Logout
- POST /v1/auth/password-reset/        - Request password reset
- POST /v1/auth/password-reset/confirm/ - Confirm password reset
"""

from django.urls import path
from . import views

app_name = 'auth_api'

urlpatterns = [
    # Registration & Verification
    path('register/', views.RegisterView.as_view(), name='register'),
    path('verify-email/', views.VerifyEmailView.as_view(), name='verify-email'),

    # Login & Logout
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', views.LogoutView.as_view(), name='logout'),

    # Token refresh
    path('refresh/', views.RefreshTokenView.as_view(), name='refresh'),

    # Profile
    path('me/', views.ProfileView.as_view(), name='profile'),

    # Password reset
    path('password-reset/', views.PasswordResetView.as_view(), name='password-reset'),
    path('password-reset/confirm/', views.PasswordResetConfirmView.as_view(), name='password-reset-confirm'),
]
