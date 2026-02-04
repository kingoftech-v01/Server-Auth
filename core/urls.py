"""
URL configuration for Auth Server project.

API Endpoints (v1):
- /v1/auth/        - Authentication endpoints
- /v1/billing/     - Billing and subscription endpoints
- /v1/oauth2/      - OAuth2 token introspection endpoints
"""

from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse


def health_check(request):
    """Health check endpoint for load balancers and monitoring."""
    return JsonResponse({
        'status': 'healthy',
        'service': 'auth-server',
    })


urlpatterns = [
    # Admin
    path('admin/', admin.site.urls),

    # Health check (public, no auth)
    path('health/', health_check, name='health_check'),

    # API v1
    path('v1/auth/', include('apps.auth_api.urls')),
    path('v1/billing/', include('apps.billing.urls')),

    # OAuth2 endpoints
    path('v1/oauth2/', include('apps.auth_api.oauth2_urls')),
]
