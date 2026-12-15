from django.conf import settings
from django.db import models

from accounts.models import Plan


class Payment(models.Model):
    class Status(models.TextChoices):
        PAID = 'Paid', 'Paid'
        ACTIVE = 'Active', 'Active'
        PENDING = 'Pending', 'Pending'
        FAILED = 'Failed', 'Failed'
        REFUNDED = 'Refunded', 'Refunded'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='payments'
    )
    user_email = models.EmailField(help_text='Kept when the user is deleted.')
    plan = models.CharField(max_length=10, choices=Plan.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PAID)
    payment_method = models.CharField(max_length=40, default='Card')
    paid_at = models.DateTimeField()

    class Meta:
        ordering = ['-paid_at', 'id']

    def __str__(self):
        return f'{self.user_email} · {self.plan} · {self.amount}'

    def save(self, *args, **kwargs):
        if self.user_id and not self.user_email:
            self.user_email = self.user.email
        super().save(*args, **kwargs)
