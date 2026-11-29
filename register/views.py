from django.shortcuts import render, redirect
from django.urls import reverse
from django.contrib.auth import login
from .models import UserProfile
from .forms import UserRegistrationForm, UserProfileForm, UserUpdateForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils.http import url_has_allowed_host_and_scheme


def register_user(request):
    """
    Handles user registration

    This view handles the registration of a new user, including creating
    a user account and associated profile. If the registration is successful,
    the user is logged in and redirected to the specified 'next' URL or the
    account page by default.

    Args:
        request: The HTTP request object.

    Returns:
        HttpResponse: Renders the registration page or redirects after
        successful registration.
    """
    default_url = reverse("account")
    next_url = (
        request.POST.get("next") or
        request.GET.get("next") or
        default_url
    )
    # 'next' is user-controlled; an off-site value would make this view an
    # open redirect, so anything not on this host falls back to the
    # default. It must also be a path: redirect() treats a bare word as a
    # URL name, so ?next=logout would log the new account straight out.
    if (
        not url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        )
        or not next_url.startswith("/")
        or next_url.startswith("//")
    ):
        next_url = default_url

    user_form = UserRegistrationForm()
    profile_form = UserProfileForm()

    if request.method == "POST":
        user_form = UserRegistrationForm(request.POST)
        profile_form = UserProfileForm(request.POST, request.FILES)

        if user_form.is_valid() and profile_form.is_valid():
            user = user_form.save()
            profile = user.profile
            profile.location = profile_form.cleaned_data["location"]
            profile.experience = profile_form.cleaned_data["experience"]
            profile.photograph = profile_form.cleaned_data["photograph"]
            profile.save()
            messages.success(request, "Account created, and logged in")

            # Log in user after successful registration
            login(request, user)

            # Redirect to the original page (class details)
            # or account page, if missing
            return redirect(next_url)
        # Invalid forms fall through and re-render: the template shows
        # each error inline beside its field, so no toast is added.

    return render(
        request,
        "register/register.html",
        {
            "user_form": user_form,
            "profile_form": profile_form,
            "next": next_url,
        },
    )


@login_required
def update_profile(request):
    user = request.user
    # get_or_create, not request.user.profile: the admin can delete a
    # profile row, and the reverse accessor would then raise a 500.
    profile, _ = UserProfile.objects.get_or_create(user=user)

    if request.method == "POST":
        user_form = UserUpdateForm(request.POST, instance=user)
        profile_form = UserProfileForm(
            request.POST, request.FILES, instance=profile
        )

        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, "Profile updated")
            return redirect("account")  # Redirect to the account page

    else:
        user_form = UserUpdateForm(instance=user)
        profile_form = UserProfileForm(instance=profile)

    return render(
        request,
        "account/update_profile.html",
        {"user_form": user_form, "profile_form": profile_form}
    )
