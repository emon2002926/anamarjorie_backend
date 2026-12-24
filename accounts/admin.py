from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Child, User


class ChildInline(admin.TabularInline):
    model = Child
    extra = 0


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ['id']
    list_display = ['email', 'full_name', 'plan', 'region', 'status', 'is_staff', 'date_joined']
    list_filter = ['plan', 'status', 'is_staff', 'region']
    search_fields = ['email', 'full_name']
    inlines = [ChildInline]
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Profile', {'fields': ('full_name', 'address', 'phone', 'country', 'avatar', 'region',
                                'notifications_enabled', 'status')}),
        ('Subscription', {'fields': ('plan', 'plan_expires_at', 'test_plan')}),
        ('Admin panel', {'fields': ('is_staff', 'admin_role', 'is_superuser', 'is_active')}),
        ('Dates', {'fields': ('last_login', 'last_active_at', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {'classes': ('wide',), 'fields': ('email', 'full_name', 'password1', 'password2')}),
    )
    readonly_fields = ['last_login', 'last_active_at', 'date_joined']
