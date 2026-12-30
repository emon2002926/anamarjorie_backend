"""Django settings for the Diario de Mama backend.

Values that differ per environment come from `.env` (see `.env.example`).
"""

import os
from datetime import timedelta
from pathlib import Path

from corsheaders.defaults import default_headers
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in {'1', 'true', 'yes', 'on'}


def env_list(name, default=''):
    return [item.strip() for item in os.getenv(name, default).split(',') if item.strip()]


# Off unless it is asked for: with DEBUG on, anyone can read errors and reset codes.
DEBUG = env_bool('DEBUG', False)

# Signs every sign-in. Whoever knows it can be any user, so a public one is refused.
DEV_SECRET_KEY = 'django-insecure-dev-only-change-me-in-production'
SECRET_KEY = os.getenv('SECRET_KEY', '').strip() or DEV_SECRET_KEY
if not DEBUG and SECRET_KEY in (DEV_SECRET_KEY, 'change-me'):
    raise ImproperlyConfigured(
        'Set SECRET_KEY to a long random value on this server. For work on your own '
        'computer set DEBUG=True instead (see .env.example).'
    )
ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', 'localhost,127.0.0.1,10.0.2.2')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'corsheaders',
    'accounts',
    'content',
    'diary',
    'billing',
    'adminpanel',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'common.i18n.AppLanguageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': os.getenv('DB_PATH', str(BASE_DIR / 'db.sqlite3')),
        # When several people save at the same moment, each waits for its turn.
        # Without this the later ones fail with "database is locked".
        'OPTIONS': {'transaction_mode': 'IMMEDIATE', 'timeout': 20},
    }
}

AUTH_USER_MODEL = 'accounts.User'
AUTHENTICATION_BACKENDS = ['accounts.backends.GuardedBackend']

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = os.getenv('TIME_ZONE', 'UTC')
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = os.getenv('MEDIA_ROOT', str(BASE_DIR / 'media'))

CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS', '')
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# /django-admin/ signs in with a cookie: only over https on a real server.
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
# Browsers then use https by themselves for 30 days. The proxy redirects the rest.
SECURE_HSTS_SECONDS = 0 if DEBUG else 30 * 24 * 60 * 60

# Uploads (photos / short videos / audio)
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
MAX_UPLOAD_SIZE_MB = int(os.getenv('MAX_UPLOAD_SIZE_MB', '100'))

# ── Email (OTP codes) ────────────────────────────────────────────────────────
EMAIL_BACKEND = os.getenv(
    'EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend'
)
EMAIL_HOST = os.getenv('EMAIL_HOST', '')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', True)
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'Diario de Mama <no-reply@diariodemama.app>')

# ── Logging ──────────────────────────────────────────────────────────────────
# Django only prints request errors to the console when DEBUG=True. Under gunicorn
# (DEBUG=False) that would hide every traceback, so always send them to stderr,
# where Docker / the hosting dashboard shows them.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'plain': {'format': '%(asctime)s %(levelname)s %(name)s: %(message)s'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'plain'},
    },
    'root': {'handlers': ['console'], 'level': 'INFO'},
    'loggers': {
        'django.request': {'handlers': ['console'], 'level': 'ERROR', 'propagate': False},
    },
}

# ── CORS (the admin panel is deployed separately) ────────────────────────────
CORS_ALLOWED_ORIGINS = env_list(
    'CORS_ALLOWED_ORIGINS', 'http://localhost:3000,http://127.0.0.1:3000'
)
CORS_ALLOW_HEADERS = (*default_headers, 'x-utc-offset-minutes')
# Pictures too: the panel's preview reads their colours, as the app does.
CORS_URLS_REGEX = r'^/(api|media)/.*$'

# ── REST framework ───────────────────────────────────────────────────────────
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'accounts.authentication.ActivityJWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
    'DEFAULT_PARSER_CLASSES': [
        'common.parsers.JSONObjectParser',
        'rest_framework.parsers.FormParser',
        'rest_framework.parsers.MultiPartParser',
    ],
    'EXCEPTION_HANDLER': 'common.exceptions.api_exception_handler',
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(days=30),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=90),
    'AUTH_HEADER_TYPES': ('Bearer',),
    'UPDATE_LAST_LOGIN': True,
}

# Admin panel sessions: 1 day, or 30 days with "remember me".
ADMIN_TOKEN_LIFETIME = timedelta(days=1)
ADMIN_REMEMBER_TOKEN_LIFETIME = timedelta(days=30)

# Password reset codes
RESET_CODE_TTL_MINUTES = 15

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Test phase: people switch plans in the app without paying. On for now, so that
# every plan can be shown. BEFORE THE APP IS PUBLISHED set PLAN_TESTING=False on
# the server; everyone is then back on the plan they paid for.
PLAN_TESTING = env_bool('PLAN_TESTING', True)

# Shown on the public /support page. The app stores need a way to reach you.
SUPPORT_EMAIL = os.getenv('SUPPORT_EMAIL', '').strip()

# In-app purchases (App Store Server API)
APPLE_BUNDLE_ID = os.getenv('APPLE_BUNDLE_ID', '')
APPLE_ISSUER_ID = os.getenv('APPLE_ISSUER_ID', '')
APPLE_KEY_ID = os.getenv('APPLE_KEY_ID', '')
APPLE_PRIVATE_KEY_PATH = os.getenv('APPLE_PRIVATE_KEY_PATH', '')

# Disable to revert clients to the original URLs without changing stored media.
OPTIMIZED_IMAGES = env_bool('OPTIMIZED_IMAGES', True)
