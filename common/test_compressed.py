"""Backgrounds and banners are made small before they are stored; what was sent is not kept."""

import io
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, ImageCms
from rest_framework.exceptions import ValidationError

from accounts.models import User
from common.images import directory
from common.photos import compressed
from common.testing import MediaTestCase
from content.models import DailyQuote, InspirationPhoto, Region, RegionPhoto


def picture(size, kind='PNG', turn=None, mode='RGB', **options):
    """Something with soft and sharp parts, like a painting."""
    image = Image.radial_gradient('L').resize(size)
    grain = Image.effect_noise((size[0] // 4, size[1] // 4), 30).resize(size)
    image = Image.merge('RGB', (image, grain, Image.linear_gradient('L').resize(size))).convert(mode)
    if turn:
        exif = Image.Exif()
        exif[0x0112] = turn
        options['exif'] = exif
    out = io.BytesIO()
    image.save(out, kind, **options)
    return SimpleUploadedFile(f'day.{kind.lower()}', out.getvalue(), f'image/{kind.lower()}')


def opened(file):
    file.seek(0)
    return Image.open(io.BytesIO(file.read()))


class CompressedTests(MediaTestCase):
    def test_a_big_photo_becomes_a_small_file_for_the_whole_screen(self):
        for size, kind, expected in [
            ((2000, 4000), 'PNG', (1398, 2796)), ((4000, 3000), 'JPEG', (3728, 2796)), ((1290, 2796), 'PNG', (1290, 2796)),
        ]:
            with self.subTest(size=size):
                upload = picture(size, kind, **({'quality': 100, 'subsampling': 0} if kind == 'JPEG' else {}))
                small = compressed(upload, 'background')
                self.assertEqual((opened(small).format, opened(small).size), ('WEBP', expected))
                self.assertEqual(small.name, 'day.webp')
                self.assertLess(small.size, upload.size / 2)

    def test_it_is_never_made_bigger(self):
        self.assertEqual(opened(compressed(picture((600, 1200)), 'background')).size, (600, 1200))

    def test_a_banner_fits_into_its_place(self):
        self.assertEqual(opened(compressed(picture((3000, 1000)), 'banner')).size, (1080, 360))

    def test_a_turned_photo_is_stored_upright(self):
        small = opened(compressed(picture((3000, 1500), 'JPEG', turn=6), 'background'))
        self.assertEqual(small.size, (1398, 2796))
        self.assertEqual(small.getexif().get(0x0112, 1), 1)

    def test_a_photo_that_is_small_already_is_kept_as_it_is(self):
        tiny = picture((600, 1200), 'WEBP', quality=20)
        data = tiny.read()
        kept = compressed(tiny, 'background')
        self.assertEqual((kept.name, kept.read()), ('day.webp', data))

    def test_special_kinds_of_pictures(self):
        colors = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
        self.assertEqual(opened(compressed(picture((1500, 3000), icc_profile=colors), 'background')).info['icc_profile'], colors)
        for mode, kind in [('RGBA', 'PNG'), ('P', 'PNG'), ('L', 'PNG'), ('CMYK', 'JPEG')]:
            with self.subTest(mode=mode):
                small = opened(compressed(picture((1500, 3000), kind, mode=mode), 'background'))
                small.load()
                self.assertEqual((small.format, small.size), ('WEBP', (1398, 2796)))

    def test_forty_megapixels_work_and_damaged_files_do_not(self):
        self.assertEqual(opened(compressed(picture((5000, 8000), 'JPEG'), 'background')).size, (1748, 2796))
        whole = picture((900, 1800)).read()
        for data in (whole[:len(whole) // 2], b'not a photo'):
            with self.assertRaises(ValidationError):
                compressed(SimpleUploadedFile('a.png', data, 'image/png'), 'background')


class StoredTests(MediaTestCase):
    """What is on the disk after an upload."""

    def setUp(self):
        self.region = Region.objects.create(name='Europe')
        self.admin = User.objects.create_superuser('boss@example.com', 'long-pass-91')
        self.client.force_authenticate(self.admin)

    def put(self, url, size=(2000, 4000)):
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.put(f'/api/admin/{url}', {'image': picture(size)}, format='multipart')
        self.assertEqual(res.status_code, 200, res.content)
        return res

    def files(self):
        root = Path(settings.MEDIA_ROOT)
        return sorted(p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file())

    def test_only_the_small_file_and_its_thumbnail_are_stored(self):
        for folder, model in [('photos', RegionPhoto), ('inspiration-photos', InspirationPhoto)]:
            with self.subTest(folder=folder):
                url = f'regions/{self.region.id}/{folder}/5'
                self.put(url)
                first = model.objects.get().image.name
                stored = self.files()
                self.assertEqual(len(stored), 2, stored)
                self.assertTrue(first.endswith('.webp'))
                self.assertIn(first, stored)
                self.assertTrue(any(f.endswith('/thumbnail.webp') for f in stored))

                photo = self.client.get(f'/api/admin/regions/{self.region.id}/{folder}').json()['photos'][0]
                self.assertIn(f'/media/{first}?v=', photo['image_display_url'])
                self.assertIn('/optimized/', photo['image_thumbnail_url'])

                old = directory(first)
                self.put(url, (1500, 3200))
                self.assertEqual(len(self.files()), 2)
                with self.captureOnCommitCallbacks(execute=True):
                    self.client.delete(f'/api/admin/{url}')
                self.assertEqual(self.files(), [])
                self.assertFalse(old.exists())

    def test_the_banner_is_small_too(self):
        self.put('inspirations/5', (3000, 1000))
        with Image.open(DailyQuote.objects.get().image.path) as image:
            self.assertEqual((image.format, image.size), ('WEBP', (1080, 360)))

    def test_what_did_not_come_through_the_panel_still_gets_a_small_copy(self):
        with self.captureOnCommitCallbacks(execute=True):
            row = RegionPhoto.objects.create(region=self.region, position=1, image=picture((2000, 4000)))
        [copy] = directory(row.image.name).glob('*/display.webp')
        self.assertLess(copy.stat().st_size, row.image.size / 2)
