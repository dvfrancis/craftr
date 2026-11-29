"""Tests for the contact form and the notification it sends."""

from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from contact.models import Contact


VALID = {
    "first_name": "Ada",
    "last_name": "Lovelace",
    "email": "ada@example.com",
    "message": "Do you run beginner sessions?",
}


class ContactFormTests(TestCase):
    """
    Cover contact.contact_page.

    The important behaviour is the order: the submission is saved before the
    email is attempted, and a failure to send is swallowed. An enquiry is
    never lost because a mail server was unreachable, and the visitor is not
    shown an error that would only prompt them to submit again.
    """

    def setUp(self):
        """Remember the contact URL."""
        self.url = reverse("contact")

    def test_page_renders(self):
        """The form is reachable without logging in."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)

    def test_a_valid_submission_is_stored(self):
        """The enquiry is written to the database."""
        self.client.post(self.url, VALID)
        self.assertEqual(Contact.objects.count(), 1)
        self.assertEqual(Contact.objects.first().email, "ada@example.com")

    def test_a_valid_submission_sends_a_notification(self):
        """One email goes out per accepted enquiry."""
        self.client.post(self.url, VALID)
        self.assertEqual(len(mail.outbox), 1)

    def test_the_notification_replies_to_the_visitor(self):
        """
        The email is sent from and to the site's own address.

        The visitor's address is not one SES may send as, so it goes in
        reply_to instead. Getting this wrong meant nothing was delivered at
        all before the fix in the SES migration.
        """
        self.client.post(self.url, VALID)
        sent = mail.outbox[0]
        self.assertEqual(sent.from_email, "craftr@dominicfrancis.co.uk")
        self.assertEqual(sent.to, ["craftr@dominicfrancis.co.uk"])
        self.assertEqual(sent.reply_to, ["ada@example.com"])

    def test_the_enquiry_survives_a_failed_send(self):
        """
        A send failure must not lose the enquiry or alarm the visitor.

        The submission is saved first, so it is already safe. The visitor is
        redirected exactly as on success, because from their point of view
        the message was received.
        """
        with patch(
            "contact.views.EmailMessage.send",
            side_effect=Exception("SMTP unavailable"),
        ):
            # assertLogs both proves the failure is recorded rather than
            # silently discarded, and keeps the traceback out of the test
            # output where it reads like a real error.
            with self.assertLogs("contact.views", level="ERROR") as logged:
                response = self.client.post(self.url, VALID)

        self.assertEqual(Contact.objects.count(), 1)
        self.assertRedirects(response, reverse("home"))
        self.assertIn("SMTP unavailable", "\n".join(logged.output))

    def test_an_invalid_submission_is_not_stored(self):
        """A bad email address means nothing is written."""
        response = self.client.post(self.url, {**VALID, "email": "not-valid"})
        self.assertEqual(Contact.objects.count(), 0)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_an_invalid_submission_shows_no_message_toast(self):
        """Field errors are inline, so no banner message is queued."""
        response = self.client.post(self.url, {**VALID, "email": "bad"})
        self.assertEqual(list(response.context["messages"]), [])
        self.assertContains(response, 'id="id_email_error"', count=1)

    def test_two_errors_on_a_field_share_one_error_container(self):
        """An email that is too long and malformed gives two errors."""
        response = self.client.post(
            self.url, {**VALID, "email": "x" * 300}
        )
        self.assertEqual(len(response.context["form"].errors["email"]), 2)
        self.assertContains(response, 'id="id_email_error"', count=1)
        self.assertContains(response, 'class="error-text"', count=2)

    def test_missing_fields_are_rejected(self):
        """Every field on the form is required."""
        response = self.client.post(self.url, {"first_name": "Ada"})
        self.assertEqual(Contact.objects.count(), 0)
        self.assertEqual(response.status_code, 200)


class PurgeContactsTests(TestCase):
    """Cover the purge_contacts retention command."""

    def make(self, days):
        """
        Create a submission of the given age.

        Args:
            days (int): How many days old it should be.

        Returns:
            Contact: The saved submission.
        """
        contact = Contact.objects.create(**VALID)
        # auto_now_add ignores a supplied value, so back-date with update().
        Contact.objects.filter(pk=contact.pk).update(
            created_at=timezone.now() - timedelta(days=days)
        )
        return contact

    def test_old_messages_are_deleted_and_recent_kept(self):
        """Only rows older than 365 days go."""
        self.make(366)
        keep = self.make(364)
        out = StringIO()
        call_command("purge_contacts", stdout=out)
        self.assertEqual(list(Contact.objects.all()), [keep])
        self.assertIn("Deleted 1", out.getvalue())

    def test_dry_run_deletes_nothing(self):
        """--dry-run reports the count and leaves the rows."""
        self.make(400)
        out = StringIO()
        call_command("purge_contacts", "--dry-run", stdout=out)
        self.assertEqual(Contact.objects.count(), 1)
        self.assertIn("1 contact message(s) would be deleted", out.getvalue())
