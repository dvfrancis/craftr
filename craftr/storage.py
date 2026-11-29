"""
Storage for uploaded images.

S3Storage applies AWS_S3_OBJECT_PARAMETERS to every upload, but the three
upload folders need different cache lifetimes, so this subclass sets them
per object (issue #146).
"""

from storages.backends.s3 import S3Storage

# Class and instructor images get a new, unique file name on each upload
# (AWS_S3_FILE_OVERWRITE is False), so a cached copy can never be stale and
# browsers may keep it for a year. The one way to defeat this is to replace
# an object in S3 by hand at the same key: a CloudFront invalidation never
# reaches a browser cache. To change an image, upload a new file instead.
LONG_CACHE = "max-age=31536000, public"
LONG_CACHE_FOLDERS = ("classes/", "instructors/")

# Without any Cache-Control, browsers apply heuristic freshness (about a
# tenth of the file's age), so an old photograph could stay cached for weeks
# after an erasure. no-cache makes the browser ask again on every use, and a
# deleted photograph then stops showing at once. The header is set at upload,
# so it covers objects saved after issue #146 only; older objects need a copy
# onto themselves with the new header.
NO_CACHE = "no-cache"
NO_CACHE_FOLDERS = ("profiles/",)


class MediaStorage(S3Storage):
    """
    S3 storage that sets a cache lifetime for each upload folder.

    Class and instructor images are event content that an administrator
    uploads, so they are cached for one year. Instructor photographs are
    published as part of the programme and are outside the visitor privacy
    policy. Profile photographs under ``profiles/`` are visitors' personal
    data, so browsers must check them again on every use: a long cache would
    keep a copy on the device after an erasure request.
    """

    def get_object_parameters(self, name):
        """
        Return the upload parameters for one object.

        Args:
            name (str): The full S3 key, which starts with AWS_LOCATION.

        Returns:
            dict: The parameters from settings, plus CacheControl for the
            class, instructor and profile folders.
        """
        params = super().get_object_parameters(name)
        prefix = self.location.rstrip("/") + "/" if self.location else ""
        relative = name[len(prefix):] if name.startswith(prefix) else name
        if relative.startswith(LONG_CACHE_FOLDERS):
            params["CacheControl"] = LONG_CACHE
        elif relative.startswith(NO_CACHE_FOLDERS):
            params["CacheControl"] = NO_CACHE
        return params
