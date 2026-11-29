from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.contrib.auth import logout
from django.contrib import messages
from details.models import Enrolment
from django.conf import settings
from django.views.decorators.http import require_POST


@login_required
def user_details(request):
    """
    Display user account details and enrolments.

    This view retrieves the user's enrolments and displays them along with
    their account details on the account page.

    Args:
        request: The HTTP request object.

    Returns:
        HttpResponse: The rendered account page with user details and
        enrolments.
    """
    # Issue #112: this was built from the Cloudinary cloud name at request
    # time, so it broke the moment that setting went away. It is now a static
    # file in the repository.
    default_profile_url = settings.DEFAULT_PROFILE_IMAGE_URL
    user_enrolments = Enrolment.objects.filter(
        user=request.user
    ).select_related("enrolled_class").order_by(
        "enrolled_class__event_day__day_date",
        "enrolled_class__start_time"
    )
    return render(
        request,
        "account/account.html",
        {
            "user": request.user,
            "enrolments": user_enrolments,
            "default_profile_url": default_profile_url,
        }
    )


@require_POST
def custom_logout(request):
    """
    Log out the user and redirect to the login page.

    POST only, so a link or image on another site cannot log a visitor
    out; every logout control in the templates is a form with a CSRF token.

    This view logs out the user, displays a success message, and redirects
    them to the login page.

    Args:
        request: The HTTP request object.

    Returns:
        HttpResponseRedirect: A redirect to the login page. A GET gets
        a 405 response from the decorator instead.
    """
    logout(request)
    messages.success(
            request,
            "You have been logged out successfully"
        )
    return redirect('login')


@login_required
def delete_account(request):
    """
    Delete the user's account and associated enrolments.

    This view handles account deletion. It deletes the user's enrolments
    and their account, displays a success message, and redirects to the
    home page.

    Args:
        request: The HTTP request object.

    Returns:
        HttpResponseRedirect: A redirect to the home page after deletion.
    """
    if request.method == "POST":
        user = request.user
        Enrolment.objects.filter(user=user).delete()
        user.delete()
        messages.success(
            request,
            "Your account (and any enrolments) have been deleted"
        )
        return redirect("home")
    return redirect("account")
