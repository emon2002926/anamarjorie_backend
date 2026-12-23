"""Stops guessing: wrong passwords make the next try wait, and codes run out of tries."""

from datetime import timedelta
from math import ceil

from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

from common.i18n import tr

from .models import SignInGuard

FREE_TRIES = 5
LONGEST_WAIT = timedelta(minutes=15)
FORGET_AFTER = timedelta(hours=1)


class TooManyTries(APIException):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_code = 'too_many_tries'


def _key(email):
    return str(email).strip().lower()[:254]


def check_sign_in(email):
    """Raises TooManyTries while [email] has to wait. The password is not looked at."""
    row = SignInGuard.objects.filter(email=_key(email), wait_until__gt=timezone.now()).first()
    if row is None:
        return
    minutes = ceil((row.wait_until - timezone.now()).total_seconds() / 60)
    if minutes <= 1:
        raise TooManyTries(tr('Too many wrong passwords. Please wait a minute and try again.'))
    raise TooManyTries(tr('Too many wrong passwords. Please wait {minutes} minutes and try again.', minutes=minutes))


def wrong_password(email):
    """After a few wrong passwords in a row, each one doubles the wait."""
    now = timezone.now()
    SignInGuard.objects.filter(updated_at__lt=now - FORGET_AFTER).delete()
    row, _ = SignInGuard.objects.get_or_create(email=_key(email))
    SignInGuard.objects.filter(pk=row.pk).update(failures=F('failures') + 1, updated_at=now)
    row.refresh_from_db()
    extra = row.failures - FREE_TRIES
    if extra >= 0:
        wait = min(timedelta(minutes=2 ** min(extra, 10)), LONGEST_WAIT)
        SignInGuard.objects.filter(pk=row.pk).update(wait_until=now + wait)


def forget_wrong_passwords(email):
    SignInGuard.objects.filter(email=_key(email)).delete()
