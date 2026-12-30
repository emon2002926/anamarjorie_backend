"""Versioned display copies for this project's filesystem media storage."""
import logging
import math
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
    'background': {'thumbnail': (480, 800), 'display': (1290, 2796)},
    'banner': {'thumbnail': (480, 480), 'display': (1080, 1600)},
}

# These fill the whole screen, and what does not fit is cut off. So the display copy
# covers its box: made to fit into it, a wide photo would be a third as sharp.
COVERING = {'background'}

# Made this small before they are stored (see photos.compressed), so the file itself
# is what the app shows. 85 looks like 90 and is a fifth to a third smaller.
COMPRESSED = {'background', 'banner'}
QUALITY = 85


def directory(name):
    key = sha256(name.encode()).hexdigest()
    return Path(settings.MEDIA_ROOT, 'optimized', key[:2], key)


def display_size(size, kind):
    """The size to show a picture of [size] in; never bigger than it is."""
    box = SIZES[kind]['display']
    fit = max if kind in COVERING else min
    scale = min(1, fit(box[0] / size[0], box[1] / size[1]))
    # Rounded first: 2796.0000001 is not 2797.
    return tuple(math.ceil(round(side * scale, 6)) for side in size)


def version(field):
    stat = os.stat(field.path)
    # v2: backgrounds have bigger copies since December 2026.
    kind = 'v2' if field.name.startswith(('regions/photos/', 'regions/inspirations/', 'backgrounds/')) else 'v1'
    return f'{kind}-{stat.st_mtime_ns:x}-{stat.st_size:x}'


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
                if size == 'display':
                    bounds = display_size(image.size, kind)
                    if kind in COMPRESSED and source.format == 'WEBP' and bounds == image.size:
                        continue  # it was made for the screen before it was stored
                copy = image.copy()
                copy.thumbnail(bounds, Image.Resampling.LANCZOS)
                buffer = BytesIO()
                copy.save(buffer, 'WEBP', quality=80 if size == 'thumbnail' else QUALITY if kind in COMPRESSED else 86)
                if buffer.tell() < os.path.getsize(field.path):
                    (Path(temp) / (size + '.webp')).write_bytes(buffer.getbuffer())
        if version(field) != rev or dest.exists():
            return False
        os.rename(temp, dest)
        for other in root.iterdir():  # copies of an earlier version
            if other.name[:3] in ('v1-', 'v2-') and other != dest:
                shutil.rmtree(other, ignore_errors=True)
    return True


def generate_safely(field, kind):
    try:
        return generate(field, kind)
    except Exception:
        log.warning('Could not optimize %s, keeping original', kind, exc_info=True)
        return None
