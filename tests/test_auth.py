"""
Tests for Authentication endpoints.

Based on specifications from 08-mvp-backend.md.
"""

import pytest
from django.urls import reverse
from rest_framework import status


@pytest.mark.django_db
class TestRegister:
    """Tests for POST /v1/auth/register/"""

    def test_register_success(self, api_client, user_data):
        """Test successful user registration."""
        response = api_client.post('/v1/auth/register/', user_data, format='json')

        assert response.status_code == status.HTTP_201_CREATED
        assert 'id' in response.data
        assert response.data['email'] == user_data['email']
        assert response.data['is_email_verified'] is False

    def test_register_duplicate_email(self, api_client, user_data, create_user):
        """Test registration with existing email returns 400."""
        create_user(email=user_data['email'])

        response = api_client.post('/v1/auth/register/', user_data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_register_weak_password(self, api_client, user_data):
        """Test registration with weak password fails."""
        user_data['password'] = 'weak'

        response = api_client.post('/v1/auth/register/', user_data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_password_not_stored_plaintext(self, api_client, user_data, db):
        """Test that password is never stored in plaintext."""
        from apps.users.models import User

        response = api_client.post('/v1/auth/register/', user_data, format='json')
        assert response.status_code == status.HTTP_201_CREATED

        user = User.objects.get(email=user_data['email'])
        # Password should be hashed, not plaintext
        assert user.password != user_data['password']
        assert user.password.startswith('pbkdf2_sha256$')


@pytest.mark.django_db
class TestLogin:
    """Tests for POST /v1/auth/login/"""

    def test_login_success(self, api_client, verified_user):
        """Test successful login."""
        response = api_client.post('/v1/auth/login/', {
            'email': 'verified@example.com',
            'password': 'TestPass123!@#'
        }, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert 'access_token' in response.data
        assert 'refresh_token' in response.data
        assert response.data['token_type'] == 'Bearer'

    def test_login_invalid_password(self, api_client, verified_user):
        """Test login with wrong password."""
        response = api_client.post('/v1/auth/login/', {
            'email': 'verified@example.com',
            'password': 'WrongPassword123!@#'
        }, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_login_unverified_email(self, api_client, unverified_user):
        """Test login with unverified email."""
        response = api_client.post('/v1/auth/login/', {
            'email': 'unverified@example.com',
            'password': 'TestPass123!@#'
        }, format='json')

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_login_nonexistent_user(self, api_client):
        """Test login with non-existent email."""
        response = api_client.post('/v1/auth/login/', {
            'email': 'nonexistent@example.com',
            'password': 'TestPass123!@#'
        }, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestRefreshToken:
    """Tests for POST /v1/auth/refresh/"""

    def test_refresh_token_success(self, api_client, verified_user):
        """Test successful token refresh."""
        # First login to get tokens
        login_response = api_client.post('/v1/auth/login/', {
            'email': 'verified@example.com',
            'password': 'TestPass123!@#'
        }, format='json')

        refresh_token = login_response.data['refresh_token']

        # Refresh the token
        response = api_client.post('/v1/auth/refresh/', {
            'refresh_token': refresh_token
        }, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert 'access_token' in response.data

    def test_refresh_token_invalid(self, api_client):
        """Test refresh with invalid token."""
        response = api_client.post('/v1/auth/refresh/', {
            'refresh_token': 'invalid_token'
        }, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestProfile:
    """Tests for GET /v1/auth/me/"""

    def test_profile_authenticated(self, authenticated_client, verified_user):
        """Test getting profile when authenticated."""
        response = authenticated_client.get('/v1/auth/me/')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['email'] == verified_user.email

    def test_profile_unauthenticated(self, api_client):
        """Test getting profile without authentication."""
        response = api_client.get('/v1/auth/me/')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestLogout:
    """Tests for POST /v1/auth/logout/"""

    def test_logout_success(self, api_client, verified_user):
        """Test successful logout."""
        # Login first
        login_response = api_client.post('/v1/auth/login/', {
            'email': 'verified@example.com',
            'password': 'TestPass123!@#'
        }, format='json')

        access_token = login_response.data['access_token']
        refresh_token = login_response.data['refresh_token']

        # Logout
        api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')
        response = api_client.post('/v1/auth/logout/', {
            'refresh_token': refresh_token
        }, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['status'] == 'logged_out'

        # Try to use revoked refresh token
        response = api_client.post('/v1/auth/refresh/', {
            'refresh_token': refresh_token
        }, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
