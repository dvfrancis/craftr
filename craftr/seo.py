"""
Search and social metadata helpers shared by the views.

Holds the JSON-LD serialiser, the description truncator and the builders for
the three structured-data documents the site publishes: the main ``Event``
on the home page, one ``Event`` per class, and the ``FAQPage``.

Attributes:
    SITE_NAME (str): The event name used in titles and structured data.
    HOME_DESCRIPTION (str): The home page copy, used for its meta description
        and its ``Event`` description so the two cannot drift apart.
    EVENT_START (str): First day of the event, ISO 8601.
    EVENT_END (str): Last day of the event, ISO 8601.
    DEFAULT_SOCIAL_IMAGE (str): Static path of the image used when a page
        has no image of its own.
    DESCRIPTION_LIMIT (int): Longest meta description, in characters.
"""

import datetime
import json
import re
from zoneinfo import ZoneInfo

from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.serializers.json import DjangoJSONEncoder
from django.urls import reverse
from django.utils.html import strip_tags
from django.utils.safestring import mark_safe

SITE_NAME = "Craftr 2025"
HOME_DESCRIPTION = (
    "Welcome to Craftr 2025, the ultimate digital crafting event. Explore "
    "Cricut, Silhouette, 3D printing, laser cutting, embroidery, and more!"
)
EVENT_START = "2025-04-21"
EVENT_END = "2025-04-23"
DEFAULT_SOCIAL_IMAGE = "craftr/images/workshop-cricut-machine-basics.webp"
DESCRIPTION_LIMIT = 155

ONLINE_MODE = "https://schema.org/OnlineEventAttendanceMode"
SCHEDULED = "https://schema.org/EventScheduled"

# The same escapes Django's json_script applies. A JSON-LD block is a script
# element, so a literal "</script>" inside a string would end it early; the
# unicode escapes are identical JSON to a parser but inert to the HTML one.
_SCRIPT_ESCAPES = {
    ord(">"): "\\u003E",
    ord("<"): "\\u003C",
    ord("&"): "\\u0026",
}


def json_ld(data):
    """
    Serialise structured data for an ``application/ld+json`` script element.

    Django's ``json_script`` always emits ``application/json``, which search
    engines ignore, so this reuses its escaping and leaves the wrapper to the
    template.

    Args:
        data (dict): The JSON-serialisable structured data.

    Returns:
        SafeString: The JSON text, safe to place inside the script element.
    """
    text = json.dumps(data, cls=DjangoJSONEncoder)
    return mark_safe(text.translate(_SCRIPT_ESCAPES))


def truncate_description(text, limit=DESCRIPTION_LIMIT):
    """
    Reduce text to a meta description no longer than ``limit`` characters.

    Markup is stripped and whitespace collapsed first. Longer text is cut on
    a word boundary and ends in an ellipsis, which counts towards the limit.

    Args:
        text (str): The source text, possibly containing HTML.
        limit (int): The maximum length of the result.

    Returns:
        str: The plain-text description.
    """
    clean = re.sub(r"\s+", " ", strip_tags(text)).strip()
    if len(clean) <= limit:
        return clean
    cut = clean[:limit - 1]
    # A cut that lands exactly before a space already ends on a whole word.
    if clean[limit - 1] != " " and " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-") + "…"


def absolute_url(request, path):
    """
    Build an absolute https URL for a path on this site.

    https is stated outright, as in craftr/sitemaps.py: production sits
    behind a TLS-terminating proxy, so ``request.scheme`` would say http.

    Args:
        request: The HTTP request object, for the host.
        path (str): A path beginning with a slash.

    Returns:
        str: The absolute URL.
    """
    return "https://{}{}".format(request.get_host(), path)


def default_image_url(request):
    """
    Return the absolute URL of the site's default social image.

    Args:
        request: The HTTP request object.

    Returns:
        str: The absolute URL, resolved through the static files storage.
    """
    return absolute_url(request, staticfiles_storage.url(DEFAULT_SOCIAL_IMAGE))


def _organizer(request):
    """Return the ``Organization`` node shared by the event documents."""
    return {
        "@type": "Organization",
        "name": "Craftr",
        "url": absolute_url(request, reverse("home")),
    }


def home_event(request):
    """
    Build the ``Event`` describing the whole of Craftr 2025.

    Args:
        request: The HTTP request object.

    Returns:
        dict: The schema.org document.
    """
    home = absolute_url(request, reverse("home"))
    return {
        "@context": "https://schema.org",
        "@type": "Event",
        "name": SITE_NAME,
        "description": HOME_DESCRIPTION,
        "startDate": EVENT_START,
        "endDate": EVENT_END,
        "eventAttendanceMode": ONLINE_MODE,
        "eventStatus": SCHEDULED,
        "location": {"@type": "VirtualLocation", "url": home},
        "image": [default_image_url(request)],
        "organizer": _organizer(request),
    }


def london_iso(day, time):
    """
    Combine a date and a time into ISO 8601 in Europe/London.

    Args:
        day (datetime.date): The calendar date.
        time (datetime.time): The wall-clock time.

    Returns:
        str: For example ``2025-04-21T09:00:00+01:00``; the offset follows
        daylight saving for the date rather than being fixed.
    """
    zone = ZoneInfo("Europe/London")
    return datetime.datetime.combine(day, time, tzinfo=zone).isoformat()


def class_event(request, event_class, description):
    """
    Build the ``Event`` for one class.

    Args:
        request: The HTTP request object.
        event_class (EventClass): The class to describe.
        description (str): The already-truncated plain-text description.

    Returns:
        dict: The schema.org document.
    """
    day = event_class.event_day.day_date
    if event_class.class_image:
        image = event_class.class_image.url
    else:
        image = default_image_url(request)
    return {
        "@context": "https://schema.org",
        "@type": "Event",
        "name": event_class.class_title,
        "description": description,
        "startDate": london_iso(day, event_class.start_time),
        "endDate": london_iso(day, event_class.end_time),
        "eventAttendanceMode": ONLINE_MODE,
        "eventStatus": SCHEDULED,
        "location": {
            "@type": "VirtualLocation",
            "url": absolute_url(
                request, reverse("details", args=[event_class.id])
            ),
        },
        "image": [image],
        "performer": {"@type": "Person", "name": event_class.instructor},
        "organizer": _organizer(request),
        "superEvent": {
            "@type": "Event",
            "name": SITE_NAME,
            "url": absolute_url(request, reverse("home")),
        },
    }


def faq_page(items):
    """
    Build the ``FAQPage`` document from the question and answer pairs.

    Args:
        items (list): ``(question, answer)`` tuples of plain text.

    Returns:
        dict: The schema.org document.
    """
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": question,
                "acceptedAnswer": {"@type": "Answer", "text": answer},
            }
            for question, answer in items
        ],
    }
