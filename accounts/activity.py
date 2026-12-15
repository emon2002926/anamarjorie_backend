from datetime import timedelta

from django.utils import timezone


def touch_last_active(user):
    """Record activity at most once an hour (keeps writes cheap)."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return
    now = timezone.now()
    if user.last_active_at is None or now - user.last_active_at > timedelta(hours=1):
        type(user).objects.filter(pk=user.pk).update(last_active_at=now)
        user.last_active_at = now
