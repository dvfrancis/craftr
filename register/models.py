import logging

from django.db import models, transaction
from django.contrib.auth.models import User
from django.db.models.signals import (
    post_delete, post_init, post_save
)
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
# the logs for photograph_erase_failed.

# Define the choices for experience levels
BEGINNER = 'Beginner'
INTERMEDIATE = 'Intermediate'
ADVANCED = 'Advanced'

EXPERIENCE_CHOICES = [
    (BEGINNER, 'Beginner'),
    (INTERMEDIATE, 'Intermediate'),
    (ADVANCED, 'Advanced'),
]


# Marks a photograph name that was never loaded (a deferred field), which
# is different from a loaded empty name.
_UNKNOWN = object()


def _track_photograph(instance):
    """
    Record the photograph name the instance currently holds as loaded.

    Args:
        instance (UserProfile): The profile to track.

    Returns:
        None.
    """
    # Read __dict__ directly: a deferred field would otherwise cost a
    # query on every instantiation. Absent means unknown, not "".
    if "photograph" not in instance.__dict__:
        instance._loaded_photograph_name = _UNKNOWN
        return
    value = instance.__dict__["photograph"]
    instance._loaded_photograph_name = getattr(value, "name", value) or ""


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

    def save(self, *args, **kwargs):
        """
        Save the profile without rewriting an unchanged photograph.

        A stale instance that never touched the photograph still holds the
        name it was loaded with. Writing that back would point the row at a
        file another instance has since replaced and erased, and orphan the
        replacement. So for an existing row, when this instance's
        photograph still equals the loaded name, the column is left out of
        the UPDATE and whatever is stored stays.

        Args:
            *args: Positional arguments for Model.save().
            **kwargs: Keyword arguments for Model.save().

        Returns:
            None.
        """
        loaded = getattr(self, "_loaded_photograph_name", _UNKNOWN)
        if (
            self.pk is not None
            and not self._state.adding
            and kwargs.get("update_fields") is None
            and not args
            and loaded is not _UNKNOWN
            and "photograph" in self.__dict__
            and (self.photograph.name or "") == loaded
        ):
            kwargs["update_fields"] = [
                field.name
                for field in self._meta.concrete_fields
                if not field.primary_key and field.name != "photograph"
            ]
        super().save(*args, **kwargs)

    def refresh_from_db(self, using=None, fields=None, **kwargs):
        """
        Reload from the database and re-track the photograph name.

        The tracked name has to follow the refreshed value, or a later
        clear would erase the file the instance used to hold rather than
        the one it now holds.

        Args:
            using (str): The database alias, or None for the default.
            fields (list): Field names to reload, or None for all.
            **kwargs: Further arguments for Model.refresh_from_db().

        Returns:
            None.
        """
        super().refresh_from_db(using=using, fields=fields, **kwargs)
        if fields is None or "photograph" in fields:
            _track_photograph(self)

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
    already happened and an error would not bring the file back.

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


def _schedule_erase(storage, name):
    """
    Erase a file once the current transaction commits.

    Waiting means a rolled-back change does not lose a photograph that is
    still in use.

    Args:
        storage: The Django storage the file lives in.
        name (str): The stored file name.

    Returns:
        None.
    """
    transaction.on_commit(lambda: _erase_file(storage, name))


@receiver(post_init, sender=UserProfile)
def remember_loaded_photograph(sender, instance, **kwargs):
    """
    Record the photograph name this instance was loaded with.

    The name is the instance's own view of what is stored. Comparing
    against it later, rather than re-reading the row, means a save only
    erases a file when this instance changed the field. A stale instance
    that never touched the photograph therefore cannot erase a file that
    another instance has since stored.

    Args:
        sender: The model class that sent the signal.
        instance (UserProfile): The profile that was just initialised.
        **kwargs: Additional keyword arguments.

    Returns:
        None.
    """
    _track_photograph(instance)


@receiver(post_save, sender=UserProfile)
def delete_replaced_photograph(
    sender, instance, created=False, raw=False, update_fields=None, **kwargs
):
    """
    Remove the old photograph when it is replaced or cleared.

    The privacy policy says a replaced photograph is deleted, but Django
    never deletes files itself. This runs after the row is written, so
    the new file has been uploaded and the UPDATE has happened; if either
    failed, this never runs and the old file is untouched. The name the
    instance was loaded with is compared with the name just saved, and
    the loaded file is erased after commit only when this instance changed
    the field. The row is never re-read to decide.

    Args:
        sender: The model class that sent the signal.
        instance (UserProfile): The profile that was saved.
        created (bool): Whether the row was newly inserted.
        raw (bool): True while loaddata is replaying a fixture.
        update_fields: The fields passed to save(), or None for all.
        **kwargs: Additional keyword arguments.

    Returns:
        None.
    """
    if raw or created:
        return
    if update_fields is not None and "photograph" not in update_fields:
        return
    loaded = getattr(instance, "_loaded_photograph_name", _UNKNOWN)
    saved = instance.photograph.name or ""
    # An unknown loaded name (deferred field) cannot be compared, so
    # nothing is erased; the saved name is recorded for next time.
    if loaded is not _UNKNOWN and loaded and loaded != saved:
        _schedule_erase(instance.photograph.storage, loaded)
    instance._loaded_photograph_name = saved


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
        _schedule_erase(photograph.storage, photograph.name)
