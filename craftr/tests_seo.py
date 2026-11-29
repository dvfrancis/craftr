"""Tests for the canonical, social and structured-data markup."""

import datetime
import json
import re

from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from craftr import seo
from details.models import Enrolment, EventClass
from diary.models import EventDay
from faq.views import FAQ_ITEMS

LD_PATTERN = re.compile(
    r'<script type="application/ld\+json">(.*?)</script>', re.S
)


def ld_documents(response):
    """
    Parse every JSON-LD block in a response.

    Args:
        response: The test client response.

    Returns:
        list: One parsed document per block.
    """
    html = response.content.decode()
    return [json.loads(raw) for raw in LD_PATTERN.findall(html)]


class JsonLdTests(SimpleTestCase):
    """Cover the serialiser and the description truncator."""

    def test_script_breaking_characters_are_escaped(self):
        """A closing script tag in a value cannot end the block early."""
        text = seo.json_ld({"a": "</script><b>&"})
        self.assertNotIn("<", text)
        self.assertNotIn(">", text)
        self.assertNotIn("&", text)
        self.assertEqual(json.loads(text), {"a": "</script><b>&"})

    def test_dates_serialise(self):
        """DjangoJSONEncoder handles dates."""
        text = seo.json_ld({"d": datetime.date(2025, 4, 21)})
        self.assertEqual(json.loads(text), {"d": "2025-04-21"})

    def test_short_text_only_has_whitespace_collapsed(self):
        """Angle-bracketed text is visible on the page, so it is kept."""
        self.assertEqual(
            seo.truncate_description("Bring a <your initials>\n  stencil"),
            "Bring a <your initials> stencil",
        )

    def test_long_text_is_cut_on_a_word_within_the_limit(self):
        """The result is at most 155 characters and ends on a whole word."""
        words = "crafting " * 40
        result = seo.truncate_description(words)
        self.assertLessEqual(len(result), 155)
        self.assertTrue(result.endswith("crafting…"))

    def test_cut_before_punctuation_keeps_the_last_word(self):
        """A full stop at the cut point is a word boundary."""
        # "vinyl" ends at index 153 and the full stop sits at index 154.
        text = "a" * 148 + " vinyl. more words follow here"
        self.assertEqual(
            seo.truncate_description(text), "a" * 148 + " vinyl…"
        )

    def test_cut_before_an_apostrophe_drops_the_partial_word(self):
        """A cut inside "can't" never leaves "can"."""
        # The apostrophe sits at index 154.
        text = "a" * 150 + " can't stop now"
        self.assertEqual(seo.truncate_description(text), "a" * 150 + "…")

    def test_text_of_exactly_the_limit_is_kept(self):
        """Nothing is cut when the text already fits."""
        self.assertEqual(seo.truncate_description("a" * 155), "a" * 155)

    def test_london_offset_follows_daylight_saving(self):
        """April is +01:00 and January is +00:00."""
        time = datetime.time(9, 30)
        self.assertEqual(
            seo.london_iso(datetime.date(2025, 4, 21), time),
            "2025-04-21T09:30:00+01:00",
        )
        self.assertEqual(
            seo.london_iso(datetime.date(2025, 1, 21), time),
            "2025-01-21T09:30:00+00:00",
        )


@override_settings(SITE_URL="https://craftr.example")
class SeoPageTests(TestCase):
    """Cover the head markup on the home, class and FAQ pages."""

    @classmethod
    def setUpTestData(cls):
        """Create an event day with one class with a long description."""
        day = EventDay.objects.create(
            day_date=datetime.date(2025, 4, 21),
            day_title="Day one",
            day_description="Opening day",
        )
        cls.event_class = EventClass.objects.create(
            event_day=day,
            start_time="09:00",
            end_time="10:30",
            class_title="Vinyl basics",
            class_description="Learn to cut vinyl. " * 20,
            difficulty="Beginner",
            instructor="Ada Lovelace",
            instructor_bio="Bio",
        )
        cls.class_url = reverse("details", args=[cls.event_class.id])

    def test_canonical_has_no_query_string(self):
        """The canonical is the host plus path, whatever the query."""
        response = self.client.get(reverse("faq") + "?utm=x")
        self.assertContains(
            response,
            '<link rel="canonical" href="https://craftr.example/faq/">',
        )

    def test_canonical_ignores_the_host_header(self):
        """An alias host still names the configured site as canonical."""
        with self.settings(ALLOWED_HOSTS=["alias.example"]):
            response = self.client.get(
                reverse("faq"), HTTP_HOST="alias.example"
            )
        self.assertContains(
            response,
            '<link rel="canonical" href="https://craftr.example/faq/">',
        )
        self.assertNotContains(response, "alias.example")

    def test_title_with_apostrophe_and_ampersand_is_escaped_once(self):
        """Captured blocks are not escaped a second time."""
        self.event_class.class_title = "Beginner's Cut & Press"
        self.event_class.save()
        html = self.client.get(self.class_url).content.decode()
        self.assertIn(
            "<title>Beginner&#x27;s Cut &amp; Press | Craftr 2025</title>",
            html,
        )
        self.assertIn(
            'og:title" content="Beginner&#x27;s Cut &amp; Press', html
        )
        self.assertNotIn("&amp;#x27;", html)
        self.assertNotIn("&amp;amp;", html)

    @override_settings(MEDIA_URL="https://media.example/craftr/")
    def test_class_with_an_image_shares_that_image(self):
        """og:image and the Event image both use the class's own image."""
        self.event_class.class_image.name = "classes/laser.webp"
        self.event_class.save()
        response = self.client.get(self.class_url)
        url = "https://media.example/craftr/classes/laser.webp"
        self.assertContains(
            response, '<meta property="og:image" content="{}">'.format(url)
        )
        (doc,) = ld_documents(response)
        self.assertEqual(doc["image"], [url])

    def test_anonymous_post_redirects_to_login(self):
        """A logged-out enrol is sent to log in, not to the 500 page."""
        response = self.client.post(self.class_url, {"action": "enrol"})
        self.assertRedirects(
            response,
            "{}?next={}".format(reverse("login"), self.class_url),
            fetch_redirect_response=False,
        )
        self.assertFalse(Enrolment.objects.exists())

    def test_zero_padded_class_url_declares_the_normal_canonical(self):
        """/details/05/ and /details/5/ name one canonical address."""
        padded = "/details/0{}/".format(self.event_class.id)
        response = self.client.get(padded)
        self.assertContains(
            response,
            '<link rel="canonical" href="https://craftr.example{}">'.format(
                self.class_url
            ),
        )

    def test_home_event_dates_follow_the_diary(self):
        """The Event spans the first to the last EventDay."""
        EventDay.objects.create(
            day_date=datetime.date(2025, 4, 24),
            day_title="Extra day",
            day_description="Added later",
        )
        (doc,) = ld_documents(self.client.get(reverse("home")))
        self.assertEqual(doc["startDate"], "2025-04-21")
        self.assertEqual(doc["endDate"], "2025-04-24")

    def test_robots_and_sitemap_use_the_site_url(self):
        """An alias host never appears in robots.txt or the sitemap."""
        with self.settings(ALLOWED_HOSTS=["alias.example"]):
            robots = self.client.get("/robots.txt", HTTP_HOST="alias.example")
            sitemap = self.client.get(
                "/sitemap.xml", HTTP_HOST="alias.example"
            )
        self.assertContains(
            robots, "Sitemap: https://craftr.example/sitemap.xml"
        )
        self.assertContains(
            sitemap,
            "<loc>https://craftr.example{}</loc>".format(self.class_url),
        )
        self.assertNotContains(sitemap, "alias.example")

    def test_canonical_on_a_class_page(self):
        """A class page declares its own address."""
        response = self.client.get(self.class_url)
        self.assertContains(
            response,
            '<link rel="canonical" href="https://craftr.example{}">'.format(
                self.class_url
            ),
        )

    def test_404_has_no_canonical_or_social_tags(self):
        """The error page stays noindex and declares nothing else."""
        response = self.client.get("/no-such-page/")
        self.assertContains(response, "noindex", status_code=404)
        self.assertNotContains(response, "canonical", status_code=404)
        self.assertNotContains(response, "og:", status_code=404)

    def test_open_graph_and_twitter_tags(self):
        """Open Graph copy matches the title and description."""
        response = self.client.get(self.class_url)
        html = response.content.decode()
        for fragment in (
            '<meta property="og:type" content="website">',
            '<meta property="og:site_name" content="Craftr">',
            '<meta property="og:locale" content="en_GB">',
            '<meta property="og:title" content="Vinyl basics | Craftr 2025">',
            '<meta name="twitter:card" content="summary_large_image">',
            '<meta property="og:url" content="https://craftr.example'
            '{}">'.format(self.class_url),
        ):
            self.assertIn(fragment, html)
        description = response.context["meta_description"]
        self.assertIn(
            'og:description" content="{}"'.format(description), html
        )
        # A class with no image shares the placeholder its page shows.
        self.assertIn(
            'og:image" content="https://craftr.example{}"'.format(
                settings.DEFAULT_CLASS_IMAGE_URL
            ),
            html,
        )

    def test_home_event_document(self):
        """The home page carries the main Event."""
        (doc,) = ld_documents(self.client.get(reverse("home")))
        self.assertEqual(doc["@type"], "Event")
        self.assertEqual(doc["name"], "Craftr 2025")
        self.assertEqual(doc["startDate"], "2025-04-21")
        self.assertEqual(doc["endDate"], "2025-04-21")
        self.assertEqual(doc["location"]["@type"], "VirtualLocation")
        self.assertEqual(doc["organizer"]["name"], "Craftr")

    def test_class_title_heading_and_description(self):
        """The class title is the title and the only h1; description fits."""
        response = self.client.get(self.class_url)
        html = response.content.decode()
        self.assertContains(
            response, "<title>Vinyl basics | Craftr 2025</title>"
        )
        self.assertEqual(html.count("<h1"), 1)
        self.assertRegex(html, r"<h1[^>]*>Vinyl basics</h1>")
        self.assertNotContains(response, "Class Details")
        self.assertLessEqual(len(response.context["meta_description"]), 155)

    def test_class_event_document(self):
        """The class page carries an Event with London-offset times."""
        (doc,) = ld_documents(self.client.get(self.class_url))
        self.assertEqual(doc["@type"], "Event")
        self.assertEqual(doc["name"], "Vinyl basics")
        self.assertEqual(doc["startDate"], "2025-04-21T09:00:00+01:00")
        self.assertEqual(doc["endDate"], "2025-04-21T10:30:00+01:00")
        self.assertEqual(doc["performer"]["name"], "Ada Lovelace")
        self.assertEqual(doc["superEvent"]["name"], "Craftr 2025")
        self.assertLessEqual(len(doc["description"]), 155)

    def test_faq_document_matches_the_visible_list(self):
        """Every question and answer is in both the markup and the data."""
        response = self.client.get(reverse("faq"))
        (doc,) = ld_documents(response)
        self.assertEqual(doc["@type"], "FAQPage")
        self.assertEqual(len(doc["mainEntity"]), len(FAQ_ITEMS))
        for entry, (question, answer) in zip(doc["mainEntity"], FAQ_ITEMS):
            self.assertEqual(entry["name"], question)
            self.assertEqual(entry["acceptedAnswer"]["text"], answer)
            self.assertContains(response, question)
