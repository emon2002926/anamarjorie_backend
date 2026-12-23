from django.urls import path

from . import api

urlpatterns = [
    path('auth/login', api.login),
    path('auth/logout', api.logout),
    path('auth/me', api.me),
    path('auth/forgot-password', api.forgot_password),
    path('auth/verify-code', api.verify_code),
    path('auth/reset-password', api.reset_password),
    path('dashboard/stats', api.dashboard_stats),
    path('users', api.users),
    path('users/<int:user_id>', api.user_detail),
    path('payments', api.payments),
    path('payments/export', api.payments_export),
    path('administrators', api.administrators),
    path('administrators/<int:admin_id>', api.administrator_detail),
    path('regions', api.regions),
    path('regions/<int:region_id>/photos', api.region_photos),
    path('regions/<int:region_id>/photos/<int:position>', api.region_photo),
    path('regions/<int:region_id>/inspiration-photos', api.inspiration_photos),
    path('regions/<int:region_id>/inspiration-photos/<int:position>', api.inspiration_photo),
    path('inspirations', api.inspirations),
    path('inspirations/<int:position>', api.inspiration),
    path('inspirations/<int:position>/image', api.inspiration_image),
    path('account', api.account),
    path('account/password', api.account_password),
]
