"""Tests for the per-folder cache lifetime of uploaded images."""

from django.test import SimpleTestCase

from craftr.storage import LONG_CACHE, NO_CACHE, MediaStorage


class MediaStorageTests(SimpleTestCase):
    """Cover which upload folders get a one-year Cache-Control."""

    def setUp(self):
        """Build a storage with the production folder name."""
        self.storage = MediaStorage(location="craftr", object_parameters={})

    def test_class_and_instructor_images_are_cached(self):
        """Both public image folders get the long lifetime."""
        for key in ("craftr/classes/a.webp", "craftr/instructors/b.webp"):
            with self.subTest(key=key):
                params = self.storage.get_object_parameters(key)
                self.assertEqual(params["CacheControl"], LONG_CACHE)

    def test_profile_photographs_are_checked_on_every_use(self):
        """Personal photographs are never held fresh in a browser."""
        params = self.storage.get_object_parameters("craftr/profiles/c.webp")
        self.assertEqual(params["CacheControl"], NO_CACHE)

    def test_folder_name_outside_the_location_is_not_matched(self):
        """Only the folder directly under AWS_LOCATION counts."""
        params = self.storage.get_object_parameters(
            "craftr/other/classes/d.webp"
        )
        self.assertNotIn("CacheControl", params)

    def test_settings_parameters_are_not_changed(self):
        """The shared settings dictionary is never modified in place."""
        shared = {"ServerSideEncryption": "AES256"}
        storage = MediaStorage(location="craftr", object_parameters=shared)
        params = storage.get_object_parameters("craftr/classes/a.webp")
        self.assertEqual(params["ServerSideEncryption"], "AES256")
        self.assertEqual(shared, {"ServerSideEncryption": "AES256"})
