"""
Pytest fixtures for the Auth Server tests.

Based on specifications from 08-mvp-backend.md.
"""

import pytest
from django.conf import settings
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    """Return an API client for testing."""
    return APIClient()


@pytest.fixture
def user_data():
    """Return sample user registration data."""
    return {
        'email': 'test@example.com',
        'password': 'TestPass123!@#',
        'first_name': 'Test',
        'last_name': 'User'
    }


@pytest.fixture
def create_user(db):
    """Factory fixture to create users."""
    from apps.users.models import User

    def _create_user(
        email='test@example.com',
        password='TestPass123!@#',
        first_name='Test',
        last_name='User',
        is_email_verified=True,
        is_active=True
    ):
        user = User.objects.create_user(
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            is_email_verified=is_email_verified,
            is_active=is_active
        )
        return user

    return _create_user


@pytest.fixture
def verified_user(create_user):
    """Create a verified user."""
    return create_user(
        email='verified@example.com',
        is_email_verified=True
    )


@pytest.fixture
def unverified_user(create_user):
    """Create an unverified user."""
    return create_user(
        email='unverified@example.com',
        is_email_verified=False
    )


@pytest.fixture
def user_with_org(create_user, db):
    """Create a user with an organization."""
    from apps.organizations.models import Organization

    user = create_user(email='org_user@example.com')
    Organization.objects.create(
        owner=user,
        name="Test Organization"
    )
    return user


@pytest.fixture
def authenticated_client(api_client, verified_user):
    """Return an authenticated API client."""
    from utils.jwt_helpers import JWTHelper

    try:
        org = verified_user.organization
        org_id = str(org.id)
    except:
        org_id = ''

    access_token = JWTHelper.generate_access_token(
        user_id=str(verified_user.id),
        org_id=org_id,
        email=verified_user.email
    )

    api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')
    return api_client


@pytest.fixture
def product(db):
    """Create a test product."""
    from apps.billing.models import Product

    return Product.objects.create(
        code='TEST_SAAS',
        name='Test SaaS Product',
        description='A test product',
        is_active=True
    )


@pytest.fixture
def plan(product, db):
    """Create a test plan."""
    from apps.billing.models import Plan

    return Plan.objects.create(
        product=product,
        code='BASIC',
        name='Basic Plan',
        description='Basic features',
        price=9.99,
        currency='USD',
        interval='month',
        features=['feature1', 'feature2'],
        is_active=True
    )


@pytest.fixture
def subscription(user_with_org, product, plan, db):
    """Create a test subscription."""
    from apps.billing.models import Subscription
    from django.utils import timezone
    from datetime import timedelta

    return Subscription.objects.create(
        organization=user_with_org.organization,
        product=product,
        plan=plan,
        status=Subscription.Status.ACTIVE,
        is_active=True,
        current_period_start=timezone.now(),
        current_period_end=timezone.now() + timedelta(days=30)
    )
