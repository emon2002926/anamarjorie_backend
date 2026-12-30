"""Uploaded photos: they must open, and they must not tell where they were taken.

Phones write the GPS position, the time and the device into every photo. JPEG, PNG
and WebP files are cleaned by leaving those parts out, so the picture itself stays
exactly the same. Only the note that says which way is up is kept.

Backgrounds and banners are also made small before they are stored: see compressed.
"""

import re
from io import BytesIO
from pathlib import Path
from zlib import crc32

from django.core.files.base import ContentFile
from PIL import Image, ImageOps
from rest_framework.exceptions import ValidationError

from .images import QUALITY, SIZES, display_size

BAD_PHOTO = "This photo can't be used. Please choose another one."

# A bigger picture would take too much of the server's memory to open.
MAX_PIXELS = 64_000_000

EXTENSIONS = {
    'JPEG': ('.jpg', '.jpeg'), 'PNG': ('.png',), 'WEBP': ('.webp',),
    'GIF': ('.gif',), 'BMP': ('.bmp',),
}
ORIENTATION = 0x0112
EXIF = b'Exif\x00\x00'


def clean_upload(upload):
    """[upload] as a file that is safe to store. Raises ValidationError if it is not a photo."""
    try:
        upload.seek(0)
        data, kind = _cleaned(upload.read())
    except Exception as exc:  # Pillow has many ways to say that a file is damaged
        raise ValidationError({'detail': BAD_PHOTO}) from exc
    # The name follows the real type, so a photo is never served as something else.
    name = Path(upload.name or 'photo')
    allowed = EXTENSIONS[kind]
    suffix = name.suffix if name.suffix.lower() in allowed else allowed[0]
    return ContentFile(data, name=f'{name.stem or "photo"}{suffix}')


def compressed(upload, kind):
    """[upload] as a small file for a whole screen: upright, not bigger than a phone shows,
    as WebP. Only this is stored, not what was sent. [kind] is one of images.COMPRESSED."""
    clean = clean_upload(upload)
    try:
        with Image.open(clean) as source:
            source.draft('RGB', (max(SIZES[kind]['display']),) * 2)  # opens a big JPEG faster
            image = ImageOps.exif_transpose(source)
        # The colours of a print or a grey picture say nothing about an RGB file.
        colors = image.info.get('icc_profile') if image.mode in ('RGB', 'RGBA', 'P') else None
        if image.mode not in ('RGB', 'RGBA'):
            image = image.convert('RGBA' if image.has_transparency_data else 'RGB')
        size = display_size(image.size, kind)
        is_smaller = size != image.size
        if is_smaller:
            image = image.resize(size, Image.Resampling.LANCZOS, reducing_gap=3)
        out = BytesIO()
        image.save(out, 'WEBP', quality=QUALITY, icc_profile=colors or b'', exif=b'')
    except Exception as exc:
        raise ValidationError({'detail': BAD_PHOTO}) from exc
    if not is_smaller and out.tell() >= clean.size:
        clean.seek(0)
        return clean  # compressed well already
    return ContentFile(out.getvalue(), name=f'{Path(clean.name).stem}.webp')


def without_details(data):
    """The photo file [data] without its location, time and device."""
    with Image.open(BytesIO(data)) as image:
        kind, turn = image.format, image.getexif().get(ORIENTATION, 1)
    strip = {'JPEG': _strip_jpeg, 'MPO': _strip_jpeg, 'PNG': _strip_png, 'WEBP': _strip_webp}.get(kind)
    return strip(data, _exif(turn)) if strip else data


def _cleaned(data):
    with Image.open(BytesIO(data)) as image:
        kind = image.format
        image.draft('RGB', (1, 1))  # a JPEG is read in full, but opened small
        if image.width * image.height > MAX_PIXELS:
            raise ValueError('Too many pixels')
        image.load()
        if kind not in EXTENSIONS and kind != 'MPO':
            # Rare types (TIFF, AVIF…) are stored as a normal JPEG.
            out = BytesIO()
            ImageOps.exif_transpose(image).convert('RGB').save(out, 'JPEG', quality=92, exif=b'')
            return out.getvalue(), 'JPEG'
    return without_details(data), 'JPEG' if kind == 'MPO' else kind


def _exif(turn):
    if turn not in range(2, 9):
        return b''
    exif = Image.Exif()
    exif[ORIENTATION] = turn
    return exif.tobytes()


def _strip_jpeg(data, exif):
    out = bytearray(b'\xff\xd8')
    if exif:
        out += b'\xff\xe1' + (len(exif) + 2).to_bytes(2) + exif
    pos = 2
    while pos < len(data):
        while data[pos + 1] == 0xFF:  # padding
            pos += 1
        marker = data[pos + 1]
        if marker == 0xD9:
            break  # a second picture (depth, HDR) after the end has its own details
        end = pos + 2 + int.from_bytes(data[pos + 2:pos + 4])
        content = data[pos + 4:end]
        if marker == 0xDA:  # the picture itself runs until the next real marker
            following = re.compile(rb'\xff[^\x00\xd0-\xd7\xff]').search(data, end)
            end = following.start() if following else len(data)
        details = 0xE1 <= marker <= 0xEF or marker == 0xFE
        colors = content.startswith((b'ICC_PROFILE\x00', b'Adobe'))
        if not details or colors:
            out += data[pos:end]
        pos = end
    return bytes(out + b'\xff\xd9')


def _strip_png(data, exif):
    out, pos = bytearray(data[:8]), 8
    while pos < len(data):
        end = pos + 12 + int.from_bytes(data[pos:pos + 4])
        name = data[pos + 4:pos + 8]
        if name not in (b'eXIf', b'tEXt', b'zTXt', b'iTXt', b'tIME'):
            out += data[pos:end]
        if name == b'IHDR' and exif:
            out += _png_chunk(b'eXIf', exif.removeprefix(EXIF))
        if name == b'IEND':
            break
        pos = end
    return bytes(out)


def _png_chunk(name, content):
    return len(content).to_bytes(4) + name + content + crc32(name + content).to_bytes(4)


def _strip_webp(data, exif):
    chunks, pos = bytearray(), 12
    while pos + 8 <= len(data):
        size = int.from_bytes(data[pos + 4:pos + 8], 'little')
        end = pos + 8 + size + size % 2
        name = data[pos:pos + 4]
        if name == b'VP8X':
            flags = data[pos + 8] & ~0b1100 | (0b1000 if exif else 0)
            chunks += data[pos:pos + 8] + bytes([flags]) + data[pos + 9:end]
        elif name not in (b'EXIF', b'XMP '):
            chunks += data[pos:end]
        pos = end
    if exif:
        content = exif.removeprefix(EXIF)
        chunks += b'EXIF' + len(content).to_bytes(4, 'little') + content + b'\x00' * (len(content) % 2)
    return b'RIFF' + (len(chunks) + 4).to_bytes(4, 'little') + b'WEBP' + bytes(chunks)
