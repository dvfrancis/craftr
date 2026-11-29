"""
Sitemaps for the craftr project.

Two sitemaps are published at /sitemap.xml: one for the fixed public pages
and one for each class details page.

Attributes:
    sitemaps (dict): Mapping of section names to sitemap classes, passed to
        django.contrib.sitemaps.views.sitemap in craftr/urls.py.
"""

from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from details.models import EventClass


class SiteUrlSitemap(Sitemap):
    """
    Build every sitemap URL from ``settings.SITE_URL``.

    ``django.contrib.sites`` is not installed, so Django would otherwise take
    the domain from the request's Host header. The canonical tags use
    SITE_URL, and the sitemap must list the same addresses they declare.
    """

    def get_domain(self, site=None):
        """
        Return the host part of SITE_URL.

        Args:
            site: Ignored; the configured origin always wins.

        Returns:
            str: The domain, for example ``craftr.dominicfrancis.co.uk``.
        """
        return urlsplit(settings.SITE_URL).netloc

    def get_protocol(self, protocol=None):
        """
        Return the scheme part of SITE_URL.

        Args:
            protocol: Ignored; the configured origin always wins.

        Returns:
            str: The scheme, for example ``https``.
        """
        return urlsplit(settings.SITE_URL).scheme


class StaticViewSitemap(SiteUrlSitemap):
    """List the fixed public pages, resolved from their URL names."""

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


class EventClassSitemap(SiteUrlSitemap):
    """List the details page of every class."""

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
