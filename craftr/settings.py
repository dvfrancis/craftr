from pathlib import Path
import os
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured
import dj_database_url
from dotenv import load_dotenv

if os.path.isfile(".env"):
    load_dotenv()

DEBUG = os.environ.get('DEBUG', 'False') == 'True'

# Email goes through Amazon SES, which has dominicfrancis.co.uk verified with
# DKIM, so any address on the domain can send.
#
# DEFAULT_FROM_EMAIL was never set, so Django fell back to webmaster@localhost
# and every message was refused by the mail server. Nothing the app sends -
# the contact form, password resets - has ever been delivered.
#
# No credentials are configured: django-ses uses boto3, which picks up the
# EC2 instance role. The role may only send as the address below.
DEFAULT_FROM_EMAIL = 'craftr@dominicfrancis.co.uk'

if DEBUG:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

if not DEBUG:
    EMAIL_BACKEND = 'django_ses.SESBackend'
    AWS_SES_REGION_NAME = 'eu-west-2'
    AWS_SES_REGION_ENDPOINT = 'email.eu-west-2.amazonaws.com'
    # django-ses throttles itself by calling ses:GetSendQuota before every
    # send. That action cannot be scoped to a resource, so allowing it would
    # mean granting it account-wide. SES enforces its own rate limit anyway.
    AWS_SES_AUTO_THROTTLE = None

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("SECRET_KEY")

# Both lists come from the environment as comma-separated values, so the same
# code runs on Railway and on the AWS box without an edit. The defaults are the
# values that were previously hardcoded here, so leaving the variables unset
# keeps the existing deployment behaving exactly as before.
CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in os.environ.get(
        "CSRF_TRUSTED_ORIGINS",
        "http://127.0.0.1:8000/,https://*.herokuapp.com,"
        "https://*.railway.app,https://*.vercel.app",
    ).split(",") if o.strip()
]

ALLOWED_HOSTS = [
    h.strip() for h in os.environ.get(
        "ALLOWED_HOSTS",
        "localhost,127.0.0.1,.railway.app,.vercel.app",
    ).split(",") if h.strip()
]

# Canonical links, Open Graph URLs and JSON-LD are built from this, not from
# the request's Host header. Every allowed host would otherwise declare itself
# canonical, and search engines would index each alias as a separate page.
SITE_URL = os.environ.get(
    "SITE_URL", "https://craftr.dominicfrancis.co.uk"
).rstrip("/")
# A bare host, copied in the ALLOWED_HOSTS style, would give relative
# canonicals and "://" sitemap entries without any error, so fail at start.
_site = urlsplit(SITE_URL)
if _site.scheme not in ("http", "https") or not _site.netloc or any(
    (_site.path, _site.query, _site.fragment)
):
    raise ImproperlyConfigured(
        "SITE_URL must be a scheme and host only, such as "
        "https://craftr.dominicfrancis.co.uk"
    )


INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sitemaps',
    'home',
    'diary',
    'details',
    'faq',
    'contact',
    'login',
    'register',
    'account',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'craftr.middleware.SecurityHeadersMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'craftr.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'craftr/templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'craftr.seo.site_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'craftr.wsgi.application'


# Database
# https://docs.djangoproject.com/en/5.2/ref/settings/#databases
#
# TLS is required for the managed PostgreSQL this points at in production and
# in development, so ssl_require stays on for anything that speaks it.
#
# SQLite has no such concept, and dj-database-url passes the option straight
# through to the driver, which rejects it with "Connection() got an unexpected
# keyword argument 'sslmode'". Making the flag conditional is what lets the
# test suite run without a PostgreSQL server:
#
#   DATABASE_URL=sqlite:// python3 manage.py test
#
# Production is unaffected: its URL is postgres://, so ssl_require is True
# exactly as before.
DATABASE_URL = os.environ.get('DATABASE_URL', '')

DATABASES = {
    'default': dj_database_url.config(
        default=DATABASE_URL,
        conn_max_age=600,
        ssl_require=not DATABASE_URL.startswith('sqlite'),
    )
}

LOGIN_URL = '/login/'
LOGIN_REDIRECT_URL = '/account/'


AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': (
            'django.contrib.auth.password_validation.'
            'UserAttributeSimilarityValidator'
        ),
    },
    {
        'NAME': (
            'django.contrib.auth.password_validation.MinimumLengthValidator'
        ),
    },
    {
        'NAME': (
            'django.contrib.auth.password_validation.'
            'CommonPasswordValidator'
        ),
    },
    {
        'NAME': (
            'django.contrib.auth.password_validation.'
            'NumericPasswordValidator'
        ),
    },
]

LANGUAGE_CODE = 'en-gb'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')

# BASE_DIR/'static' has never existed. The only static sources in the repo
# sit under the project package, which is not in INSTALLED_APPS and so is
# never reached by AppDirectoriesFinder either.
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'craftr', 'static')]

# Django 5.1 replaced DEFAULT_FILE_STORAGE and STATICFILES_STORAGE with this
# dict. The old names were ignored in silence, which is why STATIC_ROOT held
# no compressed assets and no staticfiles.json manifest until issue #112.
#
# staticfiles uses the manifest backend, which stamps a content hash into
# every filename and records the mapping in staticfiles.json. A changed
# stylesheet therefore reaches browsers immediately instead of waiting for a
# cache to expire, and unchanged files can be cached indefinitely.
#
# The cost is that every {% static %} tag is resolved through that manifest
# and raises ValueError on a miss, so a deploy that skipped collectstatic
# would take the whole site down rather than one page. Two things make that
# safe here, and both were checked rather than assumed (issue #111):
# apps-box-config's deploy-app runs collectstatic on every Django deploy, and
# every static reference in the project has a live source, since the
# unreproducible leftovers in STATIC_ROOT went in #110.
STORAGES = {
    # Uploaded images moved to S3 in issue #112. Every row was rewritten from
    # a Cloudinary public ID to a key like classes/<name>.webp by
    # details/0012 and register/0004, so this backend and those migrations
    # have to move together: point this at S3 with the old IDs still in the
    # column, or roll the data back without reverting this, and every image
    # 404s.
    'default': {
        # S3Storage plus a one-year Cache-Control on class and instructor
        # images (issue #146). See craftr/storage.py.
        'BACKEND': 'craftr.storage.MediaStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

# S3Storage reads these settings itself, so STORAGES above needs no OPTIONS
# block. No credentials appear here: boto3 picks up the EC2 instance role,
# which infra/media-permissions.yaml grants PutObject and GetObject on the
# three upload prefixes and nothing else.
#
# The bucket is shared. It holds one folder per dominicfrancis.co.uk site,
# and AWS_LOCATION below is the folder Craftr owns.
AWS_STORAGE_BUCKET_NAME = os.environ.get(
    'AWS_STORAGE_BUCKET_NAME', 'portfolio-dominicfrancis'
)
AWS_S3_REGION_NAME = os.environ.get('AWS_S3_REGION_NAME', 'eu-west-2')

# Every key this application writes or reads gets this prefix. The two static
# sites in the same bucket reach their folder through a CloudFront origin
# path instead, which is enough for them because nothing writes to them.
# Django writes through boto3, straight to S3, so CloudFront never sees an
# upload and an origin path would leave every new file at the bucket root.
#
# Do not set both. An origin path of /craftr on the distribution and this
# setting together produce keys of craftr/craftr/classes/..., and the
# duplication only shows up on the first upload after the change.
#
# S3Storage applies this when it builds a key and strips it again when it
# hands the name back, so the database still stores classes/example.webp.
# Moving the folder is therefore a settings change and a copy in S3, with no
# data migration.
AWS_LOCATION = os.environ.get('AWS_LOCATION', 'craftr')

# Serve through CloudFront rather than the bucket's own endpoint. The bucket
# blocks all public access, so this is the only route a browser has to it.
AWS_S3_CUSTOM_DOMAIN = os.environ.get(
    'AWS_S3_CUSTOM_DOMAIN', 'media.craftr.dominicfrancis.co.uk'
)

# Unsigned URLs. The objects are public through CloudFront, and signing would
# add a query string that defeats caching for no benefit.
AWS_QUERYSTRING_AUTH = False

# The bucket has ACLs disabled, which is the modern default. Sending one at
# all would be rejected.
AWS_DEFAULT_ACL = None

# Let django-storages rename on collision instead of silently overwriting an
# existing key. It is also why the IAM policy grants GetObject: the check for
# an existing key is a HEAD request.
AWS_S3_FILE_OVERWRITE = False

# Fallbacks for records with no image. These were Cloudinary public IDs built
# into two views at request time; they are now real files in the repository,
# served by WhiteNoise alongside the backgrounds and logo moved in #115.
DEFAULT_CLASS_IMAGE_URL = STATIC_URL + 'craftr/images/class-placeholder.jpg'
DEFAULT_INSTRUCTOR_IMAGE_URL = (
    STATIC_URL + 'craftr/images/instructor-placeholder.jpg'
)
DEFAULT_PROFILE_IMAGE_URL = (
    STATIC_URL + 'craftr/images/profile-placeholder.jpg'
)

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Django sends 500 tracebacks to ADMINS by email and prints nothing when
# DEBUG is False. With no ADMINS set, unhandled exceptions vanish entirely.
# Writing to stderr puts them wherever the process log goes - the console in
# development, the systemd journal in production. The app's own loggers are
# covered by root, since its apps are top-level modules rather than sharing a
# package namespace.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'WARNING',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}

# Issue #145. nginx terminates TLS and sends X-Forwarded-Proto to Gunicorn
# (checked in /etc/nginx/conf.d/craftr.conf), so request.is_secure() can
# trust this header. The deploy smoke test sends it too, so the redirect
# below does not fail the smoke test. Without the header, SecurityMiddleware
# would never send HSTS, because it only does so on secure requests.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
# Start at one hour so a mistake expires quickly. Raise it to 31536000 (one
# year) through the environment after a week with no problems. No preload
# and no subdomains: other sites use subdomains of dominicfrancis.co.uk.
# check --deploy warns about both (W005, W021); they stay off on purpose.
SILENCED_SYSTEM_CHECKS = ['security.W005', 'security.W021']
# An empty value falls back to the default. Anything else that is not a
# whole number stops start-up with a message that names the variable,
# rather than a bare ValueError traceback in the deploy log.
try:
    SECURE_HSTS_SECONDS = 0 if DEBUG else int(
        os.environ.get('SECURE_HSTS_SECONDS', '').strip() or '3600'
    )
except ValueError:
    raise ImproperlyConfigured(
        "SECURE_HSTS_SECONDS must be a whole number of seconds"
    )

# Sent by craftr.middleware.SecurityHeadersMiddleware. Google Analytics
# (issue #139) loads gtag.js from googletagmanager.com and sends hits to the
# google-analytics.com and analytics.google.com hosts, so all three appear.
# With Google Signals on, it also sends to g.doubleclick.net and to a
# Google search domain. www.google.com and www.google.co.uk are allowed;
# visitors routed to another country's domain would lose those hits once
# the policy is enforced, so check the console before enforcing it.
# The fonts are self-hosted since #146, so no font host is listed.
CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    "script-src 'self' https://www.googletagmanager.com",
    "style-src 'self'",
    "font-src 'self'",
    "img-src 'self' data: https://{} https://*.google-analytics.com "
    "https://*.analytics.google.com https://*.googletagmanager.com "
    "https://*.g.doubleclick.net https://www.google.com "
    "https://www.google.co.uk".format(AWS_S3_CUSTOM_DOMAIN),
    "connect-src 'self' https://*.google-analytics.com "
    "https://*.analytics.google.com https://*.googletagmanager.com "
    "https://*.g.doubleclick.net https://www.google.com "
    "https://www.google.co.uk",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])
# Report-only until the browser console shows no violations on every page.
# The policy has no report endpoint, so check by hand: every public page,
# the 404 page, /admin/ while logged in, and a page after accepting
# analytics. Then set CSP_REPORT_ONLY=False in the environment to enforce
# it. Only false, 0 or no (any case) enforce; a typo stays report-only.
_csp_mode = os.environ.get('CSP_REPORT_ONLY', 'True').strip().lower()
CSP_REPORT_ONLY = _csp_mode not in ('false', '0', 'no')
PERMISSIONS_POLICY = (
    "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
)
