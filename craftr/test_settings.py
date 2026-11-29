"""
Settings for running the test suite.

Use with:

    python3 manage.py test --settings=craftr.test_settings

This exists so the suite runs on a clean checkout with no environment set up
and no PostgreSQL server, which is what kept the apps' tests.py files empty
stubs until issue #106.

It overrides these settings and nothing else: SECRET_KEY and DATABASE_URL
defaults, the staticfiles and default storage backends, SECURE_SSL_REDIRECT,
and four security values pinned to their production defaults (see the end
of this file). Everything else is inherited from craftr.settings. The
parsing that produces the pinned values is tested separately, by
craftr/tests_security.py reloading craftr.settings with a set environment.
"""

import os

# Both have no default in craftr.settings, deliberately, so that a
# misconfigured deployment fails loudly instead of running on a placeholder
# key. Tests need neither to be real, and setdefault means a value already in
# the environment still wins.
os.environ.setdefault("SECRET_KEY", "test-only-key-not-used-in-any-deployment")
os.environ.setdefault("DATABASE_URL", "sqlite://")

from craftr.settings import *  # noqa: E402,F401,F403

# Tests never run collectstatic, so there is no staticfiles.json for the
# manifest backend to read, and the first {% static %} tag in any rendered
# template raises "Missing staticfiles manifest entry". The plain backend
# resolves the same paths without hashing them, which is all a test needs.
#
# Production keeps the manifest backend from issue #111; this override applies
# only while the suite is running.
STORAGES = {
    **STORAGES,  # noqa: F405
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

# Uploads would otherwise try to reach the real S3 bucket. Nothing in the
# suite uploads a file, but pointing this at local temporary storage means a
# test that starts to would fail loudly rather than write to production.
STORAGES["default"] = {
    "BACKEND": "django.core.files.storage.InMemoryStorage",
}

# The test client sends plain http requests. With DEBUG false, the redirect
# from issue #145 would answer every one of them with a 301 to https, so no
# test would reach a view. craftr/tests_security.py turns it back on to test
# the redirect itself. The secure cookie flags and HSTS stay as production
# sets them.
SECURE_SSL_REDIRECT = False

# The security values come from the environment, and a developer's .env
# may set DEBUG=True or a longer HSTS age. Pin them to the production
# defaults so craftr/tests_security.py tests what production sends.
SECURE_HSTS_SECONDS = 3600
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
CSP_REPORT_ONLY = True
