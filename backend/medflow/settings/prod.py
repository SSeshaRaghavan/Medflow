import dj_database_url
from decouple import config
from django.core.exceptions import ImproperlyConfigured
from .base import *  # noqa: F401, F403

DEBUG = False

if SECRET_KEY.startswith('django-insecure-') or len(SECRET_KEY) < 50:
    raise ImproperlyConfigured(
        'Production SECRET_KEY must be a unique random string of at least 50 characters without django-insecure-.'
    )

ALLOWED_HOSTS = [
    h.strip()
    for h in config('ALLOWED_HOSTS', default='').split(',')
    if h.strip()
]
if not ALLOWED_HOSTS or '*' in ALLOWED_HOSTS:
    raise ImproperlyConfigured('Production ALLOWED_HOSTS must list explicit hostnames (never empty or *).')

CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in config('CORS_ALLOWED_ORIGINS', default='').split(',')
    if o.strip()
]
if any(o == '*' for o in CORS_ALLOWED_ORIGINS):
    raise ImproperlyConfigured('CORS_ALLOWED_ORIGINS must never contain wildcard *. ')

CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in config('CSRF_TRUSTED_ORIGINS', default='').split(',')
    if o.strip()
]

DATABASE_URL = config('DATABASE_URL', default='')
if RUNNING_TESTS:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': ':memory:',
        }
    }
elif DATABASE_URL:
    DATABASES = {
        'default': dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=config('DB_CONN_MAX_AGE', default=600, cast=int),
            ssl_require=config('DB_SSL_REQUIRE', default=True, cast=bool),
        )
    }
else:
    raise ImproperlyConfigured('DATABASE_URL environment variable is required in production.')

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = config('SECURE_SSL_REDIRECT', default=True, cast=bool)
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_HSTS_SECONDS = config('SECURE_HSTS_SECONDS', default=31536000, cast=int)
SECURE_HSTS_INCLUDE_SUBDOMAINS = config('SECURE_HSTS_INCLUDE_SUBDOMAINS', default=True, cast=bool)
SECURE_HSTS_PRELOAD = config('SECURE_HSTS_PRELOAD', default=True, cast=bool)

if DEMO_MODE and RAZORPAY_KEY_ID.startswith('rzp_live_'):
    raise ImproperlyConfigured('Live Razorpay keys (rzp_live_) are forbidden when DEMO_MODE=True.')
if not DEMO_MODE and RAZORPAY_KEY_ID.startswith('rzp_test_'):
    raise ImproperlyConfigured('Test Razorpay keys (rzp_test_) cannot be used when DEMO_MODE=False.')
