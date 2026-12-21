from io import BytesIO, StringIO
from pathlib import Path
from urllib.parse import urlsplit

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from PIL import Image

from common.images import directory, generate, image_fields
from common.testing import MediaTestCase
from content.models import Region, RegionPhoto


def upload(color):
    buf = BytesIO()
    image = Image.new('RGB', (1280, 720), color)
    image.save(buf, 'PNG')
    return SimpleUploadedFile('background.png', buf.getvalue(), 'image/png')


class ImageTests(MediaTestCase):
    def setUp(self):
        self.region = Region.objects.create(name='Europe')

    def test_webp_versions_and_removal(self):
        original = upload('red')
        data = original.read()
        original.seek(0)
        with self.captureOnCommitCallbacks(execute=True):
            row = RegionPhoto.objects.create(region=self.region, position=1, image=original)
        fields = image_fields(None, row.image)
        self.assertEqual(fields['image_url'], row.image.url)
        self.assertEqual(Path(row.image.path).read_bytes(), data)
        for key, width in [('thumbnail', 480), ('display', 1080)]:
            url = fields[f'image_{key}_url']
            self.assertTrue(url.endswith('.webp'))
            response = self.client.get(url)
            self.assertEqual(response['Content-Type'], 'image/webp')
            self.assertIn('private', response['Cache-Control'])
            with Image.open(BytesIO(b''.join(response.streaming_content))) as image:
                self.assertEqual(image.format, 'WEBP')
                self.assertEqual(image.width, width)
        with self.captureOnCommitCallbacks(execute=True):
            row.image.delete(save=False)
            row.image = upload('blue')
            row.save()
        new = image_fields(None, row.image)
        self.assertNotEqual(fields['image_thumbnail_url'], new['image_thumbnail_url'])
        self.assertEqual(self.client.get(fields['image_thumbnail_url']).status_code, 404)
        folder = directory(row.image.name)
        with self.captureOnCommitCallbacks(execute=True):
            row.image.delete(save=False)
            row.delete()
        self.assertFalse(folder.exists())

    def test_backfill_and_rollback(self):
        row = RegionPhoto.objects.create(region=self.region, position=1, image=upload('green'))
        before = image_fields(None, row.image)
        self.assertEqual(urlsplit(before['image_display_url']).path, row.image.url)
        out = StringIO()
        call_command('optimize_images', limit=1, stdout=out)
        self.assertIn('processed: 1', out.getvalue())
        self.assertFalse(generate(row.image, 'background'))
        self.assertTrue(image_fields(None, row.image)['image_display_url'].endswith('.webp'))
        with override_settings(OPTIMIZED_IMAGES=False):
            self.assertEqual(image_fields(None, row.image), {'image_url': row.image.url})

    def test_small_cover_uses_original_when_smaller(self):
        from common.testing import png
        self.region.cover_image = png()
        self.region.save()
        generate(self.region.cover_image, 'region')
        url = image_fields(None, self.region.cover_image)['image_thumbnail_url']
        if url.endswith('.webp'):
            with Image.open(BytesIO(b''.join(self.client.get(url).streaming_content))) as im:
                self.assertEqual(im.size, (8, 8))
        else:
            self.assertEqual(urlsplit(url).path, self.region.cover_image.url)
