"""The storage of a plan: what is used, and what no longer fits."""

import datetime as dt

from django.test import override_settings

from accounts.models import Child, Plan, User
from common.testing import MediaTestCase, png, recording, video

from .models import DiaryEntry, EntryMedia

API = '/api/v1'
GB = 1024**3


class StorageTests(MediaTestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'long-pass-91', plan=Plan.SILVER)
        self.mia, self.leo = (
            Child.objects.create(user=self.user, name=name, order=i) for i, name in enumerate(('Mia', 'Leo'))
        )
        self.client.force_authenticate(self.user)

    def keep(self, size, child=None, day=1):
        """A file from an earlier day that takes [size] bytes."""
        child = child or self.mia
        entry, _ = DiaryEntry.objects.get_or_create(user=child.user, child=child, date=dt.date(2026, 1, day))
        return EntryMedia.objects.create(entry=entry, kind='photo', file=f'entries/{child.id}-{day}', size=size)

    def storage(self):
        return self.client.get(f'{API}/me').json()['data']['storage']

    def add(self, file, kind='photo', day='2026-02-01', **headers):
        return self.client.post(
            f'{API}/entries/{day}/media', {'kind': kind, 'file': file, 'seconds': '5'}, format='multipart', **headers,
        )

    def test_what_is_used_counts_all_children_but_nobody_else(self):
        self.assertEqual(self.storage(), {'used': 0, 'total': 20 * GB})
        self.keep(3 * GB)
        self.keep(2 * GB, self.leo)
        self.keep(None, day=2)  # not measured yet
        other = User.objects.create_user('eva@example.com', 'long-pass-91')
        self.keep(GB, Child.objects.create(user=other, name='Tom', order=0))
        self.assertEqual(self.storage(), {'used': 5 * GB, 'total': 20 * GB})

    def test_every_change_says_what_is_used_now(self):
        photo = png()
        added = self.add(photo).json()['data']
        self.assertEqual(added['storage'], {'used': photo.size, 'total': 20 * GB})
        removed = self.client.delete(f"{API}/media/{added['media'][0]['id']}").json()['data']
        self.assertEqual(removed['storage'], {'used': 0, 'total': 20 * GB})
        self.assertEqual(self.storage()['used'], 0)

    def test_a_file_that_does_not_fit_is_refused(self):
        size = png().size
        self.keep(20 * GB - size)
        self.assertEqual(self.add(png()).status_code, 201)  # exactly full
        for file, kind in [(png(), 'photo'), (video(5), 'video'), (recording(5), 'audio')]:
            res = self.add(file, kind, day='2026-02-02')
            self.assertEqual(res.status_code, 403, kind)
            self.assertIn('Not enough storage left. The Silver plan includes 20 GB.', str(res.json()))
        self.assertIn('El plan Plata incluye 20 GB', str(self.add(png(), HTTP_ACCEPT_LANGUAGE='es').json()))
        # Nothing is left of what was refused, and writing always works.
        self.assertFalse(DiaryEntry.objects.filter(date='2026-02-02').exists())
        saved = self.client.put(f'{API}/entries/2026-02-02', {'note': 'Hola'}, format='json')
        self.assertEqual(saved.status_code, 201)

    @override_settings(PLAN_TESTING=False)
    def test_a_smaller_plan_keeps_what_is_there(self):
        kept = [self.keep(GB, day=day) for day in (1, 2, 3)]
        self.user.plan = Plan.BASIC
        self.user.save()
        self.assertEqual(self.storage(), {'used': 3 * GB, 'total': GB})
        entries = self.client.get(f'{API}/entries', {'month': '2026-01'}).json()['data']
        self.assertEqual(sum(len(e['media']) for e in entries), 3)
        self.assertEqual(self.add(png()).status_code, 403)
        for file in kept[:2]:
            self.client.delete(f'{API}/media/{file.id}')
        self.assertEqual(self.add(png()).status_code, 403)  # still exactly full
        self.client.delete(f'{API}/media/{kept[2].id}')
        self.assertEqual(self.add(png()).status_code, 201)
