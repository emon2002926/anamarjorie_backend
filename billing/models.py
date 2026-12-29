from django.conf import settings
from django.db import models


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
    # Its name when it was paid for: plans can be renamed later.
    plan = models.CharField(max_length=10)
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


class StoreSubscription(models.Model):
    """The App Store / Google Play subscription a user paid for.

    `original_transaction_id` is unique so one store purchase can never unlock
    premium on two accounts.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='store_subscription'
    )
    platform = models.CharField(max_length=10)
    product_id = models.CharField(max_length=100)
    original_transaction_id = models.CharField(max_length=100, unique=True)
    environment = models.CharField(max_length=12, blank=True)
    is_trial = models.BooleanField(default=False)
    expires_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user_id} · {self.product_id} · {self.expires_at:%Y-%m-%d}'
