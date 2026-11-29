"""Tests for project-level routes: sitemap, robots.txt and error pages."""

import datetime

from django.conf import settings
from django.test import RequestFactory, TestCase
from django.urls import reverse

from craftr.views import custom_500
from details.models import EventClass
from diary.models import EventDay


class SitemapTests(TestCase):
    """Cover /sitemap.xml."""

    @classmethod
    def setUpTestData(cls):
        """Create one event day with one class."""
        day = EventDay.objects.create(
            day_date=datetime.date(2025, 4, 21),
            day_title="Day one",
            day_description="Opening day",
        )
        cls.event_class = EventClass.objects.create(
            event_day=day,
            start_time="09:00",
            end_time="10:00",
            class_title="Vinyl basics",
            class_description="Description",
            difficulty="Beginner",
            instructor="Ada",
            instructor_bio="Bio",
        )

    def test_lists_static_pages_and_class_details(self):
        """The sitemap returns 200 and names home and the class page."""
        response = self.client.get("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        site = settings.SITE_URL
        self.assertIn(f"{site}/</loc>", content)
        details = reverse("details", args=[self.event_class.pk])
        self.assertIn(f"{site}{details}</loc>", content)
        for name in ("diary", "faq", "contact", "privacy", "register",
                     "login"):
            self.assertIn(f"{site}{reverse(name)}</loc>", content)

    def test_excludes_private_areas(self):
        """The account and admin areas are not advertised."""
        content = self.client.get("/sitemap.xml").content.decode()
        self.assertNotIn("/account/", content)
        self.assertNotIn("/admin/", content)


class RobotsTests(TestCase):
    """Cover /robots.txt."""

    def test_robots_is_plain_text_with_sitemap(self):
        """robots.txt is text/plain and links the absolute sitemap URL."""
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/plain"))
        content = response.content.decode()
        self.assertIn("Disallow: /admin/", content)
        self.assertIn("Disallow: /account/", content)
        self.assertIn(f"Sitemap: {settings.SITE_URL}/sitemap.xml", content)


class ErrorPageTests(TestCase):
    """Cover the custom 404 and 500 pages."""

    def test_404_uses_the_new_template(self):
        """An unknown URL renders 404.html with the sticker markup."""
        response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertContains(
            response, "That Page Seems To be Missing", status_code=404
        )
        self.assertContains(response, "error-sticker", status_code=404)

    def test_500_renders_standalone(self):
        """The 500 handler renders its page without the base template."""
        response = custom_500(RequestFactory().get("/"))
        self.assertEqual(response.status_code, 500)
        content = response.content.decode()
        self.assertIn("Something Went Wrong On Our End", content)
        self.assertIn("error-sticker", content)
        self.assertNotIn("consent-banner", content)
