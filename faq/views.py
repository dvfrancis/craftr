"""Views for the FAQ page.

Attributes:
    FAQ_ITEMS (list): The ``(question, answer)`` pairs, in display order.
        Both the visible list and the ``FAQPage`` structured data are built
        from it, so the two cannot disagree.
"""

from django.shortcuts import render

from craftr import seo

# The dates in the first answer are typed by hand. Update them with the
# EventDay rows: the home page Event JSON-LD follows the diary, but this
# text and the FAQPage JSON-LD built from it do not.
FAQ_ITEMS = [
    (
        "What is Craftr?",
        (
            "Craftr is an annual digital crafting event held online over "
            "three days each April. It brings together crafters, artists, and "
            "makers to explore cutting-edge digital crafting techniques, "
            "including Cricut designs, laser cutting, embroidery "
            "digitisation, and 3D modelling."
        ),
    ),
    (
        "When does Craftr 2025 take place?",
        (
            "Craftr 2025 runs from 21st to 23rd April 2025, with a kick-off "
            "event on the first day and a closing event on the final day."
        ),
    ),
    (
        "Is Craftr an in-person or online event?",
        (
            "Craftr is a fully online event, allowing crafters worldwide to "
            "participate from the comfort of their own workspace."
        ),
    ),
    (
        "How do I register for Craftr?",
        (
            "To register, visit the Craftr website and create an account. "
            "Once registered, you can select and enrol in classes based on "
            "your interests."
        ),
    ),
    (
        "Do I need prior crafting experience to participate?",
        (
            "No - Craftr offers classes for all skill levels, including "
            "beginner, intermediate, and advanced sessions."
        ),
    ),
    (
        "Are sessions live or pre-recorded?",
        (
            "Sessions are live-streamed with interactive elements, allowing "
            "attendees to ask questions and receive guidance in real-time."
        ),
    ),
    (
        "Will I need special equipment to participate?",
        (
            "The class details list required equipment and materials."
        ),
    ),
    (
        "What software or tools do I need?",
        (
            "Most classes require digital crafting software, such as Adobe "
            "Illustrator, Canva, TinkerCAD, or AutoCAD. Some sessions use "
            "Cricut Design Space or embroidery digitisation programs."
        ),
    ),
    (
        "What devices can I use to attend?",
        (
            "You can join sessions using a desktop, laptop, tablet, or "
            "smartphone. A stable internet connection is recommended for "
            "smooth streaming."
        ),
    ),
    (
        "How do I choose a class?",
        (
            "Browse the Craftr schedule and pick sessions based on your "
            "crafting interests and skill level. Each class description "
            "includes difficulty level, instructor biography, and equipment / "
            "material requirements."
        ),
    ),
    (
        "Who are the instructors?",
        (
            "Craftr features expert instructors in digital crafting, "
            "including specialists in 3D printing, laser cutting, embroidery, "
            "fabric printing, paper crafting, and sticker design; you can "
            "read their full biographies on the event page."
        ),
    ),
    (
        "Can I take multiple classes?",
        (
            "Yes! You can enrol in multiple sessions, as long as they do not "
            "overlap in time."
        ),
    ),
    (
        "How much does it cost to attend Craftr?",
        (
            "Nothing - Craftr is completely free!"
        ),
    ),
    (
        "Do I need to install any plugins or extensions?",
        (
            "No additional plugins are required - sessions run on any "
            "standard web browser."
        ),
    ),
]


def faq_page(request):
    """
    Render the FAQ page.

    This view renders the FAQ page template for the application.

    Args:
        request: The HTTP request object.

    Returns:
        HttpResponse: The rendered FAQ page, with its questions and the
        matching ``FAQPage`` structured data.
    """
    return render(
        request,
        'faq/faq.html',
        {
            'faq_items': FAQ_ITEMS,
            'json_ld': seo.json_ld(seo.faq_page(FAQ_ITEMS)),
        },
    )
