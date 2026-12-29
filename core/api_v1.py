"""Mobile app API (/api/v1/)."""

from django.urls import path

from accounts import api as accounts
from billing import api as billing
from content import api as content
from diary import api as diary
from diary.gallery import gallery
from diary.home import home

urlpatterns = [
    # Auth
    path('auth/register/send-code', accounts.register_send_code),
    path('auth/register', accounts.register),
    path('auth/login', accounts.login),
    path('auth/token/refresh', accounts.refresh_token),
    path('auth/forgot-password', accounts.forgot_password),
    path('auth/verify-otp', accounts.verify_otp),
    path('auth/reset-password', accounts.reset_password),
    path('auth/change-password', accounts.change_password),
    path('auth/account', accounts.delete_account),
    # Profile
    path('me', accounts.me),
    path('me/avatar', accounts.upload_avatar),
    path('me/children', accounts.children),
    path('me/children/<int:child_id>', accounts.child_detail),
    path('me/children/<int:child_id>/photo', accounts.upload_child_photo),
    path('me/backgrounds', diary.backgrounds),
    path('me/backgrounds/<int:background_id>', diary.delete_background),
    # Public content
    path('regions', content.regions),
    path('pages/<slug:slug>', content.page),
    path('faqs', content.faqs),
    path('plans', content.plans),
    path('subscription/verify', billing.verify_subscription),
    path('subscription/change', billing.change_plan),
    # Home page
    path('home', home),
    # Days
    path('today', diary.today),
    path('days/<str:date>', diary.day),
    path('inspirations', diary.inspirations),
    # Diary
    path('entries', diary.entries),
    path('entries/<str:date>', diary.entry),
    path('entries/<str:date>/media', diary.add_media),
    path('media/<int:media_id>', diary.delete_media),
    path('gallery', gallery),
    # Favorites
    path('favorites', diary.favorites),
    path('favorites/<str:date>', diary.remove_favorite),
]
