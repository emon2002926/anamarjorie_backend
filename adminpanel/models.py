from django.db import models


class AppSetting(models.Model):
    """Small key/value store edited from the admin panel's Settings page."""

    key = models.CharField(max_length=60, primary_key=True)
    value = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.key
