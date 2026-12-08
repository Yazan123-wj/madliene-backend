import posixpath
import uuid
from urllib.parse import urlsplit

from django.conf import settings
from django.core.files.storage import default_storage
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from config.exceptions import DomainError

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_SIDE = 8000
EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


def media_url(field_file):
    """The path the panel and the storefront use for a stored image, or an empty string."""
    return field_file.url if field_file else ""


def store_upload(upload):
    """Checks that an upload really is a photo, stores it, and returns its media path."""
    if upload.size > MAX_UPLOAD_BYTES:
        raise DomainError("That file is larger than 8 MB.", field="file", code="too_large")
    try:
        with Image.open(upload) as image:
            image_format = image.format
            width, height = image.size
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise DomainError(
            "That file is not a photo this panel can read.", field="file", code="invalid_image"
        ) from exc
    extension = EXTENSIONS.get(image_format)
    if extension is None:
        raise DomainError("Upload a JPEG, PNG or WebP photo.", field="file", code="invalid_image")
    if width > MAX_IMAGE_SIDE or height > MAX_IMAGE_SIDE:
        raise DomainError(
            "That photo is larger than 8000 pixels on one side.", field="file", code="too_large"
        )
    upload.seek(0)
    name = f"uploads/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.{extension}"
    saved = default_storage.save(name, upload)
    return default_storage.url(saved)


def stored_name(value, *, field="image"):
    """Turns a media path sent by the panel back into a storage name.

    Only files that already exist under the media folder are accepted, so a
    request cannot point a record at an arbitrary path or another website.
    """
    path = urlsplit(str(value or "").strip()).path
    if not path:
        return ""
    prefix = settings.MEDIA_URL
    if not path.startswith(prefix):
        raise DomainError("Upload the photo again.", field=field, code="invalid_image")
    name = posixpath.normpath(path[len(prefix) :])
    if name.startswith(("/", "..")) or name in {"", "."}:
        raise DomainError("Upload the photo again.", field=field, code="invalid_image")
    if not default_storage.exists(name):
        raise DomainError("That photo could not be found. Upload it again.", field=field, code="not_found")
    return name
