from rest_framework_simplejwt.authentication import JWTAuthentication

from .activity import touch_last_active


class ActivityJWTAuthentication(JWTAuthentication):
    """JWT auth that also records the user's last activity (for the admin panel)."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            touch_last_active(result[0])
        return result
