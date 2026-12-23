from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

from .activity import touch_last_active


def check_session(user, token):
    """Refuses a sign-in made before the user's password last changed."""
    start = user.sessions_valid_from
    if start is not None and token.get('iat', 0) < int(start.timestamp()):
        raise AuthenticationFailed('Session expired. Please sign in again.')


class ActivityJWTAuthentication(JWTAuthentication):
    """JWT auth that also records the user's last activity (for the admin panel)."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        check_session(user, validated_token)
        return user

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            touch_last_active(result[0])
        return result
