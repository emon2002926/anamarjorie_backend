import secrets
from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils import timezone


def entry_file_path(media, filename):
    """Uploaded files open without signing in, so nobody may be able to guess the address."""
    ending = Path(filename).suffix.lower()[:10]
    return f'entries/{timezone.now():%Y/%m}/{secrets.token_urlsafe(16)}{ending}'


class DiaryEntry(models.Model):
    """What the user wrote / attached about one child for one calendar day."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='entries')
    # None: written before the account had a child. The first child gets these
    # (see services.give_to_first_child).
    child = models.ForeignKey(
        'accounts.Child', null=True, blank=True, on_delete=models.CASCADE, related_name='entries'
    )
    date = models.DateField()
    note = models.TextField(blank=True)
    # Region at the time the entry was made (a record only: backgrounds follow
    # the user's current region).
    region = models.ForeignKey('content.Region', null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date']
        constraints = [
            models.UniqueConstraint(fields=['child', 'date'], name='one_entry_per_child_and_day'),
            models.UniqueConstraint(
                fields=['user', 'date'], condition=models.Q(child=None), name='one_entry_per_day_without_child'
            ),
        ]
        verbose_name_plural = 'diary entries'

    def __str__(self):
        return f'{self.user} · {self.date}'


class EntryMedia(models.Model):
    class Kind(models.TextChoices):
        PHOTO = 'photo', 'Photo'
        VIDEO = 'video', 'Video'
        AUDIO = 'audio', 'Audio'

    entry = models.ForeignKey(DiaryEntry, on_delete=models.CASCADE, related_name='media')
    kind = models.CharField(max_length=5, choices=Kind.choices)
    file = models.FileField(upload_to=entry_file_path)
    # None: not measured yet (see the command measure_files).
    size = models.PositiveBigIntegerField(null=True, blank=True, help_text='Bytes')
    # Videos and recordings only. None as well when the file doesn't say.
    seconds = models.FloatField(null=True, blank=True)
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name_plural = 'entry media'


class DayFavorite(models.Model):
    """A heart: on the memory of one child, or without a child on the day's inspiration."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='favorites')
    child = models.ForeignKey(
        'accounts.Child', null=True, blank=True, on_delete=models.CASCADE, related_name='favorites'
    )
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', 'child__order', 'id']
        constraints = [
            models.UniqueConstraint(fields=['child', 'date'], name='one_heart_per_child_and_day'),
            models.UniqueConstraint(
                fields=['user', 'date'], condition=models.Q(child=None), name='one_heart_per_inspiration'
            ),
        ]


class UserBackground(models.Model):
    """Paid plans: the user's own photos replace the region backgrounds."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='backgrounds')
    position = models.PositiveIntegerField(help_text='1 = first day of the month')
    image = models.ImageField(upload_to='backgrounds/%Y/%m/')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['position', 'id']
        unique_together = [('user', 'position')]
