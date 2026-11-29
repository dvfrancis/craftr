"""
Search and social metadata helpers shared by the views.

Holds the JSON-LD serialiser, the description truncator and the builders for
the three structured-data documents the site publishes: the main ``Event``
on the home page, one ``Event`` per class, and the ``FAQPage``.

Attributes:
    SITE_NAME (str): The event name used in titles and structured data.
    HOME_DESCRIPTION (str): The home page copy, used for its meta description
        and its ``Event`` description so the two cannot drift apart.
    EVENT_START (str): First day of the event, ISO 8601. Used only when no
        EventDay rows exist.
    EVENT_END (str): Last day of the event, ISO 8601. Used only when no
        EventDay rows exist.
    DEFAULT_SOCIAL_IMAGE (str): Static path of the image used when a page
        has no image of its own.
    DESCRIPTION_LIMIT (int): Longest meta description, in characters.
"""

import datetime
import json
import re
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Max, Min
from django.urls import reverse
from django.utils.safestring import mark_safe

from diary.models import EventDay

SITE_NAME = "Craftr 2025"
HOME_DESCRIPTION = (
    "Welcome to Craftr 2025, the ultimate digital crafting event. Explore "
    "Cricut, Silhouette, 3D printing, laser cutting, embroidery, and more!"
)
EVENT_START = "2025-04-21"
EVENT_END = "2025-04-23"
DEFAULT_SOCIAL_IMAGE = "craftr/images/workshop-cricut-machine-basics.webp"
DESCRIPTION_LIMIT = 155

_WORD_ENDS = frozenset(" .,;:!?)")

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

    Whitespace is collapsed first. Markup is not stripped: every source is
    plain text that the pages print escaped, so anything in angle brackets
    is visible to the visitor and belongs in the description too. Longer
    text is cut on a word boundary and ends in an ellipsis, which counts
    towards the limit.

    Args:
        text (str): The plain source text.
        limit (int): The maximum length of the result.

    Returns:
        str: The plain-text description.
    """
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= limit:
        return clean
    cut = clean[:limit - 1]
    # A cut that lands before a space or a sentence mark already ends on a
    # whole word: "vinyl." cut before the stop keeps "vinyl". An apostrophe
    # or hyphen does not, or "can't" would be published as "can…".
    if clean[limit - 1] not in _WORD_ENDS and " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-.!?(") + "…"


def absolute_url(path):
    """
    Build an absolute URL for a path on this site.

    The origin is ``settings.SITE_URL``, not the request's Host header, so
    every allowed host names the same canonical address. ``urljoin``
    leaves an absolute URL, such as a CloudFront media URL, unchanged, gives
    a protocol-relative URL the site's scheme, and resolves a path without a
    leading slash against the site root.

    Args:
        path (str): A path, or an absolute or protocol-relative URL.

    Returns:
        str: The absolute URL.
    """
    return urljoin(settings.SITE_URL + "/", path)


def default_image_url():
    """
    Return the absolute URL of the site's default social image.

    Returns:
        str: The absolute URL, resolved through the static files storage.
    """
    return absolute_url(staticfiles_storage.url(DEFAULT_SOCIAL_IMAGE))


def site_context(request):
    """
    Give every template the site origin and the default social image.

    base.html builds its canonical and Open Graph URLs from these, so the
    tags and the JSON-LD share one origin and one default image.

    Args:
        request: The HTTP request object. Unused.

    Returns:
        dict: ``site_url`` and ``default_og_image``.
    """
    return {
        "site_url": settings.SITE_URL,
        "default_og_image": default_image_url(),
    }


def _organizer():
    """
    Build the ``Organization`` node shared by the event documents.

    Returns:
        dict: The schema.org node.
    """
    return {
        "@type": "Organization",
        "name": "Craftr",
        "url": absolute_url(reverse("home")),
    }


def home_event():
    """
    Build the ``Event`` describing the whole of Craftr 2025.

    Returns:
        dict: The schema.org document.
    """
    home = absolute_url(reverse("home"))
    # The diary is the source of truth for the dates, so the structured data
    # follows an edit to an EventDay instead of drifting from it.
    span = EventDay.objects.aggregate(
        start=Min("day_date"), end=Max("day_date")
    )
    return {
        "@context": "https://schema.org",
        "@type": "Event",
        "name": SITE_NAME,
        "description": HOME_DESCRIPTION,
        "startDate": span["start"] or EVENT_START,
        "endDate": span["end"] or EVENT_END,
        "eventAttendanceMode": ONLINE_MODE,
        "eventStatus": SCHEDULED,
        "location": {"@type": "VirtualLocation", "url": home},
        "image": [default_image_url()],
        "organizer": _organizer(),
    }


def london_iso(day, time):
    """
    Combine a date and a time into ISO 8601 in Europe/London.

    ``EventClass`` times are naive ``TimeField`` values that admins enter as
    the wall-clock time of the event in the UK, as the diary prints them.
    ``settings.TIME_ZONE`` is UTC only because aware datetimes are stored
    that way; it says nothing about these times.

    Args:
        day (datetime.date): The calendar date.
        time (datetime.time): The wall-clock time.

    Returns:
        str: For example ``2025-04-21T09:00:00+01:00``; the offset follows
        daylight saving for the date rather than being fixed.
    """
    zone = ZoneInfo("Europe/London")
    return datetime.datetime.combine(day, time, tzinfo=zone).isoformat()


def class_image_url(event_class):
    """
    Return the absolute URL of a class's image, or its placeholder.

    The guard is needed because ``ImageField.url`` raises ``ValueError``
    when the field is empty.

    Args:
        event_class (EventClass): The class to describe.

    Returns:
        str: The absolute URL.
    """
    if event_class.class_image:
        return absolute_url(event_class.class_image.url)
    # The same placeholder the class page shows, so a shared link matches.
    return absolute_url(settings.DEFAULT_CLASS_IMAGE_URL)


def class_event(event_class, description):
    """
    Build the ``Event`` for one class.

    Args:
        event_class (EventClass): The class to describe.
        description (str): The already-truncated plain-text description.

    Returns:
        dict: The schema.org document.
    """
    day = event_class.event_day.day_date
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
            "url": absolute_url(reverse("details", args=[event_class.id])),
        },
        "image": [class_image_url(event_class)],
        "performer": {"@type": "Person", "name": event_class.instructor},
        "organizer": _organizer(),
        "superEvent": {
            "@type": "Event",
            "name": SITE_NAME,
            "url": absolute_url(reverse("home")),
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
