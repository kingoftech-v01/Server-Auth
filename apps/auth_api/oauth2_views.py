"""
OAuth2 views for token introspection.

Based on specifications from 04-endpoints-api.md.
"""

import logging
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated

from .serializers import TokenIntrospectSerializer
from .models import RefreshToken, AuditLog, AuditService
from utils.jwt_helpers import JWTHelper

logger = logging.getLogger(__name__)


class TokenIntrospectView(APIView):
    """
    POST /v1/oauth2/token/introspect/

    Validate a token for external APIs.
    Public endpoint - no authentication required.

    Returns RFC 7662 compliant introspection response.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = TokenIntrospectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        token = serializer.validated_data['token']

        # Introspect the token
        result = JWTHelper.introspect_token(token)

        if result.get('active'):
            logger.debug(f'Token introspection: active for user {result.get("user_id")}')
        else:
            logger.debug('Token introspection: inactive')

        return Response(result)


class TokenRevokeView(APIView):
    """
    POST /v1/oauth2/token/revoke/

    Revoke a token explicitly.
    Requires authentication.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = request.data.get('token')

        if token:
            # Revoke specific refresh token if provided
            token_hash = JWTHelper.hash_token(token)
            revoked = RefreshToken.objects.filter(
                user=request.user,
                token_hash=token_hash
            ).update(is_revoked=True)

            if revoked:
                AuditService.log(
                    action=AuditLog.Action.TOKEN_REVOKED,
                    request=request,
                    user=request.user
                )

        return Response({'status': 'revoked'})
