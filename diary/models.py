from django.conf import settings
from django.db import models


class DiaryEntry(models.Model):
    """What the user wrote / attached for one calendar day."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='entries')
    date = models.DateField()
    note = models.TextField(blank=True)
    # Region at the time the entry was made, so past days keep their background
    # after the user changes region.
    region = models.ForeignKey('content.Region', null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date']
        unique_together = [('user', 'date')]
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
    file = models.FileField(upload_to='entries/%Y/%m/')
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name_plural = 'entry media'


class DayFavorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='favorites')
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date']
        unique_together = [('user', 'date')]


class UserBackground(models.Model):
    """Paid plans: the user's own photos replace the region backgrounds."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='backgrounds')
    position = models.PositiveIntegerField(help_text='1 = first day of the month')
    image = models.ImageField(upload_to='backgrounds/%Y/%m/')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['position', 'id']
        unique_together = [('user', 'position')]
