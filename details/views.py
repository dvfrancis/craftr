from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.contrib import messages
from .models import Enrolment, EventClass
from django.conf import settings
from django.urls import reverse

from craftr import seo


def enrol(request, class_id):
    """
    Handle enrolment and withdrawal for a specific class.

    This view allows users to enrol in or withdraw from a specific class.
    It also checks the enrolment status and renders the class details page.

    Args:
        request: The HTTP request object.
        class_id (int): The ID of the class to enrol in or withdraw from.

    Returns:
        HttpResponse: The rendered class details page, with its meta
        description and structured data, or a redirect after processing the
        enrolment/withdrawal.
    """
    # Issue #112: these were built from the Cloudinary cloud name at request
    # time, so they broke the moment that setting went away. They are now
    # static files in the repository, and the class and the instructor get
    # their own rather than sharing one.
    class_placeholder = settings.DEFAULT_CLASS_IMAGE_URL
    instructor_placeholder = settings.DEFAULT_INSTRUCTOR_IMAGE_URL
    # Retrieve the specific class using the class_id
    event_class = get_object_or_404(EventClass, id=class_id)
    # Check if the user is enrolled in this class
    if request.user.is_authenticated:
        is_enrolled = Enrolment.objects.filter(
            user=request.user, enrolled_class=event_class
        ).exists()
    else:
        is_enrolled = False  # Default for non-logged-in users
    if request.method == "POST":
        # Both actions need an account. Without this, an anonymous enrol
        # reached Enrolment.objects.create with an AnonymousUser and raised
        # ValueError, so the visitor saw the 500 page.
        if not request.user.is_authenticated:
            messages.info(
                request,
                "Please log in, then use the button on this class again",
            )
            return redirect_to_login(request.get_full_path())
        action = request.POST.get("action")
        if action == "enrol" and not is_enrolled:
            Enrolment.objects.create(
                user=request.user, enrolled_class=event_class
            )
            messages.success(
                request, "You have successfully enrolled for this class"
            )
        elif action == "remove" and is_enrolled:
            Enrolment.objects.filter(
                user=request.user, enrolled_class=event_class
            ).delete()
            messages.success(request, "Your enrolment has been withdrawn")
        else:
            messages.warning(request, "Error - unable to process your request")
        # Redirect back to the same page
        return redirect("details", class_id=class_id)

    description = seo.truncate_description(event_class.class_description)
    return render(
        request,
        "details/details.html",
        {
            "meta_description": description,
            # /details/05/ also matches <int:class_id>, so the canonical uses
            # the reversed path, the same one the sitemap and JSON-LD use.
            "canonical_path": reverse("details", args=[event_class.id]),
            "og_image": seo.class_image_url(event_class),
            "json_ld": seo.json_ld(seo.class_event(event_class, description)),
            "event_class": event_class,
            "is_enrolled": is_enrolled,
            "class_placeholder": class_placeholder,
            "instructor_placeholder": instructor_placeholder,
        },
    )


@login_required
def remove_enrolment(request, class_id):
    """
    Handle enrolment removal for a specific class.

    This view allows logged-in users to withdraw their enrolment from a class.

    Args:
        request: The HTTP request object.
        class_id (int): The ID of the class to withdraw from.

    Returns:
        HttpResponse: A redirect to the account page after processing the
        withdrawal.
    """
    event_class = get_object_or_404(EventClass, id=class_id)
    if request.method == "POST":
        Enrolment.objects.filter(
            user=request.user, enrolled_class=event_class
        ).delete()
        messages.success(request, "Your enrolment has been withdrawn")
    return redirect("account")  # Redirect to account page instead of details
