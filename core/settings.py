from pathlib import Path
import os
import sys
import dj_database_url
from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

IS_COLLECTSTATIC = len(sys.argv) > 1 and sys.argv[1] == 'collectstatic'


def _environment_value(*names, default=''):
    for name in names:
        value = os.environ.get(name, '').strip()
        if value:
            return value
    return default


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/5.0/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DEBUG', 'False' if os.environ.get('VERCEL') else 'True').lower() in {'true', '1', 'yes'}
if not SECRET_KEY:
    if DEBUG or IS_COLLECTSTATIC:
        SECRET_KEY = 'development-only-insecure-key'
    else:
        raise ImproperlyConfigured('DJANGO_SECRET_KEY must be configured outside development.')

VERCEL_URL = os.environ.get('VERCEL_URL', '').strip()
VERCEL_PROJECT_PRODUCTION_URL = os.environ.get('VERCEL_PROJECT_PRODUCTION_URL', '').strip()
PROJECT_VERCEL_HOST = 'pydatakampala-website.vercel.app'
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        'DJANGO_ALLOWED_HOSTS',
        f'localhost,127.0.0.1,testserver,{PROJECT_VERCEL_HOST}',
    ).split(',')
    if host.strip()
]
for vercel_host in (VERCEL_URL, VERCEL_PROJECT_PRODUCTION_URL, PROJECT_VERCEL_HOST):
    if vercel_host and vercel_host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(vercel_host)

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
]
if VERCEL_URL:
    CSRF_TRUSTED_ORIGINS.append(f'https://{VERCEL_URL}')

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'website',
    'management_portal',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'management_portal.middleware.ForcePortalPasswordChangeMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'website.context_processors.site_navigation',
                'management_portal.context_processors.portal_roles',
            ],
        },
    },
]



WSGI_APPLICATION = 'core.wsgi.application'


# Database
# https://docs.djangoproject.com/en/5.0/ref/settings/#databases

DATABASE_URL_NAMES = (
    (
        'ASSETS_DATABASE_URL_UNPOOLED',
        'DATABASE_URL_UNPOOLED',
        'ASSETS_POSTGRES_URL_NON_POOLING',
        'POSTGRES_URL_NON_POOLING',
    )
    if len(sys.argv) > 1 and sys.argv[1] == 'migrate'
    else ()
) + (
    'ASSETS_DATABASE_URL',
    'DATABASE_URL',
    'ASSETS_POSTGRES_URL',
    'POSTGRES_URL',
    'ASSETS_POSTGRES_PRISMA_URL',
    'POSTGRES_PRISMA_URL',
    'ASSETS_DATABASE_URL_UNPOOLED',
    'DATABASE_URL_UNPOOLED',
    'ASSETS_POSTGRES_URL_NON_POOLING',
    'POSTGRES_URL_NON_POOLING',
)
DATABASE_URL = _environment_value(*DATABASE_URL_NAMES)
if DATABASE_URL:
    DATABASES = {
        'default': dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=0,
            ssl_require=True,
        )
    }
elif DEBUG or IS_COLLECTSTATIC:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }
else:
    raise ImproperlyConfigured('DATABASE_URL must be configured outside development.')


# Password validation
# https://docs.djangoproject.com/en/5.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/5.0/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'Africa/Kampala'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.0/howto/static-files/

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

STATICFILES_DIRS = [
    BASE_DIR / 'website' / 'static',
]

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

OBJECT_STORAGE_BUCKET = _environment_value(
    'OBJECT_STORAGE_BUCKET',
    default='assets',
)

if OBJECT_STORAGE_BUCKET:
    storage_options = {
        'bucket_name': OBJECT_STORAGE_BUCKET,
        'access_key': _environment_value(
            'ASSETS_AWS_ACCESS_KEY_ID',
            'AWS_ACCESS_KEY_ID',
            default=None,
        ),
        'secret_key': _environment_value(
            'ASSETS_AWS_SECRET_ACCESS_KEY',
            'AWS_SECRET_ACCESS_KEY',
            default=None,
        ),
        'endpoint_url': _environment_value(
            'ASSETS_AWS_ENDPOINT_URL_S3',
            'AWS_S3_ENDPOINT_URL',
            default=None,
        ),
        'region_name': _environment_value(
            'ASSETS_AWS_REGION',
            'AWS_S3_REGION_NAME',
            default=None,
        ),
        'custom_domain': os.environ.get('AWS_S3_CUSTOM_DOMAIN'),
        'default_acl': None,
        'querystring_auth': os.environ.get(
            'AWS_QUERYSTRING_AUTH',
            'false',
        ).lower() in {'true', '1', 'yes'},
    }
    has_s3_credentials = all((storage_options['access_key'], storage_options['secret_key']))
    if not DEBUG and not IS_COLLECTSTATIC and not has_s3_credentials:
        raise ImproperlyConfigured(
            'AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY must be configured outside development.'
        )
    if has_s3_credentials:
        STORAGES['default'] = {
            'BACKEND': 'storages.backends.s3.S3Storage',
            'OPTIONS': {
                key: value
                for key, value in storage_options.items()
                if value is not None
            },
        }

EMAIL_BACKEND = 'website.email_backend.GmailAPIEmailBackend'
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'PyData Kampala <noreply@pydatakampala.org>')
GMAIL_OAUTH_CLIENT_ID = os.environ.get('GMAIL_OAUTH_CLIENT_ID', '')
GMAIL_OAUTH_CLIENT_SECRET = os.environ.get('GMAIL_OAUTH_CLIENT_SECRET', '')
GMAIL_TOKEN_ENCRYPTION_KEY = os.environ.get('GMAIL_TOKEN_ENCRYPTION_KEY', '')

MEETUP_API_TOKEN = os.environ.get('MEETUP_API_TOKEN', '')
MEETUP_GROUP_URLNAME = os.environ.get('MEETUP_GROUP_URLNAME', 'pydata-kampala')
MEETUP_API_URL = 'https://api.meetup.com/gql-ext'
MEETUP_OAUTH_CLIENT_ID = os.environ.get('MEETUP_OAUTH_CLIENT_ID', '')
MEETUP_OAUTH_CLIENT_SECRET = os.environ.get('MEETUP_OAUTH_CLIENT_SECRET', '')
GOOGLE_DRIVE_API_KEY = os.environ.get('GOOGLE_DRIVE_API_KEY', '')


# Default primary key field type
# https://docs.djangoproject.com/en/5.0/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
