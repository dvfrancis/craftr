"""Tests for the UserProfile model and the signal that maintains it."""

from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse
from storages.backends.s3 import S3Storage

from register.models import UserProfile, _erase_file, create_user_profile


class UserProfileSignalTests(TestCase):
    """
    Cover the post_save handler that guarantees every User has a profile.

    The regression in issue #105 is easy to write a test for that passes
    against the broken code, so read test_saving_a_user_whose_profile_was
    _deleted before changing any of this.
    """

    def test_creating_a_user_creates_a_profile(self):
        """A new User gets exactly one profile."""
        user = User.objects.create_user("newcomer", password="pw")
        self.assertEqual(UserProfile.objects.filter(user=user).count(), 1)

    def test_saving_an_existing_user_does_not_duplicate(self):
        """Re-saving a User leaves the single profile alone."""
        user = User.objects.create_user("repeat", password="pw")
        user.first_name = "Changed"
        user.save()
        self.assertEqual(UserProfile.objects.filter(user=user).count(), 1)

    def test_saving_a_user_whose_profile_was_deleted(self):
        """
        A User with no profile can still be saved (issue #105).

        The instance must be reloaded from the database first. A User caches
        its profile, so calling save() on the same in-memory object that
        created it passes even against the broken handler, and the re-save
        puts the row back and hides the fault from anything asserted later.
        The admin loads the user fresh, which is why it saw the failure.
        """
        user = User.objects.create_user("orphaned", password="pw")
        UserProfile.objects.filter(user=user).delete()

        reloaded = User.objects.get(pk=user.pk)
        self.assertFalse(UserProfile.objects.filter(user=reloaded).exists())

        reloaded.last_name = "Edited"
        reloaded.save()

        self.assertEqual(
            UserProfile.objects.filter(user=reloaded).count(), 1
        )

    def test_raw_saves_are_skipped(self):
        """
        loaddata sends post_save with raw=True and must be ignored.

        Creating related rows while a fixture is still loading can fail, or
        write a row the fixture then tries to create itself.
        """
        user = User.objects.create_user("fixture", password="pw")
        UserProfile.objects.filter(user=user).delete()

        create_user_profile(User, instance=user, created=False, raw=True)

        self.assertFalse(UserProfile.objects.filter(user=user).exists())


class UserProfileModelTests(TestCase):
    """Cover the model's own validation and representation."""

    def setUp(self):
        """Create a user whose profile the tests can work with."""
        self.user = User.objects.create_user("crafter", password="pw")
        self.profile = UserProfile.objects.get(user=self.user)

    def test_clean_rejects_a_missing_location(self):
        """location is required, and clean() says so."""
        self.profile.location = ""
        with self.assertRaises(ValidationError):
            self.profile.clean()

    def test_clean_accepts_a_complete_profile(self):
        """A profile with both fields filled in validates."""
        self.profile.location = "Bristol"
        self.profile.experience = "Beginner"
        self.profile.clean()  # must not raise

    def test_str_names_the_user(self):
        """__str__ is used in the admin, so it should identify the owner."""
        self.assertEqual(str(self.profile), "crafter's profile")

    def test_a_profile_starts_with_no_photograph(self):
        """
        photograph is optional, and empty is the normal state.

        Five of the six production profiles were emptied by register/0004
        when the Cloudinary placeholders were dropped, so templates must
        cope with this rather than treat it as exceptional.
        """
        self.assertFalse(self.profile.photograph)


class ProfilePhotographDeletionTests(TestCase):
    """Deleting an account removes its profile photograph from storage."""

    def _user_with_photograph(self):
        """
        Create a user whose profile has a stored photograph.

        Returns:
            tuple: The user, the photograph's storage and its stored name.
        """
        user = User.objects.create_user("snapper", password="x")
        profile = UserProfile.objects.get(user=user)
        profile.photograph.save(
            "snapper.webp", ContentFile(b"fake image"), save=True
        )
        return user, profile.photograph.storage, profile.photograph.name

    def test_deleting_the_user_deletes_the_photograph(self):
        """Deleting the user removes the stored photograph."""
        user, storage, name = self._user_with_photograph()
        self.assertTrue(storage.exists(name))
        with self.captureOnCommitCallbacks(execute=True):
            user.delete()
        self.assertFalse(storage.exists(name))

    def test_a_storage_error_does_not_block_deletion(self):
        """A failing storage delete is logged and the user still goes."""
        user, storage, name = self._user_with_photograph()
        with mock.patch.object(
            storage, "delete", side_effect=OSError("denied")
        ):
            with self.assertLogs(
                "register.models", level="ERROR"
            ) as logs:
                with self.captureOnCommitCallbacks(execute=True):
                    user.delete()
        self.assertIn("photograph_erase_failed", logs.output[0])
        self.assertFalse(User.objects.filter(pk=user.pk).exists())

    def test_a_profile_without_a_photograph_is_deleted_cleanly(self):
        """A profile with no photograph schedules no storage delete."""
        user = User.objects.create_user("plain", password="x")
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            user.delete()
        self.assertEqual(callbacks, [])


class ProfilePhotographReplacementTests(TestCase):
    """Replacing or clearing a photograph removes the old file."""

    def _profile(self):
        """
        Create a profile holding a stored photograph.

        Returns:
            UserProfile: The profile, freshly loaded from the database.
        """
        user = User.objects.create_user("swapper", password="x")
        profile = UserProfile.objects.get(user=user)
        profile.photograph.save("old.webp", ContentFile(b"old"), save=True)
        return UserProfile.objects.get(pk=profile.pk)

    def _stored_name(self, profile):
        """
        Return the photograph name the row holds now.

        Args:
            profile (UserProfile): Any instance of the profile to look up.

        Returns:
            str: The name stored in the database, read afresh.
        """
        return UserProfile.objects.get(pk=profile.pk).photograph.name

    def test_replacing_deletes_the_old_file_and_keeps_the_new(self):
        """The old file is erased after commit; the new one stays."""
        profile = self._profile()
        storage, old = profile.photograph.storage, profile.photograph.name
        with self.captureOnCommitCallbacks(execute=True):
            profile.photograph.save(
                "new.webp", ContentFile(b"new"), save=True
            )
        self.assertFalse(storage.exists(old))
        self.assertTrue(storage.exists(profile.photograph.name))

    def test_clearing_deletes_the_old_file(self):
        """Clearing the field erases the stored file."""
        profile = self._profile()
        storage, old = profile.photograph.storage, profile.photograph.name
        profile.photograph = None
        with self.captureOnCommitCallbacks(execute=True):
            profile.save()
        self.assertFalse(storage.exists(old))
        self.assertFalse(self._stored_name(profile))

    def test_saving_without_a_change_deletes_nothing(self):
        """An unchanged photograph schedules no delete."""
        profile = self._profile()
        storage, name = profile.photograph.storage, profile.photograph.name
        profile.location = "Elsewhere"
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            profile.save()
        self.assertEqual(callbacks, [])
        self.assertTrue(storage.exists(name))

    def test_update_fields_without_photograph_deletes_nothing(self):
        """A save limited to other fields never erases the photograph."""
        profile = self._profile()
        storage, old = profile.photograph.storage, profile.photograph.name
        profile.photograph = None
        profile.location = "Elsewhere"
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            profile.save(update_fields=["location"])
        self.assertEqual(callbacks, [])
        self.assertTrue(storage.exists(old))
        self.assertEqual(self._stored_name(profile), old)

    def test_a_stale_instance_does_not_erase_a_newer_photograph(self):
        """A stale save of another field keeps the newer file in place."""
        profile = self._profile()
        storage = profile.photograph.storage
        stale = UserProfile.objects.get(pk=profile.pk)
        with self.captureOnCommitCallbacks(execute=True):
            profile.photograph.save(
                "newer.webp", ContentFile(b"newer"), save=True
            )
        newer = profile.photograph.name
        stale.location = "Elsewhere"
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            stale.save()
        self.assertEqual(callbacks, [])
        self.assertTrue(storage.exists(newer))
        # The stale save must not write the old name back over the row.
        row = UserProfile.objects.get(pk=profile.pk)
        self.assertEqual(row.photograph.name, newer)
        self.assertEqual(row.location, "Elsewhere")

    def test_two_stale_instances_replacing_leave_only_the_last(self):
        """
        Tab 2's replacement erases tab 1's file, not the original again.

        Both tabs loaded A. Tab 1 replaces it with B, which erases A.
        Tab 2 then replaces with C: the row points at B by then, so B is
        what has to go, whatever tab 2 loaded.
        """
        profile = self._profile()
        storage, a = profile.photograph.storage, profile.photograph.name
        tab1 = UserProfile.objects.get(pk=profile.pk)
        tab2 = UserProfile.objects.get(pk=profile.pk)
        with self.captureOnCommitCallbacks(execute=True):
            tab1.photograph.save("b.webp", ContentFile(b"b"), save=True)
        b = tab1.photograph.name
        with self.captureOnCommitCallbacks(execute=True):
            tab2.photograph.save("c.webp", ContentFile(b"c"), save=True)
        c = tab2.photograph.name
        self.assertEqual(self._stored_name(profile), c)
        self.assertFalse(storage.exists(a))
        self.assertFalse(storage.exists(b))
        self.assertTrue(storage.exists(c))

    def test_a_deferred_instance_replacing_erases_the_stored_file(self):
        """An .only() instance given a new photo erases the stored one."""
        profile = self._profile()
        storage, old = profile.photograph.storage, profile.photograph.name
        partial = UserProfile.objects.only("id", "user").get(pk=profile.pk)
        partial.photograph = ContentFile(b"fresh", name="fresh.webp")
        with self.captureOnCommitCallbacks(execute=True):
            partial.save()
        self.assertFalse(storage.exists(old))
        row = UserProfile.objects.get(pk=profile.pk)
        self.assertTrue(row.photograph.name.startswith("profiles/fresh"))
        self.assertTrue(storage.exists(row.photograph.name))

    def test_a_created_profile_tracks_its_stored_name(self):
        """
        A profile created with a photo records the stored name.

        The upload name is fresh.webp but the stored one gains the
        profiles/ prefix. Recording the bare name would make the next
        save look like a change.
        """
        user = User.objects.create_user("creator", password="x")
        UserProfile.objects.filter(user=user).delete()
        profile = UserProfile.objects.create(
            user=user,
            location="York",
            photograph=ContentFile(b"a", name="a.webp"),
        )
        stored = profile.photograph.name
        self.assertTrue(stored.startswith("profiles/"))
        self.assertEqual(profile._recorded_photograph, stored)
        profile.location = "Hull"
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            profile.save()
        self.assertEqual(callbacks, [])
        self.assertTrue(profile.photograph.storage.exists(stored))
        self.assertEqual(self._stored_name(profile), stored)

    def test_an_unchanged_save_recreates_a_deleted_row(self):
        """A re-created row has no photograph, as its file was erased."""
        user = User.objects.create_user("phoenix", password="x")
        profile = UserProfile.objects.get(user=user)
        profile.photograph.save("p.webp", ContentFile(b"p"), save=True)
        profile = UserProfile.objects.get(pk=profile.pk)
        with self.captureOnCommitCallbacks(execute=True):
            UserProfile.objects.filter(pk=profile.pk).delete()
        self.assertFalse(profile.photograph.storage.exists(
            profile.photograph.name
        ))
        profile.location = "Derby"
        profile.save()
        row = UserProfile.objects.get(pk=profile.pk)
        self.assertEqual(row.location, "Derby")
        self.assertFalse(row.photograph)

    def test_force_insert_on_a_new_instance(self):
        """force_insert still inserts a new profile."""
        user = User.objects.create_user("forced", password="x")
        UserProfile.objects.filter(user=user).delete()
        profile = UserProfile(user=user, location="Bath")
        profile.save(force_insert=True)
        self.assertTrue(UserProfile.objects.filter(user=user).exists())

    def test_a_stale_save_naming_photograph_keeps_the_current_file(self):
        """update_fields naming an untouched photograph does not write it."""
        a = self._profile()
        storage = a.photograph.storage
        b = UserProfile.objects.get(pk=a.pk)
        with self.captureOnCommitCallbacks(execute=True):
            b.photograph.save("y.webp", ContentFile(b"y"), save=True)
        y = b.photograph.name
        a.location = "Elsewhere"
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            a.save(update_fields=["location", "photograph"])
        self.assertEqual(callbacks, [])
        row = UserProfile.objects.get(pk=a.pk)
        self.assertEqual(row.photograph.name, y)
        self.assertTrue(storage.exists(y))
        self.assertEqual(row.location, "Elsewhere")

    def test_update_fields_of_only_an_untouched_photograph_is_a_noop(self):
        """Nothing is written when the sole field is an untouched photo."""
        profile = self._profile()
        profile.location = "Elsewhere"
        profile.save(update_fields=["photograph"])
        row = UserProfile.objects.get(pk=profile.pk)
        self.assertNotEqual(row.location, "Elsewhere")

    def test_a_failed_upload_keeps_the_old_file(self):
        """If the new file cannot be stored, the old one survives."""
        profile = self._profile()
        storage, old = profile.photograph.storage, profile.photograph.name
        profile.photograph = SimpleUploadedFile("new.webp", b"new")
        with mock.patch.object(
            storage, "_save", side_effect=OSError("full")
        ):
            with self.captureOnCommitCallbacks(execute=True):
                with self.assertRaises(OSError):
                    profile.save()
        self.assertTrue(storage.exists(old))
        self.assertEqual(self._stored_name(profile), old)


class EraseOrphanPhotographsTests(TestCase):
    """The erase_orphan_photographs command removes unreferenced files."""

    def setUp(self):
        """Empty the in-memory storage, which outlives each test."""
        storage = UserProfile._meta.get_field("photograph").storage
        try:
            names = storage.listdir("profiles")[1]
        except FileNotFoundError:
            names = []
        for name in names:
            storage.delete(f"profiles/{name}")
        try:
            storage.delete("profiles/nested/deep/orphan.webp")
        except OSError:
            pass

    def _setup(self):
        """
        Store one referenced photograph and one orphan.

        Returns:
            tuple: The storage, the referenced name and the orphan name.
        """
        user = User.objects.create_user("keeper", password="x")
        profile = UserProfile.objects.get(user=user)
        profile.photograph.save("kept.webp", ContentFile(b"k"), save=True)
        storage = profile.photograph.storage
        orphan = storage.save("profiles/orphan.webp", ContentFile(b"o"))
        return storage, profile.photograph.name, orphan

    def _later(self):
        """
        Patch the command's clock two hours ahead, so files count as old.

        Returns:
            mock._patch: The started-by-caller patcher.
        """
        return mock.patch(
            "register.management.commands.erase_orphan_photographs"
            ".timezone.now",
            return_value=timezone.now() + timedelta(hours=2),
        )

    def test_a_fresh_orphan_is_not_erased(self):
        """An upload that may still be committing is left alone."""
        storage, kept, orphan = self._setup()
        out = StringIO()
        call_command("erase_orphan_photographs", "--erase", stdout=out)
        self.assertTrue(storage.exists(orphan))
        self.assertTrue(storage.exists(kept))
        self.assertIn("Erased 0 orphaned", out.getvalue())

    def test_an_empty_storage_is_a_no_op(self):
        """A missing profiles folder is not an error."""
        out = StringIO()
        call_command("erase_orphan_photographs", stdout=out)
        self.assertIn("Would erase 0 orphaned photograph(s).", out.getvalue())

    def test_the_default_only_lists(self):
        """Without --erase an old orphan is listed and left in place."""
        storage, kept, orphan = self._setup()
        out = StringIO()
        with self._later():
            call_command("erase_orphan_photographs", stdout=out)
        self.assertTrue(storage.exists(orphan))
        self.assertTrue(storage.exists(kept))
        self.assertIn(orphan, out.getvalue())
        self.assertIn("Would erase 1", out.getvalue())

    def test_erase_deletes_the_orphan_and_keeps_the_referenced_file(self):
        """Only the unreferenced file goes."""
        storage, kept, orphan = self._setup()
        out = StringIO()
        with self._later():
            call_command("erase_orphan_photographs", "--erase", stdout=out)
        self.assertFalse(storage.exists(orphan))
        self.assertTrue(storage.exists(kept))
        self.assertIn("Erased 1 orphaned", out.getvalue())

    def test_a_nested_orphan_is_found_and_erased(self):
        """Files in subdirectories of profiles/ are listed too."""
        storage, kept, orphan = self._setup()
        nested = storage.save(
            "profiles/nested/deep/orphan.webp", ContentFile(b"n")
        )
        out = StringIO()
        with self._later():
            call_command("erase_orphan_photographs", "--erase", stdout=out)
        self.assertFalse(storage.exists(nested))
        self.assertFalse(storage.exists(orphan))
        self.assertTrue(storage.exists(kept))
        self.assertIn("Erased 2 orphaned", out.getvalue())

    def test_erase_refuses_when_no_photograph_is_referenced(self):
        """An empty reference set looks like the wrong database."""
        storage = UserProfile._meta.get_field("photograph").storage
        orphan = storage.save("profiles/orphan.webp", ContentFile(b"o"))
        with self._later():
            with self.assertRaises(CommandError) as raised:
                call_command("erase_orphan_photographs", "--erase")
        self.assertIn("wrong database", str(raised.exception))
        self.assertTrue(storage.exists(orphan))


class EraseFileTests(TestCase):
    """_erase_file removes every version of one S3 key and nothing else."""

    def test_only_exact_key_versions_are_deleted(self):
        """A longer key sharing the prefix is left alone."""
        def version(key):
            return mock.Mock(object_key=key)

        wanted = [version("craftr/profiles/a.webp"),
                  version("craftr/profiles/a.webp")]
        other = version("craftr/profiles/a.webp.bak")
        storage = mock.Mock(spec=S3Storage)
        storage._normalize_name.return_value = "craftr/profiles/a.webp"
        storage.bucket.object_versions.filter.return_value = [
            wanted[0], other, wanted[1]
        ]
        _erase_file(storage, "profiles/a.webp")
        storage.bucket.object_versions.filter.assert_called_once_with(
            Prefix="craftr/profiles/a.webp"
        )
        for v in wanted:
            v.delete.assert_called_once_with()
        other.delete.assert_not_called()
        storage.delete.assert_not_called()

    def test_s3_errors_are_logged_not_raised(self):
        """A failing version listing is swallowed and logged."""
        storage = mock.Mock(spec=S3Storage)
        storage._normalize_name.return_value = "craftr/profiles/a.webp"
        storage.bucket.object_versions.filter.side_effect = OSError("no")
        with self.assertLogs("register.models", level="ERROR") as logs:
            _erase_file(storage, "profiles/a.webp")
        self.assertIn(
            "photograph_erase_failed key=craftr/profiles/a.webp",
            logs.output[0],
        )


class RegisterNextRedirectTests(TestCase):
    """The registration view only honours same-site 'next' targets."""

    def _register(self, next_url):
        """
        Post a valid registration carrying the given next value.

        Args:
            next_url (str): The value to send as the next field.

        Returns:
            HttpResponse: The view's response.
        """
        return self.client.post(
            reverse("register"),
            {
                "username": "redirector",
                "password1": "Sturdy-pass-123",
                "password2": "Sturdy-pass-123",
                "email": "r@example.com",
                "location": "Leeds",
                "experience": "Beginner",
                "next": next_url,
            },
        )

    def test_external_next_falls_back_to_the_default(self):
        """An off-site next goes to the account page instead."""
        response = self._register("https://evil.example/phish")
        self.assertRedirects(
            response, reverse("account"), fetch_redirect_response=False
        )

    def test_safe_relative_next_is_honoured(self):
        """A same-site path is followed."""
        response = self._register("/diary/")
        self.assertRedirects(
            response, "/diary/", fetch_redirect_response=False
        )

    def test_a_url_name_is_not_followed(self):
        """?next=logout is a URL name, not a path, so it is ignored."""
        response = self.client.post(
            reverse("register") + "?next=logout",
            {
                "username": "redirector",
                "password1": "Sturdy-pass-123",
                "password2": "Sturdy-pass-123",
                "email": "r@example.com",
                "location": "Leeds",
                "experience": "Beginner",
            },
        )
        self.assertRedirects(
            response, reverse("account"), fetch_redirect_response=False
        )

    def test_invalid_form_adds_no_error_toast(self):
        """Errors show inline only; no messages.error toast is queued."""
        response = self.client.post(
            reverse("register"),
            {
                "username": "mismatch",
                "password1": "Sturdy-pass-123",
                "password2": "Different-pass-456",
                "email": "m@example.com",
                "location": "Leeds",
                "experience": "Beginner",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["messages"]), [])


class UpdateProfileWithoutProfileTests(TestCase):
    """A user whose profile row was deleted can still open the page."""

    def test_missing_profile_is_recreated_not_a_500(self):
        """The admin allows deleting a profile; the page must survive."""
        user = User.objects.create_user("orphan", password="pw")
        self.client.force_login(user)
        UserProfile.objects.filter(user=user).delete()
        response = self.client.get(reverse("update_profile"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(UserProfile.objects.filter(user=user).exists())
