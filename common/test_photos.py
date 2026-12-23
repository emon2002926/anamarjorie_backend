"""Photos lose their location, keep their looks, and damaged ones are refused."""

import io
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from PIL import Image, ImageChops, ImageOps

from accounts.models import User
from diary.models import DiaryEntry, EntryMedia

from .photos import without_details
from .testing import MediaTestCase

XMP = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><exif:GPSLatitude>40,26.77N</exif:GPSLatitude></x:xmpmeta>'
PLACE = {1: 'N', 2: (40.0, 26.0, 46.0), 3: 'W', 4: (79.0, 58.0, 56.0)}
SAID = 'SECRET-PHONE'


def photo(kind='JPEG', turn=6, size=(64, 32), **options):
    """A picture with a place, a device and a direction, like one from a phone."""
    image = Image.linear_gradient('L').resize(size).convert('RGB')
    image.putpixel((0, 0), (255, 0, 0))
    exif = Image.Exif()
    exif[0x0110] = SAID
    exif[0x0112] = turn
    exif.get_ifd(0x8825).update(PLACE)
    out = io.BytesIO()
    if kind in ('JPEG', 'WEBP'):
        options['xmp'] = XMP
    image.save(out, kind, exif=exif, **options)
    return out.getvalue()


class PhotoTests(MediaTestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'long-pass-91')
        self.client.force_authenticate(self.user)

    def assertClean(self, data, turn):
        self.assertNotIn(SAID.encode(), data)
        self.assertNotIn(b'GPSLatitude', data)
        with Image.open(io.BytesIO(data)) as image:
            exif = image.getexif()
            self.assertFalse(exif.get_ifd(0x8825))
            self.assertEqual(exif.get(0x0112, 1), turn)

    def assertSamePicture(self, first, second):
        a, b = (ImageOps.exif_transpose(Image.open(io.BytesIO(d))).convert('RGB') for d in (first, second))
        self.assertEqual(a.size, b.size)
        self.assertIsNone(ImageChops.difference(a, b).getbbox())

    def test_every_type_loses_its_details_but_not_its_picture(self):
        cases = [
            ('JPEG', {}), ('JPEG', {'progressive': True, 'size': (900, 700)}), ('JPEG', {'icc_profile': b'colors' * 40}),
            ('PNG', {}), ('WEBP', {'lossless': True}), ('WEBP', {'quality': 60}),
        ]
        for kind, options in cases:
            for turn in (1, 6):
                with self.subTest(kind=kind, turn=turn, options=list(options)):
                    before = photo(kind, turn, **options)
                    self.assertIn(SAID.encode(), before)
                    after = without_details(before)
                    self.assertClean(after, turn)
                    self.assertSamePicture(before, after)
                    self.assertEqual(without_details(after), after)
                    if 'icc_profile' in options:
                        self.assertEqual(Image.open(io.BytesIO(after)).info['icc_profile'], options['icc_profile'])

    def test_a_second_picture_inside_the_file_is_dropped(self):
        out = io.BytesIO()
        first, second = (Image.open(io.BytesIO(photo())) for _ in range(2))
        first.save(out, 'MPO', save_all=True, append_images=[second], exif=first.getexif())
        after = without_details(out.getvalue())
        self.assertClean(after, 6)
        self.assertEqual(after.count(b'\xff\xd8\xff'), 1)

    def upload(self, data, name='IMG_1.jpg', content_type='image/jpeg'):
        return self.client.post(
            '/api/v1/entries/2026-12-01/media',
            {'kind': 'photo', 'file': SimpleUploadedFile(name, data, content_type)}, format='multipart',
        )

    def test_an_uploaded_photo_is_stored_without_its_place(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.upload(photo(size=(900, 700))).status_code, 201)
        self.client.post('/api/v1/me/avatar', {
            'image': SimpleUploadedFile('me.jpg', photo(), 'image/jpeg'),
        }, format='multipart')
        self.user.refresh_from_db()
        self.assertClean(Path(self.user.avatar.path).read_bytes(), 6)
        stored = Path(EntryMedia.objects.get().file.path)
        self.assertClean(stored.read_bytes(), 6)
        small = list(Path(settings.MEDIA_ROOT, 'optimized').rglob('*.webp'))
        self.assertTrue(small)
        for path in small:
            self.assertClean(path.read_bytes(), 1)

    def test_the_file_name_follows_the_real_type(self):
        self.upload(photo('PNG'), name='page.html')
        self.assertTrue(EntryMedia.objects.get().file.name.endswith('.png'))
        EntryMedia.objects.all().delete()
        self.upload(photo('TIFF'), name='scan.tiff', content_type='image/tiff')
        media = EntryMedia.objects.get()
        self.assertTrue(media.file.name.endswith('.jpg'))
        self.assertClean(Path(media.file.path).read_bytes(), 1)

    def test_damaged_photos_get_a_clear_answer(self):
        good = photo(size=(900, 700))
        for data in (good[:len(good) // 2], b'not a photo', photo('PNG')[:-40], b'\xff\xd8\xff\xe1', good[:20]):
            res = self.upload(data)
            self.assertEqual(res.status_code, 400)
            self.assertEqual(res.data['message'], "This photo can't be used. Please choose another one.")
            res = self.client.post('/api/v1/me/avatar', {
                'image': SimpleUploadedFile('me.jpg', data, 'image/jpeg'),
            }, format='multipart')
            self.assertEqual(res.status_code, 400)
        self.assertFalse(DiaryEntry.objects.exists())

    def test_photos_already_stored_are_cleaned_once(self):
        entry = DiaryEntry.objects.create(user=self.user, date='2026-12-01')
        with self.captureOnCommitCallbacks(execute=True):
            media = EntryMedia.objects.create(
                entry=entry, kind='photo', file=ContentFile(photo(size=(900, 700)), 'old.jpg'))
            voice = EntryMedia.objects.create(entry=entry, kind='audio', file=ContentFile(b'sound', 'a.m4a'))
        out = io.StringIO()
        call_command('clean_photos', stdout=out)
        self.assertIn('Photos cleaned: 1, already clean: 0, failed: 0', out.getvalue())
        self.assertClean(Path(media.file.path).read_bytes(), 6)
        self.assertEqual(Path(voice.file.path).read_bytes(), b'sound')
        url = self.client.get('/api/v1/entries/2026-12-01').data['data']['media'][0]['photo_thumbnail_url']
        self.assertIn('/optimized/', url)
        out = io.StringIO()
        call_command('clean_photos', stdout=out)
        self.assertIn('Photos cleaned: 0, already clean: 1, failed: 0', out.getvalue())
