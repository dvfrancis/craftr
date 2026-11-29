"""Tests for the security headers and cookie flags from issue #145."""

import importlib
import os
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.test import override_settings
from django.urls import reverse

import craftr.settings
from craftr.middleware import SecurityHeadersMiddleware


def load_settings(**env):
    """
    Import craftr.settings again with a given environment.

    django.conf.settings is a separate copy made at start-up, so reloading
    the module changes nothing the running tests use.

    Args:
        **env: Environment variables to set for the import.

    Returns:
        module: The freshly imported settings module.
    """
    base = {"SECRET_KEY": "x", "DATABASE_URL": "sqlite://"}
    base.update(env)
    with mock.patch.dict(os.environ, base, clear=True):
        return importlib.reload(craftr.settings)


class SecurityHeaderTests(TestCase):
    """Cover HSTS, the policy headers, the redirect and the cookie flags."""

    def test_https_request_gets_hsts_for_one_hour(self):
        """A request that nginx marks as https gets a one-hour HSTS."""
        response = self.client.get(
            reverse("faq"), HTTP_X_FORWARDED_PROTO="https"
        )
        self.assertEqual(
            response.headers["Strict-Transport-Security"], "max-age=3600"
        )

    def test_hsts_has_no_preload_or_subdomains(self):
        """Other sites use subdomains of the parent domain."""
        self.assertFalse(settings.SECURE_HSTS_PRELOAD)
        self.assertFalse(settings.SECURE_HSTS_INCLUDE_SUBDOMAINS)

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_plain_http_is_redirected_to_https(self):
        """Without X-Forwarded-Proto: https, Django redirects."""
        response = self.client.get(reverse("faq"))
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], "https://testserver/faq/")

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_forwarded_https_is_not_redirected(self):
        """The header nginx and the smoke test send stops a loop."""
        response = self.client.get(
            reverse("faq"), HTTP_X_FORWARDED_PROTO="https"
        )
        self.assertEqual(response.status_code, 200)

    def test_policy_is_report_only_by_default(self):
        """The policy is reported, not enforced, until it is proven."""
        response = self.client.get(reverse("home"))
        self.assertNotIn("Content-Security-Policy", response.headers)
        policy = response.headers["Content-Security-Policy-Report-Only"]
        self.assertIn("default-src 'self'", policy)
        self.assertIn("https://www.googletagmanager.com", policy)
        self.assertIn("font-src 'self'", policy)
        self.assertNotIn("fonts.g", policy)
        self.assertIn(
            "https://{}".format(settings.AWS_S3_CUSTOM_DOMAIN), policy
        )
        self.assertIn("frame-ancestors 'none'", policy)

    @override_settings(CSP_REPORT_ONLY=False)
    def test_policy_is_enforced_when_report_only_is_off(self):
        """CSP_REPORT_ONLY=False sends the enforcing header instead."""
        response = self.client.get(reverse("home"))
        self.assertIn("Content-Security-Policy", response.headers)
        self.assertNotIn(
            "Content-Security-Policy-Report-Only", response.headers
        )

    def test_permissions_policy_turns_off_devices(self):
        """Camera, microphone and geolocation are off."""
        response = self.client.get(reverse("home"))
        policy = response.headers["Permissions-Policy"]
        for feature in ("camera=()", "microphone=()", "geolocation=()"):
            self.assertIn(feature, policy)

    def test_csrf_and_session_cookies_are_secure(self):
        """Both cookies carry the Secure flag when DEBUG is false."""
        response = self.client.get(reverse("login"))
        self.assertTrue(response.cookies["csrftoken"]["secure"])
        User.objects.create_user("ada", password="a-long-password-1")
        response = self.client.post(
            reverse("login"),
            {"username": "ada", "password": "a-long-password-1"},
        )
        self.assertTrue(response.cookies["sessionid"]["secure"])


class ViewPolicyTests(SimpleTestCase):
    """A view's own CSP header replaces the site-wide one in both modes."""

    def run_middleware(self, header):
        """
        Pass a response that sets one CSP header through the middleware.

        Args:
            header (str): The CSP header name the view sets.

        Returns:
            HttpResponse: The response after the middleware.
        """
        def view(request):
            response = HttpResponse()
            response.headers[header] = "default-src 'none'"
            return response
        middleware = SecurityHeadersMiddleware(view)
        return middleware(RequestFactory().get("/"))

    def test_view_policy_is_kept_in_either_mode(self):
        """No second, site-wide policy is added beside the view's own."""
        names = (
            "Content-Security-Policy",
            "Content-Security-Policy-Report-Only",
        )
        for report_only in (True, False):
            for header in names:
                with self.subTest(report_only=report_only, header=header):
                    with override_settings(CSP_REPORT_ONLY=report_only):
                        response = self.run_middleware(header)
                    for other in names:
                        if other != header:
                            self.assertNotIn(other, response.headers)
                    self.assertEqual(
                        response.headers[header], "default-src 'none'"
                    )


class SettingsParsingTests(SimpleTestCase):
    """Cover how craftr.settings reads the security variables."""

    @classmethod
    def tearDownClass(cls):
        """Reload the settings module with the real environment."""
        importlib.reload(craftr.settings)
        super().tearDownClass()

    def test_production_defaults(self):
        """With DEBUG unset: redirect, secure cookies, 1 h HSTS, report."""
        module = load_settings()
        self.assertTrue(module.SECURE_SSL_REDIRECT)
        self.assertTrue(module.SESSION_COOKIE_SECURE)
        self.assertTrue(module.CSRF_COOKIE_SECURE)
        self.assertEqual(module.SECURE_HSTS_SECONDS, 3600)
        self.assertTrue(module.CSP_REPORT_ONLY)

    def test_debug_turns_the_https_settings_off(self):
        """A local runserver works over plain http."""
        module = load_settings(DEBUG="True")
        self.assertFalse(module.SECURE_SSL_REDIRECT)
        self.assertFalse(module.SESSION_COOKIE_SECURE)
        self.assertEqual(module.SECURE_HSTS_SECONDS, 0)

    def test_hsts_age_from_the_environment(self):
        """A set value wins; an empty one falls back to one hour."""
        self.assertEqual(
            load_settings(SECURE_HSTS_SECONDS="31536000").SECURE_HSTS_SECONDS,
            31536000,
        )
        self.assertEqual(
            load_settings(SECURE_HSTS_SECONDS=" ").SECURE_HSTS_SECONDS, 3600
        )

    def test_bad_hsts_age_names_the_variable(self):
        """A value that is not a whole number stops start-up clearly."""
        with self.assertRaisesMessage(
            ImproperlyConfigured, "SECURE_HSTS_SECONDS"
        ):
            load_settings(SECURE_HSTS_SECONDS="1y")

    def test_report_only_switch(self):
        """Only false, 0 or no enforce; anything else stays report-only."""
        for value in ("False", "false", "0", "NO"):
            with self.subTest(value=value):
                self.assertFalse(
                    load_settings(CSP_REPORT_ONLY=value).CSP_REPORT_ONLY
                )
        for value in ("True", "true", "1", "flase"):
            with self.subTest(value=value):
                self.assertTrue(
                    load_settings(CSP_REPORT_ONLY=value).CSP_REPORT_ONLY
                )
