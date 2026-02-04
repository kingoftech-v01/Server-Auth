"""
Custom validators for input validation.

Based on specifications from 04-endpoints-api.md.
"""

import re
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


def validate_password_strength(password: str) -> None:
    """
    Validate password meets security requirements.

    Requirements (from 04-endpoints-api.md):
    - Minimum 12 characters
    - At least 1 uppercase letter
    - At least 1 lowercase letter
    - At least 1 digit
    - At least 1 special character
    """
    if len(password) < 12:
        raise ValidationError(
            _('Password must be at least 12 characters long.'),
            code='password_too_short'
        )

    if not re.search(r'[A-Z]', password):
        raise ValidationError(
            _('Password must contain at least one uppercase letter.'),
            code='password_no_upper'
        )

    if not re.search(r'[a-z]', password):
        raise ValidationError(
            _('Password must contain at least one lowercase letter.'),
            code='password_no_lower'
        )

    if not re.search(r'\d', password):
        raise ValidationError(
            _('Password must contain at least one digit.'),
            code='password_no_digit'
        )

    if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
        raise ValidationError(
            _('Password must contain at least one special character (!@#$%^&*(),.?":{}|<>).'),
            code='password_no_special'
        )


def validate_organization_slug(slug: str) -> None:
    """
    Validate organization slug format.

    Requirements:
    - 3-50 characters
    - Lowercase letters, numbers, and hyphens only
    - Must start with a letter
    """
    if len(slug) < 3 or len(slug) > 50:
        raise ValidationError(
            _('Slug must be between 3 and 50 characters.'),
            code='slug_invalid_length'
        )

    if not re.match(r'^[a-z][a-z0-9-]*$', slug):
        raise ValidationError(
            _('Slug must start with a letter and contain only lowercase letters, numbers, and hyphens.'),
            code='slug_invalid_format'
        )


def validate_product_code(code: str) -> None:
    """
    Validate product code format.

    Requirements:
    - 1-50 characters
    - Uppercase letters, numbers, and underscores only
    """
    if len(code) < 1 or len(code) > 50:
        raise ValidationError(
            _('Product code must be between 1 and 50 characters.'),
            code='product_code_invalid_length'
        )

    if not re.match(r'^[A-Z0-9_]+$', code):
        raise ValidationError(
            _('Product code must contain only uppercase letters, numbers, and underscores.'),
            code='product_code_invalid_format'
        )
