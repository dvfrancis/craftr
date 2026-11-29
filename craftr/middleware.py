"""
Response headers that Django 5.2's SecurityMiddleware does not send.

Django 5.2 has no setting for a Content Security Policy or a Permissions
Policy, so this middleware adds both from settings (issue #145).
"""

from django.conf import settings

_CSP_HEADERS = (
    "Content-Security-Policy",
    "Content-Security-Policy-Report-Only",
)


class SecurityHeadersMiddleware:
    """
    Add the Content Security Policy and the Permissions Policy to responses.

    A view that sets either CSP header, enforcing or report-only, keeps
    its own policy and gets no site-wide one beside it, so one view can
    loosen or tighten its policy whichever mode the site is in. The same
    holds for the Permissions Policy.

    The policy also reaches Django's DEBUG error pages, which use inline
    styles and scripts. With CSP_REPORT_ONLY off they render unstyled.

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
        has_policy = any(name in response.headers for name in _CSP_HEADERS)
        if not has_policy:
            if settings.CSP_REPORT_ONLY:
                name = _CSP_HEADERS[1]
            else:
                name = _CSP_HEADERS[0]
            response.headers[name] = settings.CONTENT_SECURITY_POLICY
        response.headers.setdefault(
            "Permissions-Policy", settings.PERMISSIONS_POLICY
        )
        return response
