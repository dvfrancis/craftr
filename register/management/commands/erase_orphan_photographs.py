"""Erase profile photographs that no profile refers to any more."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone
from storages.backends.s3 import S3Storage
from storages.utils import clean_name

from register.models import UserProfile, _erase_file

PREFIX = "profiles"

# An upload writes the file before the profile row commits, so a file
# younger than this may simply not be referenced yet.
MIN_AGE = timedelta(hours=1)


class Command(BaseCommand):
    """
    Erase stored photographs that no UserProfile references.

    Photographs orphaned before erasure was added, and ones whose erasure
    failed (logged as photograph_erase_failed), are still in the bucket.
    Running this finds them by listing the profiles/ prefix and erases
    every version of each. Objects under an hour old are skipped, as their
    upload may not have committed yet. It is safe to repeat.
    """

    help = (
        "Erase every stored profile photograph that no profile references "
        "(use --dry-run to list them only)."
    )

    def add_arguments(self, parser):
        """
        Register the command's options.

        Args:
            parser (CommandParser): The parser to add options to.

        Returns:
            None.
        """
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print the orphaned keys without erasing them.",
        )

    def _stored_names(self, storage):
        """
        List every stored photograph with when it was last modified.

        Args:
            storage: The storage the photograph field uses.

        Returns:
            dict: Names as the database would hold them, such as
            profiles/a.webp, mapped to the newest modification time of
            any version. Empty when nothing has ever been stored.

        Raises:
            botocore.exceptions.ClientError: If S3 refuses the listing.
        """
        if isinstance(storage, S3Storage):
            # The listing includes noncurrent versions, so a key whose
            # current version is a delete marker is still found.
            prefix = storage._normalize_name(clean_name(PREFIX + "/"))
            location = storage.location.strip("/")
            names = {}
            for version in storage.bucket.object_versions.filter(
                Prefix=prefix
            ):
                key = version.object_key
                if location and key.startswith(location + "/"):
                    key = key[len(location) + 1:]
                newest = names.get(key)
                if newest is None or version.last_modified > newest:
                    names[key] = version.last_modified
            return names
        names = {}
        pending = [PREFIX]
        while pending:
            folder = pending.pop()
            try:
                directories, files = storage.listdir(folder)
            except FileNotFoundError:
                # Nothing has been uploaded yet, so the folder does not
                # exist.
                continue
            # S3 lists every key under the prefix however deep, so walk
            # subdirectories too and both backends find the same files.
            pending.extend(f"{folder}/{name}" for name in directories)
            for name in files:
                path = f"{folder}/{name}"
                names[path] = storage.get_modified_time(path)
        return names

    def handle(self, *args, **options):
        """
        Find and erase the orphaned photographs.

        Args:
            *args: Unused positional arguments.
            **options: Parsed options, including dry_run.

        Returns:
            None.
        """
        field = UserProfile._meta.get_field("photograph")
        storage = field.storage
        # List before reading the references. Listing second would let an
        # upload that commits in between show up as stored but not yet
        # referenced, and erase a photograph a profile is about to use.
        stored = self._stored_names(storage)
        cutoff = timezone.now() - MIN_AGE
        referenced = {
            clean_name(name)
            for name in UserProfile.objects.exclude(photograph="")
            .exclude(photograph__isnull=True)
            .values_list("photograph", flat=True)
        }
        orphans = sorted(
            name
            for name, modified in stored.items()
            if clean_name(name) not in referenced and modified <= cutoff
        )
        dry_run = options["dry_run"]
        for name in orphans:
            self.stdout.write(name)
            if not dry_run:
                _erase_file(storage, name)
        verb = "Would erase" if dry_run else "Erased"
        self.stdout.write(f"{verb} {len(orphans)} orphaned photograph(s).")
