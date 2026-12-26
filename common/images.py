"""Versioned display copies for this project's filesystem media storage."""
import logging
import os
import shutil
import tempfile
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from django.conf import settings
from PIL import Image, ImageOps

log = logging.getLogger(__name__)

# Bounding boxes preserve the full frame, including text near the edges.
SIZES = {
    'avatar': {'thumbnail': (256, 256)},
    'child': {'thumbnail': (480, 480)},
    'region': {'thumbnail': (480, 640)},
    'photo': {'thumbnail': (480, 800), 'display': (1600, 2400)},
    'background': {'thumbnail': (480, 800), 'display': (1080, 2400)},
    'banner': {'thumbnail': (480, 480), 'display': (1080, 1600)},
}


def directory(name):
    key = sha256(name.encode()).hexdigest()
    return Path(settings.MEDIA_ROOT, 'optimized', key[:2], key)


def version(field):
    stat = os.stat(field.path)
    return f'v1-{stat.st_mtime_ns:x}-{stat.st_size:x}'


def image_fields(request, field, key='image'):
    """Keep the legacy URL intact. New clients can fall back during backfill."""
    if not field:
        return {key + '_url': ''}
    def absolute(url):
        return request.build_absolute_uri(url) if request else url

    fields = {key + '_url': absolute(field.url)}
    if not settings.OPTIMIZED_IMAGES:
        return fields
    try:
        rev = version(field)
    except OSError:
        return fields
    folder = directory(field.name) / rev
    for size in ('thumbnail', 'display'):
        path = folder / (size + '.webp')
        if path.is_file():
            url = field.storage.url(path.relative_to(settings.MEDIA_ROOT).as_posix())
        else:
            url = f'{field.url}?v={rev}'
        fields[f'{key}_{size}_url'] = absolute(url)
    return fields


def generate(field, kind):
    """Publish complete variants atomically. An interrupted job can resume."""
    rev = version(field)
    root = directory(field.name)
    dest = root / rev
    if dest.is_dir():
        return False
    root.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(root).free < 256 * 1024**2:
        raise OSError('Less than 256 MiB free on media volume')
    with tempfile.TemporaryDirectory(dir=root) as temp:
        with Image.open(field.path) as source:
            if source.width * source.height > 32_000_000 or getattr(source, 'is_animated', False):
                raise ValueError('Animated or oversized image, keeping original')
            source.draft('RGB', max(SIZES[kind].values()))
            image = ImageOps.exif_transpose(source)
            for size, bounds in SIZES[kind].items():
                copy = image.copy()
                copy.thumbnail(bounds, Image.Resampling.LANCZOS)
                buffer = BytesIO()
                copy.save(buffer, 'WEBP', quality=80 if size == 'thumbnail' else 86)
                if buffer.tell() < os.path.getsize(field.path):
                    (Path(temp) / (size + '.webp')).write_bytes(buffer.getbuffer())
        if version(field) != rev or dest.exists():
            return False
        os.rename(temp, dest)
    return True


def generate_safely(field, kind):
    try:
        return generate(field, kind)
    except Exception:
        log.warning('Could not optimize %s, keeping original', kind, exc_info=True)
        return None
