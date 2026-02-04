"""
Custom exception handler for REST Framework.

Based on specifications from 04-endpoints-api.md.
"""

from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status
import logging

logger = logging.getLogger(__name__)


# Standard error codes
ERROR_CODES = {
    'AUTH_REQUIRED': (status.HTTP_401_UNAUTHORIZED, 'Missing or invalid authorization header'),
    'AUTH_FAILED': (status.HTTP_401_UNAUTHORIZED, 'Invalid email or password'),
    'EMAIL_NOT_VERIFIED': (status.HTTP_403_FORBIDDEN, 'Email not verified'),
    'INSUFFICIENT_PERMISSIONS': (status.HTTP_403_FORBIDDEN, 'Insufficient permissions'),
    'NOT_FOUND': (status.HTTP_404_NOT_FOUND, 'Resource not found'),
    'EMAIL_CONFLICT': (status.HTTP_409_CONFLICT, 'Email already registered'),
    'SUBSCRIPTION_EXISTS': (status.HTTP_409_CONFLICT, 'Already subscribed to this product'),
    'VALIDATION_ERROR': (status.HTTP_422_UNPROCESSABLE_ENTITY, 'Validation failed'),
    'RATE_LIMIT_EXCEEDED': (status.HTTP_429_TOO_MANY_REQUESTS, 'Too many requests'),
    'SERVER_ERROR': (status.HTTP_500_INTERNAL_SERVER_ERROR, 'Internal server error'),
    'STRIPE_ERROR': (status.HTTP_503_SERVICE_UNAVAILABLE, 'Payment service error'),
    'TOKEN_EXPIRED': (status.HTTP_400_BAD_REQUEST, 'Token expired'),
    'TOKEN_INVALID': (status.HTTP_400_BAD_REQUEST, 'Invalid token'),
    'PASSWORD_WEAK': (status.HTTP_400_BAD_REQUEST, 'Password does not meet requirements'),
    'REFRESH_INVALID': (status.HTTP_401_UNAUTHORIZED, 'Refresh token invalid or expired'),
    'PLAN_NOT_FOUND': (status.HTTP_404_NOT_FOUND, 'Plan not found'),
}


class APIException(Exception):
    """Base exception for API errors."""

    def __init__(self, code: str, detail: str = None, extra_data: dict = None):
        self.code = code
        self.detail = detail or ERROR_CODES.get(code, (500, 'Unknown error'))[1]
        self.status_code = ERROR_CODES.get(code, (500, ''))[0]
        self.extra_data = extra_data or {}
        super().__init__(self.detail)


def custom_exception_handler(exc, context):
    """
    Custom exception handler that returns consistent error responses.

    Response format:
    {
        "error": "description",
        "code": "ERROR_CODE"
    }
    """
    # Call REST framework's default exception handler first
    response = exception_handler(exc, context)

    if response is not None:
        # Customize the response format
        error_data = {
            'error': response.data.get('detail', str(response.data)),
            'code': 'VALIDATION_ERROR' if response.status_code == 400 else 'SERVER_ERROR',
        }

        # Handle specific DRF exceptions
        if hasattr(exc, 'detail'):
            if isinstance(exc.detail, dict):
                # Validation errors
                error_data['error'] = exc.detail
                error_data['code'] = 'VALIDATION_ERROR'
            elif isinstance(exc.detail, list):
                error_data['error'] = exc.detail[0] if exc.detail else 'Validation error'
                error_data['code'] = 'VALIDATION_ERROR'
            else:
                error_data['error'] = str(exc.detail)

        response.data = error_data

    elif isinstance(exc, APIException):
        # Handle custom API exceptions
        error_data = {
            'error': exc.detail,
            'code': exc.code,
        }
        if exc.extra_data:
            error_data.update(exc.extra_data)

        response = Response(error_data, status=exc.status_code)

        # Log the error (but not sensitive data)
        logger.warning(
            f"API Error: {exc.code} - {exc.detail}",
            extra={
                'code': exc.code,
                'status_code': exc.status_code,
                'path': context['request'].path if context.get('request') else None,
            }
        )

    return response
