from django.shortcuts import render
from django.contrib.auth.views import LoginView
from django.contrib import messages


def login_page(request):
    """
    Render the login page.

    This view renders the login page template for users to enter their
    credentials.

    Args:
        request: The HTTP request object.

    Returns:
        HttpResponse: The rendered login page.
    """
    return render(request, 'login/login.html')


class CustomLoginView(LoginView):
    """
    Custom login view to display a message on a successful login.

    This class extends Django's built-in LoginView to add a success message.
    Failed attempts show the form's errors inline instead.
    """
    def form_valid(self, form):
        """
        Handle successful login attempts.

        Displays a success message when the user logs in successfully.

        Args:
            form: The submitted login form.

        Returns:
            HttpResponse: The response from the parent form_valid method.
        """
        messages.success(self.request, "You have been logged in successfully!")
        return super().form_valid(form)
