"""
Tests for Token Introspection endpoint.

Based on specifications from 08-mvp-backend.md.
"""

import pytest
from rest_framework import status
from utils.jwt_helpers import JWTHelper


@pytest.mark.django_db
class TestTokenIntrospection:
    """Tests for POST /v1/oauth2/token/introspect/"""

    def test_introspect_valid_token(self, api_client, verified_user):
        """Test introspecting a valid token."""
        access_token = JWTHelper.generate_access_token(
            user_id=str(verified_user.id),
            org_id='',
            email=verified_user.email,
            products=['SAAS1'],
            scopes=['saas1:read']
        )

        response = api_client.post('/v1/oauth2/token/introspect/', {
            'token': access_token
        }, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['active'] is True
        assert response.data['email'] == verified_user.email
        assert 'SAAS1' in response.data['products']
        assert 'saas1:read' in response.data['scopes']

    def test_introspect_expired_token(self, api_client, verified_user):
        """Test introspecting an expired token."""
        # Generate token with negative expiry (already expired)
        access_token = JWTHelper.generate_access_token(
            user_id=str(verified_user.id),
            org_id='',
            email=verified_user.email,
            expires_in_minutes=-1  # Expired
        )

        response = api_client.post('/v1/oauth2/token/introspect/', {
            'token': access_token
        }, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['active'] is False

    def test_introspect_invalid_token(self, api_client):
        """Test introspecting an invalid token."""
        response = api_client.post('/v1/oauth2/token/introspect/', {
            'token': 'invalid_token'
        }, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['active'] is False

    def test_introspect_no_auth_required(self, api_client, verified_user):
        """Test that introspection endpoint is public."""
        access_token = JWTHelper.generate_access_token(
            user_id=str(verified_user.id),
            org_id='',
            email=verified_user.email
        )

        # No authentication header set
        response = api_client.post('/v1/oauth2/token/introspect/', {
            'token': access_token
        }, format='json')

        # Should still work - endpoint is public
        assert response.status_code == status.HTTP_200_OK
