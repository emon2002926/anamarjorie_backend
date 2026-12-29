"""The Gallery: files of all children or one, by month, and what can be filtered."""

import datetime as dt
from io import StringIO

from django.core.management import call_command

from accounts.models import Child, Plan, User
from common.testing import MediaTestCase, png, recording, video

from .gallery import PAGE
from .models import DayFavorite, DiaryEntry, EntryMedia

URL = '/api/v1/gallery'


class GalleryTests(MediaTestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'long-pass-91', plan=Plan.GOLD)
        self.mia, self.leo = (
            Child.objects.create(user=self.user, name=name, order=i) for i, name in enumerate(('Mia', 'Leo'))
        )
        self.client.force_authenticate(self.user)
        self.client.raise_request_exception = True

    def memory(self, child, day, *kinds, note='', heart=False):
        date = dt.date.fromisoformat(day)
        entry = DiaryEntry.objects.create(user=child.user, child=child, date=date, note=note)
        if heart:
            DayFavorite.objects.create(user=child.user, child=child, date=date)
        return [
            EntryMedia.objects.create(entry=entry, kind=kind, file=f'entries/{kind}-{entry.id}-{i}', order=i).id
            for i, kind in enumerate(kinds)
        ]

    def get(self, **query):
        res = self.client.get(URL, query)
        self.assertEqual(res.status_code, 200, res.content)
        return res.json()['data']

    def found(self, **query):
        """{month: its files} of everything that is found."""
        return {
            m['month']: [i['id'] for i in self.get(**query, month=m['month'])['items']]
            for m in self.get(**query)['months']
        }

    def test_the_newest_month_comes_with_the_months(self):
        old = self.memory(self.mia, '2026-10-31', 'photo', 'audio')
        late = self.memory(self.mia, '2026-12-20', 'photo', 'video')
        late_leo = self.memory(self.leo, '2026-12-20', 'photo')
        early = self.memory(self.leo, '2026-12-01', 'audio')
        self.memory(self.leo, '2026-11-01', note='Only text')
        data = self.get()
        self.assertEqual(data['months'], [{'month': '2026-12', 'count': 4}, {'month': '2026-10', 'count': 2}])
        self.assertEqual((data['month'], data['more']), ('2026-12', False))
        # The newest day first; within a day as on the page.
        self.assertEqual([i['id'] for i in data['items']], late + late_leo + early)
        self.assertEqual((data['items'][2]['child_id'], data['items'][2]['date']), (self.leo.id, '2026-12-20'))
        self.assertEqual([i['id'] for i in self.get(month='2026-10')['items']], old)
        self.assertEqual(self.get(month='2026-11')['items'], [])

    def test_child_kind_and_favorites(self):
        a = self.memory(self.mia, '2026-12-20', 'photo', 'audio', heart=True)
        b = self.memory(self.leo, '2026-12-20', 'photo', 'video')
        c = self.memory(self.leo, '2026-11-02', 'audio', heart=True)
        # The heart of the day's inspiration is not one of a memory.
        DayFavorite.objects.create(user=self.user, child=None, date=dt.date(2026, 12, 20))
        self.assertEqual(self.found(), {'2026-12': a + b, '2026-11': c})
        self.assertEqual(self.found(child=''), {'2026-12': a + b, '2026-11': c})
        self.assertEqual(self.found(child=self.leo.id), {'2026-12': b, '2026-11': c})
        self.assertEqual(self.found(kind='photo'), {'2026-12': [a[0], b[0]]})
        self.assertEqual(self.found(kind='video', child=self.mia.id), {})
        self.assertEqual(self.found(favorites='1'), {'2026-12': a, '2026-11': c})
        self.assertEqual(self.found(favorites='1', kind='audio', child=self.leo.id), {'2026-11': c})
        self.assertEqual(self.client.get(URL, {'kind': 'text'}).status_code, 400)

    def test_search_in_the_notes(self):
        tree = self.memory(self.mia, '2026-12-20', 'photo', 'video', note='El ÁRBOL de Navidad\ncon la abuela')
        beach = self.memory(self.leo, '2026-11-02', 'photo', note='100% playa')
        self.memory(self.leo, '2026-11-03', 'photo')
        for words in ('arbol', 'Árbol', 'navidad ABUELA', ' abu '):
            self.assertEqual(self.found(search=words), {'2026-12': tree}, words)
        self.assertEqual(self.found(search='0% PLA'), {'2026-11': beach})
        self.assertEqual(self.found(search='arbol playa'), {})
        self.assertEqual(self.get(search='nothing like it'), {'months': [], 'month': None, 'items': [], 'more': False})
        self.assertEqual(len(self.found(search='  ')), 2)

    def test_a_full_month_comes_in_portions(self):
        kinds = ['photo'] * 20
        ids = [i for day in range(28, 18, -1) for i in self.memory(self.mia, f'2026-12-{day}', *kinds)]
        got, more = [], True
        while more:
            data = self.get(month='2026-12', offset=len(got))
            got, more = got + [i['id'] for i in data['items']], data['more']
            self.assertLessEqual(len(data['items']), PAGE)
        self.assertEqual(got, ids)
        self.assertEqual(data['months'][0]['count'], 200)

    def test_only_my_own_children(self):
        other = User.objects.create_user('eva@example.com', 'long-pass-91')
        noa = Child.objects.create(user=other, name='Noa')
        self.memory(noa, '2026-12-20', 'photo', note='Secret')
        # What waits for a first child is not shown anywhere yet.
        entry = DiaryEntry.objects.create(user=self.user, date=dt.date(2026, 12, 21))
        EntryMedia.objects.create(entry=entry, kind='photo', file='entries/x')
        self.assertEqual((self.found(), self.found(search='secret')), ({}, {}))
        self.assertEqual(self.client.get(URL, {'child': noa.id}).status_code, 404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(URL).status_code, 401)

    def test_uploads_have_their_length_and_size(self):
        for kind, file, seconds in (
            ('photo', png(), None), ('video', video(24.4), 24.4), ('audio', recording(36), 36),
        ):
            res = self.client.post(
                f'/api/v1/entries/2026-12-20/media?child={self.mia.id}', {'kind': kind, 'file': file},
                format='multipart')
            self.assertEqual(res.status_code, 201)
            self.assertEqual(res.json()['data']['media'][-1]['seconds'], seconds)
        self.assertEqual([i['seconds'] for i in self.get()['items']], [None, 24.4, 36])
        for media in EntryMedia.objects.all():
            self.assertEqual(media.size, media.file.size)
            self.assertGreater(media.size, 0)

    def test_files_from_before_are_measured_once(self):
        entry = DiaryEntry.objects.create(user=self.user, child=self.mia, date=dt.date(2026, 12, 20))
        for kind, file in (('photo', png()), ('video', video(24.4)), ('audio', recording(36))):
            EntryMedia.objects.create(entry=entry, kind=kind, file=file)
        gone = EntryMedia.objects.create(entry=entry, kind='photo', file='entries/gone.jpg')
        paths = [m.file.path for m in entry.media.exclude(pk=gone.pk)]
        before = [open(path, 'rb').read() for path in paths]
        out, err = StringIO(), StringIO()
        call_command('measure_files', stdout=out, stderr=err)
        self.assertIn('Files measured: 3, failed: 1', out.getvalue())
        self.assertEqual([(m.size, m.seconds) for m in entry.media.exclude(pk=gone.pk)],
                         [(len(before[0]), None), (len(before[1]), 24.4), (len(before[2]), 36)])
        self.assertEqual([open(path, 'rb').read() for path in paths], before)
        out = StringIO()
        call_command('measure_files', stdout=out, stderr=err)
        self.assertIn('Files measured: 0, failed: 1', out.getvalue())
