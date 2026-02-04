"""
URL configuration for OAuth2 endpoints.

Endpoints:
- POST /v1/oauth2/token/introspect/    - Validate token (public)
- POST /v1/oauth2/token/revoke/        - Revoke token
"""

from django.urls import path
from . import oauth2_views

app_name = 'oauth2'

urlpatterns = [
    path('token/introspect/', oauth2_views.TokenIntrospectView.as_view(), name='token-introspect'),
    path('token/revoke/', oauth2_views.TokenRevokeView.as_view(), name='token-revoke'),
]
