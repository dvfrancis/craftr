from django.shortcuts import render

from craftr import seo


def home_page(request):
    """
    Render the home page.

    This view renders the home page template for the application.

    Args:
        request: The HTTP request object.

    Returns:
        HttpResponse: The rendered home page, with the event's structured
        data.
    """
    return render(
        request,
        'home/index.html',
        {
            'meta_description': seo.HOME_DESCRIPTION,
            'json_ld': seo.json_ld(seo.home_event(request)),
        },
    )


def privacy(request):
    """
    Render the privacy policy page.

    The policy covers the data collected, cookies, analytics and rights.

    Args:
        request: The HTTP request object.

    Returns:
        HttpResponse: The rendered privacy policy page.
    """
    return render(request, 'home/privacy.html')
