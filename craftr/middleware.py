"""
Response headers that Django 5.2's SecurityMiddleware does not send.

Django 5.2 has no setting for a Content Security Policy or a Permissions
Policy, so this middleware adds both from settings (issue #145).
"""

from django.conf import settings


class SecurityHeadersMiddleware:
    """
    Add the Content Security Policy and the Permissions Policy to responses.

    A header that a view has already set is left alone, so one view can
    loosen or tighten its own policy without changing this middleware.

    Attributes:
        get_response: The next middleware or view in the chain.
    """

    def __init__(self, get_response):
        """
        Store the next handler in the chain.

        Args:
            get_response: The next middleware or view.
        """
        self.get_response = get_response

    def __call__(self, request):
        """
        Call the view, then add the policy headers to its response.

        Args:
            request: The HTTP request object.

        Returns:
            HttpResponse: The response with the policy headers added.
        """
        response = self.get_response(request)
        if settings.CSP_REPORT_ONLY:
            name = "Content-Security-Policy-Report-Only"
        else:
            name = "Content-Security-Policy"
        response.headers.setdefault(name, settings.CONTENT_SECURITY_POLICY)
        response.headers.setdefault(
            "Permissions-Policy", settings.PERMISSIONS_POLICY
        )
        return response
