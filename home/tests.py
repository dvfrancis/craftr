"""Tests for the landing page."""

import re

from django.test import TestCase
from django.urls import reverse


class HomePageTests(TestCase):
    """Cover home.home_page, which holds no models and renders one template."""

    def test_page_renders(self):
        """The landing page is public and returns 200."""
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "home/index.html")

    def test_images_are_served_from_the_repository(self):
        """
        The landing page images are static files, not uploaded media.

        All fifteen decorative images moved into the repository in issue
        #112 so that S3 holds only genuinely uploaded content. A Cloudinary
        URL reappearing here would mean that had been undone.
        """
        content = self.client.get(reverse("home")).content.decode()
        self.assertIn("/static/craftr/images/", content)
        self.assertNotIn("res.cloudinary.com", content)

    def test_links_to_the_diary(self):
        """The page's main call to action points at the class list."""
        response = self.client.get(reverse("home"))
        self.assertContains(response, reverse("diary"))

    def test_cards_have_no_label_overriding_their_heading(self):
        """
        Featured class links are named by their visible heading (#141).

        The generic "View first featured class" labels did not contain the
        heading text, which fails WCAG 2.5.3, and the card images repeated
        the heading as alt text, which axe reports as redundant.
        """
        content = self.client.get(reverse("home")).content.decode()
        self.assertNotIn("featured class", content)
        self.assertNotIn('alt="Cricut Machine basics"', content)

    def test_featured_card_images_are_decorative(self):
        """Every image inside a featured card link has an empty alt."""
        content = self.client.get(reverse("home")).content.decode()
        cards = re.findall(
            r'<a class="die [^"]*"[^>]*>(.*?)</a>', content, re.S)
        self.assertEqual(len(cards), 6)
        for card in cards:
            images = re.findall(r"<img\b[^>]*>", card)
            self.assertTrue(images)
            for image in images:
                self.assertIn('alt=""', image)


class FoundationTests(TestCase):
    """Cover the shared shell: privacy URL, consent banner, analytics gate."""

    def test_privacy_page_renders(self):
        """The privacy policy URL resolves and returns 200."""
        response = self.client.get(reverse("privacy"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Privacy policy")

    def test_analytics_not_loaded_before_consent(self):
        """
        Google Analytics is absent from the served HTML.

        base.js injects it only after the visitor has granted consent, so
        the string must never appear in the page source.
        """
        content = self.client.get(reverse("home")).content.decode()
        self.assertNotIn("googletagmanager.com", content)

    def test_base_renders_consent_banner(self):
        """Every page carries the consent banner and its two buttons."""
        content = self.client.get(reverse("home")).content.decode()
        self.assertIn('id="consent-banner"', content)
        self.assertIn("Accept analytics", content)
        self.assertIn('data-consent="denied"', content)
        self.assertIn("Cookie settings", content)


class PrivacyPolicyTests(TestCase):
    """Cover the content of the privacy policy page."""

    def test_mentions_analytics_and_every_cookie(self):
        """The policy names Google Analytics and each cookie we set."""
        content = self.client.get(reverse("privacy")).content.decode()
        self.assertIn("Google Analytics", content)
        for name in ("craftr_consent", "_ga", "_ga_&lt;container-id&gt;",
                     "sessionid", "csrftoken"):
            self.assertIn(name, content)

    def test_states_date_rights_and_regulator(self):
        """The page carries its date, the ICO and the cookie reopener."""
        content = self.client.get(reverse("privacy")).content.decode()
        self.assertIn("29 November 2026", content)
        self.assertIn("ico.org.uk", content)
        self.assertIn("data-consent-open", content)

    def test_cookie_landmarks_have_distinct_names(self):
        """
        The banner is "Cookie consent"; the policy section stays "Cookies".

        Both are labelled regions, so two named "Cookies" fail axe's
        landmark-unique rule (#141).
        """
        content = self.client.get(reverse("privacy")).content.decode()
        section = re.search(r'<section[^>]*\bid="cookies"[^>]*>', content)
        banner = re.search(r'<[a-z]+[^>]*\bid="consent-banner"[^>]*>',
                           content)
        self.assertIsNotNone(section)
        self.assertIsNotNone(banner)
        self.assertIn('aria-labelledby="cookies-title"', section.group(0))
        self.assertIn('aria-label="Cookie consent"', banner.group(0))
        self.assertNotIn('aria-labelledby="consent-title"', content)
