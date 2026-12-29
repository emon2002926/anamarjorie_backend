import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase


def png(name='photo.png', color=(200, 150, 120)):
    buf = io.BytesIO()
    Image.new('RGB', (8, 8), color).save(buf, 'PNG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')


def recording(seconds, name='voice.m4a', content_type='audio/mp4'):
    """An MP4 file that says it lasts [seconds]; the length is behind the sound, as phones write it."""
    def part(kind, content):
        return (len(content) + 8).to_bytes(4) + kind + content

    header = bytes(12) + (1000).to_bytes(4) + round(seconds * 1000).to_bytes(4) + bytes(80)
    data = part(b'ftyp', b'M4A \0\0\0\0') + part(b'mdat', b'sound' * 9) + part(b'moov', part(b'mvhd', header))
    return SimpleUploadedFile(name, data, content_type=content_type)


def video(seconds, name='clip.mp4'):
    return recording(seconds, name, 'video/mp4')


class MediaTestCase(APITestCase):
    """APITestCase that writes uploads to a throwaway folder."""

    @classmethod
    def setUpClass(cls):
        cls._media = tempfile.mkdtemp()
        cls._override = override_settings(MEDIA_ROOT=cls._media)
        cls._override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._override.disable()
        shutil.rmtree(cls._media, ignore_errors=True)
