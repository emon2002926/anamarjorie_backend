from django.contrib import admin

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['user_email', 'plan', 'amount', 'status', 'payment_method', 'paid_at']
    list_filter = ['plan', 'status']
    search_fields = ['user_email']
    raw_id_fields = ['user']
