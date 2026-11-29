"""Tests for the security headers and cookie flags from issue #145."""

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse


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
        self.assertIn("https://fonts.gstatic.com", policy)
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
        self.assertTrue(settings.SESSION_COOKIE_SECURE)
