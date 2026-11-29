from django.shortcuts import render


def home_page(request):
    """
    Render the home page.

    This view renders the home page template for the application.

    Args:
        request: The HTTP request object.

    Returns:
        HttpResponse: The rendered home page.
    """
    return render(request, 'home/index.html')


def privacy(request):
    """
    Render the privacy policy page.

    This is a placeholder page; the full policy is written separately.

    Args:
        request: The HTTP request object.

    Returns:
        HttpResponse: The rendered privacy policy page.
    """
    return render(request, 'home/privacy.html')
