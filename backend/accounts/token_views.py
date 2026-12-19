import secrets

import jwt
from django.db import transaction
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_variables
from rest_framework import serializers
from rest_framework.authentication import BaseAuthentication, SessionAuthentication
from rest_framework.decorators import api_view, authentication_classes, parser_classes, permission_classes
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from . import api_tokens as tokens, google_views
from .models import ApiGrant
from .security import api_error
from .views import throttled, user_payload

google_with_csrf = csrf_protect(google_views.sign_in)


class AccessAuthentication(BaseAuthentication):
    @sensitive_variables("token")
    def authenticate(self, request):
        token = tokens.bearer_value(request)
        if token is None:
            return None
        try:
            return tokens.authenticate_access(request._request, token), None
        except jwt.InvalidTokenError:
            raise AuthenticationFailed("The access token is invalid or expired.") from None

    def authenticate_header(self, request):
        return "Bearer"


class VerifySerializer(serializers.Serializer):
    token = serializers.CharField(max_length=2048, trim_whitespace=False, write_only=True)


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([AllowAny])
def google_sign_in(request):
    return google_with_csrf(request._request)


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
@parser_classes([JSONParser])
@sensitive_variables("raw", "claims", "jti")
def refresh(request):
    if request.data != {}:
        return api_error("invalid_request", "Send an empty JSON object.", 400)
    if limited := throttled(request._request, "jwt_refresh", str(request.user.pk), account_limit=120, ip_limit=240):
        return limited
    try:
        raw = request.COOKIES.get(tokens.COOKIE)
        claims = tokens.decode(raw, "refresh")
    except jwt.InvalidTokenError:
        return api_error("invalid_refresh", "Sign in to renew your session.", 401)
    with transaction.atomic():
        grant = ApiGrant.objects.select_for_update().filter(pk=claims["gid"]).first()
        if (grant is None or not tokens.grant_matches(grant, claims, request.user)
                or not tokens.cookie_matches(request, grant)):
            return api_error("invalid_refresh", "Sign in to renew your session.", 401)
        if not constant_time_compare(grant.refresh_digest, tokens.digest(claims["jti"])):
            return api_error("refresh_rotated", "This refresh token has already been used.", 409)
        jti = secrets.token_urlsafe(32)
        grant.refresh_digest = tokens.digest(jti)
        grant.save(update_fields=["refresh_digest"])
        return tokens.set_refresh(Response(tokens.access_payload(grant)), grant, jti)


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([AllowAny])
@parser_classes([JSONParser])
@sensitive_variables("serializer")
def verify(request):
    if limited := throttled(request._request, "jwt_verify", ip_limit=90):
        return limited
    serializer = VerifySerializer(data=request.data)
    if not serializer.is_valid() or set(request.data) != {"token"}:
        return api_error("invalid_request", "Send an application access token.", 400)
    try:
        tokens.authenticate_access(request._request, serializer.validated_data["token"], read_only=True)
    except jwt.InvalidTokenError:
        return api_error("invalid_access", "The access token is invalid or expired.", 401)
    return Response({"valid": True})


@api_view(["GET"])
@authentication_classes([AccessAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def me(request):
    return Response({"user": user_payload(request.user)})
