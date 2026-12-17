from django.contrib import admin

from .models import Payment, StoreSubscription


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['user_email', 'plan', 'amount', 'status', 'payment_method', 'paid_at']
    list_filter = ['plan', 'status']
    search_fields = ['user_email']
    raw_id_fields = ['user']


@admin.register(StoreSubscription)
class StoreSubscriptionAdmin(admin.ModelAdmin):
    list_display = ['user', 'platform', 'product_id', 'environment', 'is_trial', 'expires_at']
    list_filter = ['platform', 'environment', 'is_trial']
    raw_id_fields = ['user']
