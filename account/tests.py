"""Tests for the account page and its enrolment listing."""

import datetime
import re

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import TestCase
from django.urls import reverse

from details.models import Enrolment, EventClass
from diary.models import EventDay
from register.models import UserProfile


class UserDetailsViewTests(TestCase):
    """
    Cover account.user_details, which lists a user's enrolments.

    The ordering is the interesting part: enrolments are shown by event day
    and then by start time, so a visitor reads their timetable in the order
    it happens rather than the order they signed up.
    """

    def setUp(self):
        """Create two days, three classes and a logged-in user."""
        self.day_one = EventDay.objects.create(
            day_date=datetime.date(2026, 9, 1),
            day_title="Day One",
            day_description="First",
        )
        self.day_two = EventDay.objects.create(
            day_date=datetime.date(2026, 9, 2),
            day_title="Day Two",
            day_description="Second",
        )
        self.user = User.objects.create_user("crafter", password="pw")
        self.client.force_login(self.user)

    def _make_class(self, day, start, title):
        """Create a class on a day at a given start time."""
        return EventClass.objects.create(
            event_day=day,
            start_time=start,
            end_time="23:00",
            class_title=title,
            class_description="d",
            difficulty="Beginner",
            instructor="Ada",
            instructor_bio="b",
        )

    def test_delete_control_shows_for_a_user_without_a_profile(self):
        """A missing profile row must not hide the delete control."""
        # force_login saves the user (update_last_login), and the post_save
        # signal would recreate a profile deleted beforehand, so delete it
        # afterwards. A queryset delete does not save the user.
        self.client.force_login(self.user)
        UserProfile.objects.filter(user=self.user).delete()
        self.assertFalse(
            UserProfile.objects.filter(user=self.user).exists()
        )
        response = self.client.get(reverse("account"))
        self.assertContains(
            response, "No additional profile information is available."
        )
        self.assertContains(response, 'action="%s"' % reverse(
            "delete_account"))
        self.assertContains(response, 'id="delete-dialog"')

    def test_delete_buttons_have_no_overriding_label(self):
        """
        "Delete Account" is named by its visible text (#141).

        The old aria-label "Delete user account" did not contain it, which
        fails WCAG 2.5.3 (Label in Name).
        """
        content = self.client.get(reverse("account")).content.decode()
        buttons = re.findall(
            r"<button([^>]*)>\s*Delete Account\s*</button>", content)
        # The trigger and the dialog's confirm button.
        self.assertEqual(len(buttons), 2)
        for attributes in buttons:
            self.assertNotIn("aria-label", attributes)
        self.assertNotIn("Delete user account", content)

    def test_requires_login(self):
        """The account page is not public."""
        self.client.logout()
        response = self.client.get(reverse("account"))
        self.assertEqual(response.status_code, 302)

    def test_enrolments_are_ordered_by_day_then_start_time(self):
        """
        Enrolments come back in timetable order, not creation order.

        They are deliberately created in the wrong order so that a view
        which forgot to sort would fail this.
        """
        late_day_one = self._make_class(self.day_one, "16:00", "Late")
        day_two_class = self._make_class(self.day_two, "09:00", "Next day")
        early_day_one = self._make_class(self.day_one, "09:00", "Early")

        for event_class in (day_two_class, late_day_one, early_day_one):
            Enrolment.objects.create(
                user=self.user, enrolled_class=event_class
            )

        response = self.client.get(reverse("account"))
        titles = [
            e.enrolled_class.class_title
            for e in response.context["enrolments"]
        ]
        self.assertEqual(titles, ["Early", "Late", "Next day"])

    def test_a_user_sees_only_their_own_enrolments(self):
        """Another user's enrolments must not appear."""
        mine = self._make_class(self.day_one, "09:00", "Mine")
        theirs = self._make_class(self.day_one, "11:00", "Theirs")
        other = User.objects.create_user("someone", password="pw")
        Enrolment.objects.create(user=self.user, enrolled_class=mine)
        Enrolment.objects.create(user=other, enrolled_class=theirs)

        response = self.client.get(reverse("account"))
        titles = [
            e.enrolled_class.class_title
            for e in response.context["enrolments"]
        ]
        self.assertEqual(titles, ["Mine"])

    def test_page_renders_with_no_enrolments(self):
        """A user who has enrolled on nothing still gets a page."""
        response = self.client.get(reverse("account"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["enrolments"]), [])

    def test_default_profile_image_is_a_static_file(self):
        """
        The fallback comes from settings, not from Cloudinary.

        This was built from the Cloudinary cloud name at request time until
        issue #112, so it broke the moment that setting went away.
        """
        response = self.client.get(reverse("account"))
        self.assertIn(
            "profile-placeholder", response.context["default_profile_url"]
        )


class UpdateProfilePreviewTests(TestCase):
    """The photo preview shows only the saved photograph."""

    def test_failed_submit_does_not_preview_an_unsaved_upload(self):
        """An upload on an invalid submission is not rendered back."""
        from django.core.files.uploadedfile import SimpleUploadedFile

        user = User.objects.create_user("previewer", password="pw")
        profile = user.profile
        profile.photograph.save(
            "saved.gif", ContentFile(b"saved"), save=True
        )
        saved_url = profile.photograph.url
        self.client.force_login(user)
        upload = SimpleUploadedFile(
            "new.gif",
            b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff"
            b"!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01"
            b"\x00\x00\x02\x02D\x01\x00;",
            content_type="image/gif",
        )
        response = self.client.post(
            reverse("update_profile"),
            {
                "username": "previewer",
                "email": "not-an-email",
                "location": "Here",
                "experience": "Beginner",
                "photograph": upload,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            f'<img src="{saved_url}" alt="Current profile photo"',
        )
        self.assertNotContains(response, "new.gif")


class LogoutTests(TestCase):
    """Logout changes state, so it accepts POST only."""

    def setUp(self):
        """Log a user in."""
        self.user = User.objects.create_user("leaver", password="pw")
        self.client.force_login(self.user)

    def test_get_is_refused_and_the_user_stays_logged_in(self):
        """A link or image cannot log a visitor out."""
        response = self.client.get(reverse("logout"))
        self.assertEqual(response.status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)

    def test_post_logs_out(self):
        """The account page's form logs the visitor out."""
        response = self.client.post(reverse("logout"))
        self.assertRedirects(
            response, reverse("login"), fetch_redirect_response=False
        )
        self.assertNotIn("_auth_user_id", self.client.session)
