"""Delete contact-form submissions past their retention period."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from contact.models import Contact

RETENTION_DAYS = 365


class Command(BaseCommand):
    """
    Delete contact messages older than 365 days.

    The privacy policy promises that messages are kept for up to 12 months
    and then deleted. Nothing else does that, so this runs daily from a systemd
    timer (craftr-purge-contacts.timer) on the server.
    """

    help = (
        f"Delete Contact rows older than {RETENTION_DAYS} days "
        "(the retention period in the privacy policy)."
    )

    def add_arguments(self, parser):
        """
        Register the command's options.

        Args:
            parser (ArgumentParser): The parser to add options to.

        Returns:
            None.
        """
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report how many rows would be deleted, and delete none.",
        )

    def handle(self, *args, **options):
        """
        Delete, or with --dry-run only count, the expired submissions.

        Args:
            *args: Positional arguments (unused).
            **options: Parsed options, including dry_run.

        Returns:
            None.
        """
        cutoff = timezone.now() - timedelta(days=RETENTION_DAYS)
        expired = Contact.objects.filter(created_at__lt=cutoff)
        count = expired.count()
        if options["dry_run"]:
            self.stdout.write(
                f"Dry run: {count} contact message(s) would be deleted."
            )
            return
        expired.delete()
        self.stdout.write(f"Deleted {count} contact message(s).")
