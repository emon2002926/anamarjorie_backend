"""Nobody can guess the address of a user's file, and the server is safe without settings."""

import os
import re
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import SimpleTestCase

from accounts.models import User
from common.images import directory, generate, image_fields
from common.private_names import rename_all
from common.testing import MediaTestCase, png
from common.test_compressed import picture
from diary.models import DiaryEntry, EntryMedia, UserBackground

SECRET = r'[\w-]{22}'


class PrivateNameTests(MediaTestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'long-pass-91')

    def test_new_files_get_a_name_nobody_can_guess(self):
        self.client.force_authenticate(self.user)
        names = []
        for _ in range(2):
            res = self.client.post('/api/v1/me/avatar', {'image': png('scaled_1000000022.png')}, format='multipart')
            self.assertEqual(res.status_code, 200)
            self.user.refresh_from_db()
            self.assertRegex(self.user.avatar.name, rf'^avatars/{SECRET}\.png$')
            names.append(self.user.avatar.name)
        self.assertEqual([default_storage.exists(name) for name in names], [False, True])
        own = UserBackground.objects.create(user=self.user, position=1, image=png('scaled_1.png'))
        self.assertRegex(own.image.name, rf'^backgrounds/\d{{4}}/\d\d/{SECRET}\.png$')

    def test_files_from_before_are_renamed(self):
        old = default_storage.save('avatars/scaled_1000000022.jpg', ContentFile(picture((900, 900), 'JPEG').read()))
        lost = User.objects.create_user('bea@example.com', 'long-pass-91')
        User.objects.filter(pk=self.user.pk).update(avatar=old)
        User.objects.filter(pk=lost.pk).update(avatar='avatars/gone.jpg')
        self.user.refresh_from_db()
        data = Path(self.user.avatar.path).read_bytes()
        generate(self.user.avatar, 'avatar')

        with self.captureOnCommitCallbacks() as finish:
            rename_all(User, 'avatar')
        self.user.refresh_from_db()
        # Until the new names are saved both work, so nothing is lost if saving fails.
        self.assertTrue(default_storage.exists(old))
        self.assertEqual(Path(self.user.avatar.path).read_bytes(), data)
        for step in finish:
            step()
        self.assertRegex(self.user.avatar.name, rf'^avatars/{SECRET}\.jpg$')
        self.assertEqual(self.client.get(f'/media/{old}').status_code, 404)
        self.assertEqual(self.client.get(self.user.avatar.url).status_code, 200)
        self.assertFalse(directory(old).exists())
        self.assertIn('/optimized/', image_fields(None, self.user.avatar)['image_thumbnail_url'])
        lost.refresh_from_db()
        self.assertEqual(lost.avatar.name, 'avatars/gone.jpg')

    def test_diary_files_stay_in_their_month(self):
        entry = DiaryEntry.objects.create(user=self.user, date='2026-12-01')
        media = EntryMedia.objects.create(entry=entry, kind='audio', file=ContentFile(b'sound', 'a.m4a'))
        old = default_storage.save('entries/2026/11/voice.M4A', ContentFile(b'words'))
        EntryMedia.objects.filter(pk=media.pk).update(file=old)
        with self.captureOnCommitCallbacks(execute=True):
            rename_all(EntryMedia, 'file')
        media.refresh_from_db()
        self.assertRegex(media.file.name, rf'^entries/2026/11/{SECRET}\.m4a$')
        self.assertEqual(Path(media.file.path).read_bytes(), b'words')


class SafeSettingsTests(SimpleTestCase):
    def start(self, code='', **env):
        """Loads the settings like a server does. Empty values hide those of a .env file."""
        return subprocess.run(
            [sys.executable, '-c', f'from django.conf import settings as s; s.DEBUG; {code}'],
            env={'PATH': os.environ['PATH'], 'DJANGO_SETTINGS_MODULE': 'core.settings',
                 'DEBUG': '', 'SECRET_KEY': '', **env},
            cwd=settings.BASE_DIR, capture_output=True, text=True,
        )

    def test_a_server_without_a_secret_does_not_start(self):
        for env in ({}, {'DEBUG': 'False'}, {'SECRET_KEY': 'change-me'}):
            with self.subTest(env=env):
                run = self.start(**env)
                self.assertNotEqual(run.returncode, 0)
                self.assertTrue(re.search('Set SECRET_KEY to a long random value', run.stderr), run.stderr)

    def test_a_server_is_safe_unless_asked_otherwise(self):
        show = 'print(s.DEBUG, s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, s.SECURE_HSTS_SECONDS > 0)'
        self.assertEqual(self.start(show, SECRET_KEY='a-real-one').stdout.strip(), 'False True True True')
        self.assertEqual(self.start(show, DEBUG='True').stdout.strip(), 'True False False False')
