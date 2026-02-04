"""
Tests for Billing endpoints.

Based on specifications from 08-mvp-backend.md.
"""

import pytest
from rest_framework import status


@pytest.mark.django_db
class TestPlans:
    """Tests for GET /v1/billing/plans/"""

    def test_list_plans_authenticated(self, authenticated_client, plan):
        """Test listing plans when authenticated."""
        response = authenticated_client.get('/v1/billing/plans/')

        assert response.status_code == status.HTTP_200_OK
        assert 'data' in response.data
        assert len(response.data['data']) >= 1

    def test_list_plans_unauthenticated(self, api_client, plan):
        """Test listing plans without authentication."""
        response = api_client.get('/v1/billing/plans/')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_filter_plans_by_product(self, authenticated_client, plan):
        """Test filtering plans by product code."""
        response = authenticated_client.get('/v1/billing/plans/?product_code=TEST_SAAS')

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data['data']) == 1


@pytest.mark.django_db
class TestSubscriptions:
    """Tests for subscription endpoints."""

    def test_list_subscriptions(self, authenticated_client, subscription):
        """Test listing user subscriptions."""
        response = authenticated_client.get('/v1/billing/subscriptions/')

        assert response.status_code == status.HTTP_200_OK
        assert 'data' in response.data


@pytest.mark.django_db
class TestInvoices:
    """Tests for GET /v1/billing/invoices/"""

    def test_list_invoices(self, authenticated_client):
        """Test listing invoices."""
        response = authenticated_client.get('/v1/billing/invoices/')

        assert response.status_code == status.HTTP_200_OK
        assert 'data' in response.data
