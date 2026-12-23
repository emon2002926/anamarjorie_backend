from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import PermissionDenied

from .limits import TooManyTries, check_sign_in, forget_wrong_passwords, wrong_password


class GuardedBackend(ModelBackend):
    """Email and password sign-in for the app, the panel and /django-admin/, with a wait
    after repeated wrong passwords."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        email = username or kwargs.get('email')
        if not email or password is None:
            return None
        try:
            check_sign_in(email)
        except TooManyTries as exc:
            raise PermissionDenied from exc
        user = super().authenticate(request, username=email, password=password)
        if user is None:
            wrong_password(email)
        else:
            forget_wrong_passwords(email)
        return user
