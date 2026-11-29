"""
Sitemaps for the craftr project.

Two sitemaps are published at /sitemap.xml: one for the fixed public pages
and one for each class details page.

Attributes:
    sitemaps (dict): Mapping of section names to sitemap classes, passed to
        django.contrib.sitemaps.views.sitemap in craftr/urls.py.
"""

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from details.models import EventClass


class StaticViewSitemap(Sitemap):
    """List the fixed public pages, resolved from their URL names."""

    # Production sits behind a TLS-terminating proxy, so say https outright.
    protocol = "https"
    priority = 0.7
    changefreq = "monthly"

    def items(self):
        """
        Return the URL names of the public pages.

        Returns:
            list: Names that reverse() can resolve without arguments.
        """
        return [
            "home", "diary", "faq", "contact", "privacy", "register",
            "login",
        ]

    def location(self, item):
        """
        Return the path for a URL name.

        Args:
            item (str): A URL name from items().

        Returns:
            str: The reversed path.
        """
        return reverse(item)


class EventClassSitemap(Sitemap):
    """List the details page of every class."""

    protocol = "https"
    priority = 0.6
    changefreq = "weekly"

    def items(self):
        """
        Return every class in a stable order.

        Returns:
            QuerySet: All EventClass rows, ordered by primary key.
        """
        return EventClass.objects.order_by("pk")

    def location(self, item):
        """
        Return the details path for a class.

        Args:
            item (EventClass): A class from items().

        Returns:
            str: The reversed path of the details page.
        """
        return reverse("details", args=[item.pk])


sitemaps = {
    "pages": StaticViewSitemap,
    "classes": EventClassSitemap,
}
