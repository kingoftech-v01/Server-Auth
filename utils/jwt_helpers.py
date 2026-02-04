"""
JWT Helper utilities for token generation and validation.

Based on specifications from:
- 02-logique_metier.md
- 08-mvp-backend.md
"""

import jwt
import hashlib
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from django.conf import settings
from uuid import uuid4


class JWTHelper:
    """Helper class for JWT token operations."""

    @staticmethod
    def generate_access_token(
        user_id: str,
        org_id: str,
        email: str,
        products: list = None,
        scopes: list = None,
        expires_in_minutes: int = 15
    ) -> str:
        """
        Generate an access token with custom claims.

        Claims included:
        - sub: user_id
        - org_id: organization ID
        - email: user email
        - products: list of subscribed product codes
        - scopes: list of permission scopes
        - iat: issued at timestamp
        - exp: expiration timestamp
        - jti: unique token ID
        """
        now = datetime.utcnow()
        payload = {
            'sub': str(user_id),
            'org_id': str(org_id),
            'email': email,
            'products': products or [],
            'scopes': scopes or [],
            'iat': now,
            'exp': now + timedelta(minutes=expires_in_minutes),
            'jti': str(uuid4()),
            'token_type': 'access',
        }

        return jwt.encode(
            payload,
            settings.JWT_PRIVATE_KEY,
            algorithm='RS256'
        )

    @staticmethod
    def generate_refresh_token(
        user_id: str,
        expires_in_days: int = 30
    ) -> tuple[str, str]:
        """
        Generate a refresh token.

        Returns:
            tuple: (token_string, token_hash)
            - token_string: the JWT to send to client
            - token_hash: SHA256 hash to store in database
        """
        now = datetime.utcnow()
        jti = str(uuid4())

        payload = {
            'sub': str(user_id),
            'iat': now,
            'exp': now + timedelta(days=expires_in_days),
            'jti': jti,
            'token_type': 'refresh',
        }

        token = jwt.encode(
            payload,
            settings.JWT_PRIVATE_KEY,
            algorithm='RS256'
        )

        # Hash the token for database storage (never store plaintext)
        token_hash = hashlib.sha256(token.encode()).hexdigest()

        return token, token_hash

    @staticmethod
    def generate_email_verification_token(
        user_id: str,
        email: str,
        expires_in_hours: int = 24
    ) -> str:
        """Generate a token for email verification."""
        now = datetime.utcnow()
        payload = {
            'sub': str(user_id),
            'email': email,
            'action': 'email_verification',
            'iat': now,
            'exp': now + timedelta(hours=expires_in_hours),
            'jti': str(uuid4()),
        }

        return jwt.encode(
            payload,
            settings.JWT_PRIVATE_KEY,
            algorithm='RS256'
        )

    @staticmethod
    def generate_password_reset_token(
        user_id: str,
        expires_in_hours: int = 1
    ) -> str:
        """Generate a token for password reset."""
        now = datetime.utcnow()
        payload = {
            'sub': str(user_id),
            'action': 'password_reset',
            'iat': now,
            'exp': now + timedelta(hours=expires_in_hours),
            'jti': str(uuid4()),
        }

        return jwt.encode(
            payload,
            settings.JWT_PRIVATE_KEY,
            algorithm='RS256'
        )

    @staticmethod
    def decode_token(token: str, verify_exp: bool = True) -> Optional[Dict[str, Any]]:
        """
        Decode and validate a JWT token.

        Args:
            token: The JWT token string
            verify_exp: Whether to verify expiration

        Returns:
            dict: The decoded payload if valid, None if invalid
        """
        try:
            payload = jwt.decode(
                token,
                settings.JWT_PUBLIC_KEY,
                algorithms=['RS256'],
                options={'verify_exp': verify_exp}
            )
            return payload
        except jwt.ExpiredSignatureError:
            return None
        except jwt.InvalidTokenError:
            return None

    @staticmethod
    def hash_token(token: str) -> str:
        """Hash a token for database storage."""
        return hashlib.sha256(token.encode()).hexdigest()

    @staticmethod
    def verify_token_hash(token: str, stored_hash: str) -> bool:
        """Verify a token against its stored hash."""
        return hashlib.sha256(token.encode()).hexdigest() == stored_hash

    @staticmethod
    def introspect_token(token: str) -> Dict[str, Any]:
        """
        Introspect a token for API validation.

        Returns RFC 7662 compliant introspection response.
        """
        payload = JWTHelper.decode_token(token)

        if payload is None:
            return {'active': False}

        return {
            'active': True,
            'token_type': payload.get('token_type', 'access'),
            'sub': payload.get('sub'),
            'user_id': payload.get('sub'),
            'org_id': payload.get('org_id'),
            'email': payload.get('email'),
            'products': payload.get('products', []),
            'scopes': payload.get('scopes', []),
            'scope': ' '.join(payload.get('scopes', [])),
            'exp': payload.get('exp'),
            'iat': payload.get('iat'),
        }
