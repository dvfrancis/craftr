import logging

from django.db import DatabaseError, models, router, transaction
from django.contrib.auth.models import User
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.core.exceptions import ValidationError
from storages.backends.s3 import S3Storage
from storages.utils import clean_name

logger = logging.getLogger(__name__)

# Erasing a photograph needs three IAM actions: s3:DeleteObject and
# s3:DeleteObjectVersion on profiles/, and s3:ListBucketVersions on the
# bucket to find every version of the key. The IAM stack in
# infra/media-permissions.yaml grants all three. Until that stack is
# applied every erase is denied. Failures are logged,
# not raised, so the keys that were left behind can be found by searching
# the logs for photograph_erase_failed. They are orphans, so run
# erase_orphan_photographs to retry them.

# Define the choices for experience levels
BEGINNER = 'Beginner'
INTERMEDIATE = 'Intermediate'
ADVANCED = 'Advanced'

EXPERIENCE_CHOICES = [
    (BEGINNER, 'Beginner'),
    (INTERMEDIATE, 'Intermediate'),
    (ADVANCED, 'Advanced'),
]


class UserProfile(models.Model):
    """
    Represents a user's profile

    This model extends the default Django User model by adding additional
    fields such as location, experience level, and a photograph.

    Attributes:
        user (User): A one-to-one relationship with the Django User model.
        location (str): The user's location.
        experience (str): The user's experience level, chosen from predefined
        options.
        photograph (ImageField): An optional profile photograph stored in
        the S3 media bucket.
    """
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile"
    )
    location = models.CharField(max_length=100)
    experience = models.CharField(
        choices=EXPERIENCE_CHOICES,
        default=BEGINNER,
        max_length=12)
    # See the note in details/models.py: this prefix is also named in
    # infra/media-permissions.yaml and the two have to agree.
    photograph = models.ImageField(
        upload_to='profiles/',
        blank=True,
        null=True
    )

    @classmethod
    def from_db(cls, db, field_names, values):
        """
        Build an instance from a database row and record its photograph.

        Args:
            db (str): The database alias the row came from.
            field_names (list): The names of the loaded fields.
            values (list): The loaded values, in field order.

        Returns:
            UserProfile: The loaded instance.
        """
        instance = super().from_db(db, field_names, values)
        instance._record_photograph()
        return instance

    def _record_photograph(self):
        """
        Remember the photograph name this instance last read or wrote.

        The name is read from __dict__ so that a deferred photograph costs
        no query. Deferred is recorded as None, which no real name equals,
        so assigning one later counts as a change.

        Returns:
            None.
        """
        if "photograph" in self.__dict__:
            self._recorded_photograph = self.photograph.name or ""
        else:
            self._recorded_photograph = None

    def _photograph_changed(self):
        """
        Say whether this instance has assigned a different photograph.

        A deferred photograph that was never assigned is not in __dict__,
        and is unchanged.

        Returns:
            bool: True when the photograph differs from the recorded name.
        """
        if "photograph" not in self.__dict__:
            return False
        recorded = getattr(self, "_recorded_photograph", None)
        return (self.photograph.name or "") != recorded

    def save(self, *args, **kwargs):
        """
        Save the profile, erasing the photograph it replaces or clears.

        Django never deletes files itself, and the privacy policy says a
        replaced photograph is deleted. Two rules keep that safe when the
        same profile is open in more than one place:

        - An instance that did not change the photograph leaves the column
          out of the UPDATE. A stale instance would otherwise write back a
          name another instance has since replaced and erased, and orphan
          the replacement.
        - An instance that did change it locks the row and reads the name
          stored now, not the one it loaded, and erases that after commit.
          What gets erased is what the row really pointed to, so two stale
          tabs replacing in turn erase each other's file rather than the
          same one twice.

        Args:
            *args: Positional arguments for Model.save().
            **kwargs: Keyword arguments for Model.save().

        Returns:
            None.

        Raises:
            DatabaseError: If the UPDATE or the row lock fails.
        """
        update_fields = kwargs.get("update_fields")
        if (
            update_fields is not None
            and "photograph" in update_fields
            and not self._photograph_changed()
        ):
            # Asking to write a photograph this instance never assigned
            # would write back the name it loaded. If another instance has
            # replaced and erased that file since, the row would point at
            # nothing, or erase the replacement. Drop it from the write.
            update_fields = [
                name for name in update_fields if name != "photograph"
            ]
            if not update_fields:
                # Django also returns without writing for an empty list.
                return
            kwargs["update_fields"] = update_fields
        if update_fields is not None:
            writes_photograph = "photograph" in update_fields
        else:
            writes_photograph = self._photograph_changed()

        if not writes_photograph:
            if (
                update_fields is None
                and not args
                and not kwargs.get("force_insert")
                and not kwargs.get("force_update")
                and self.pk is not None
                and not self._state.adding
            ):
                self._save_without_photograph(**kwargs)
            else:
                super().save(*args, **kwargs)
            return

        using = kwargs.get("using") or router.db_for_write(
            type(self), instance=self
        )
        with transaction.atomic(using=using):
            stored = None
            if self.pk is not None:
                stored = (
                    UserProfile.objects.using(using)
                    .select_for_update()
                    .filter(pk=self.pk)
                    .values_list("photograph", flat=True)
                    .first()
                )
            super().save(*args, **kwargs)
            self._record_photograph()
            if stored and stored != self._recorded_photograph:
                # Waiting for commit means a rolled-back save does not
                # lose a photograph the row still points at.
                storage = self.photograph.storage
                transaction.on_commit(
                    lambda: _erase_file(storage, stored), using=using
                )

    def _save_without_photograph(self, **kwargs):
        """
        UPDATE every loaded field except the photograph.

        Deferred fields are left out too, as Django's own save would, so
        that writing them does not first cost a query each.

        Args:
            **kwargs: Keyword arguments for Model.save(), without
                update_fields.

        Returns:
            None.

        Raises:
            DatabaseError: If the UPDATE fails.
        """
        deferred = self.get_deferred_fields()
        kwargs["update_fields"] = [
            field.name
            for field in self._meta.concrete_fields
            if not field.primary_key
            and field.name != "photograph"
            and field.attname not in deferred
        ]
        try:
            # The savepoint matters: Django marks the enclosing
            # transaction for rollback when save() raises, so without it
            # the fallback below could not run inside an atomic block.
            with transaction.atomic(using=kwargs.get("using")):
                super().save(**kwargs)
        except DatabaseError as error:
            if "did not affect any rows" not in str(error):
                raise
            # The row has gone. A normal save re-creates it, as an
            # unchanged save always did before.
            del kwargs["update_fields"]
            # post_delete has already erased the file this instance still
            # names, so re-inserting the name would leave a row pointing at
            # nothing. The photograph was erased with the row, so the
            # re-created one starts without it.
            self.photograph = ""
            super().save(**kwargs)
            self._record_photograph()

    def refresh_from_db(self, using=None, fields=None, **kwargs):
        """
        Reload from the database and record the photograph name again.

        The recorded name has to follow the refreshed value, or a later
        save would treat the refreshed name as a change.

        Args:
            using (str): The database alias, or None for the default.
            fields (list): Field names to reload, or None for all.
            **kwargs: Further arguments for Model.refresh_from_db().

        Returns:
            None.
        """
        super().refresh_from_db(using=using, fields=fields, **kwargs)
        if fields is None or "photograph" in fields:
            self._record_photograph()

    def clean(self):
        """
        Validates the UserProfile instance.

        Ensures that the location and experience fields are not empty.
        Raises:
            ValidationError: If required fields are missing.
        """
        # Require fields to be completed
        if (not self.location or not self.experience):
            raise ValidationError(
                "Please complete the location and experience fields"
            )

    def __str__(self):
        """
        Returns a string representation of the UserProfile instance.

        Returns:
            str: The username associated with the profile, or a default message
            if no user is associated.
        """
        return (
            f"{self.user.username}'s profile"
            if self.user
            else "Profile without user"
        )


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, raw=False, **kwargs):
    """
    Ensure every User has a UserProfile.

    Triggered whenever a User is saved. Creates the profile when one is
    missing and does nothing when it already exists, so a User can always
    be saved regardless of what state its profile is in.

    This used to call instance.profile.save() on every non-creating save,
    which raised RelatedObjectDoesNotExist for a User with no profile. That
    was reachable through the admin, where UserProfile can be deleted on its
    own: editing that user afterwards then failed (issue #105). Nothing on
    UserProfile derives from User, so the re-save it performed achieved
    nothing anyway.

    Args:
        sender: The model class that sent the signal.
        instance: The instance of the model that was saved.
        created (bool): Whether the instance was newly created.
        raw (bool): True while loaddata is replaying a fixture.
        **kwargs: Additional keyword arguments.

    Returns:
        None.
    """
    # loaddata sends post_save with raw=True while the fixture is still
    # loading, before related rows necessarily exist. Creating related
    # objects at that point can fail or write rows the fixture then
    # duplicates, so the documented behaviour is to return early.
    if raw:
        return
    UserProfile.objects.get_or_create(user=instance)


def _erase_file(storage, name):
    """
    Erase a stored file, including every historical version on S3.

    The bucket is versioned, so storage.delete() only adds a delete marker
    and leaves the photograph behind as a noncurrent version. For S3 the
    key's versions are listed and each one is deleted, which makes erasure
    real. Only versions whose key equals the full key exactly are removed,
    because the listing is by prefix and profiles/a.webp would otherwise
    take profiles/a.webp.bak with it. Any other storage falls back to a
    plain delete. A failure is logged and swallowed: the row change has
    already happened and an error would not bring the file back. The file
    is then an orphan, and `manage.py erase_orphan_photographs` retries it.

    Args:
        storage: The Django storage the file lives in.
        name (str): The name stored in the database, without AWS_LOCATION.

    Returns:
        None.
    """
    key = name
    try:
        if isinstance(storage, S3Storage):
            # The same key S3Storage.delete() builds, with AWS_LOCATION.
            key = storage._normalize_name(clean_name(name))
            for version in storage.bucket.object_versions.filter(
                Prefix=key
            ):
                if version.object_key == key:
                    version.delete()
        else:
            storage.delete(name)
    except Exception:  # noqa: BLE001 - any storage error is logged
        logger.error(
            "photograph_erase_failed key=%s", key, exc_info=True
        )


def _schedule_erase(storage, name, using=None):
    """
    Erase a file once the current transaction commits.

    Waiting means a rolled-back change does not lose a photograph that is
    still in use.

    Args:
        storage: The Django storage the file lives in.
        name (str): The stored file name.
        using (str): The database alias whose commit to wait for, or None
            for the default.

    Returns:
        None.
    """
    transaction.on_commit(lambda: _erase_file(storage, name), using=using)


@receiver(post_delete, sender=UserProfile)
def delete_profile_photograph(sender, instance, **kwargs):
    """
    Remove a deleted profile's photograph from storage.

    Deleting a row leaves its file behind, because Django never deletes
    files on its own. The privacy policy promises that a deleted account
    takes its photograph with it, so the file goes too. This covers both
    account deletion (the profile cascades from the User) and a profile
    deleted on its own in the admin.

    The delete waits for the transaction to commit, so a rolled-back
    deletion does not lose the photograph of an account that still
    exists. A storage failure is logged and swallowed: the account is
    already gone, and showing the visitor an error would not bring the
    file back.

    Args:
        sender: The model class that sent the signal.
        instance (UserProfile): The profile that was deleted.
        **kwargs: Additional keyword arguments.

    Returns:
        None.
    """
    photograph = instance.photograph
    if photograph:
        _schedule_erase(
            photograph.storage, photograph.name, using=kwargs.get("using")
        )
