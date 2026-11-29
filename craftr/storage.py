"""
Storage for uploaded images.

S3Storage applies AWS_S3_OBJECT_PARAMETERS to every upload, but the three
upload folders need different cache lifetimes, so this subclass sets them
per object (issue #146).
"""

from storages.backends.s3 import S3Storage

# Class and instructor images get a new, unique file name on each upload, so
# a cached copy can never be stale and browsers may keep it for a year.
LONG_CACHE = "max-age=31536000, public"
LONG_CACHE_FOLDERS = ("classes/", "instructors/")


class MediaStorage(S3Storage):
    """
    S3 storage that caches class and instructor images for one year.

    Profile photographs under ``profiles/`` keep no Cache-Control header on
    purpose. They are personal data, and a long browser cache would keep a
    copy on the visitor's device after an erasure request.
    """

    def get_object_parameters(self, name):
        """
        Return the upload parameters for one object.

        Args:
            name (str): The full S3 key, which starts with AWS_LOCATION.

        Returns:
            dict: The parameters from settings, plus CacheControl for the
            class and instructor folders.
        """
        params = super().get_object_parameters(name)
        prefix = self.location.rstrip("/") + "/" if self.location else ""
        relative = name[len(prefix):] if name.startswith(prefix) else name
        if relative.startswith(LONG_CACHE_FOLDERS):
            params["CacheControl"] = LONG_CACHE
        return params
