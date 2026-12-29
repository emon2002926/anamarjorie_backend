"""Every child has a diary of its own; older app versions show the one of the first child."""

import datetime as dt
from importlib import import_module
from pathlib import Path

from django.apps import apps

from accounts.models import Child, Plan, User
from common.testing import MediaTestCase, png

from .models import DayFavorite, DiaryEntry, EntryMedia
from .services import give_to_first_child

API = '/api/v1'
DAY = '2026-11-05'


class ChildrenDiariesTests(MediaTestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'long-pass-91')
        self.sophia = Child.objects.create(user=self.user, name='Sophia', order=0)
        self.amelia = Child.objects.create(user=self.user, name='Amelia', order=1)
        self.client.force_authenticate(self.user)

    def of(self, child):
        return '' if child is None else f'?child={child.id}'

    def write(self, child, note, day=DAY):
        res = self.client.put(f'{API}/entries/{day}{self.of(child)}', {'note': note}, format='json')
        self.assertLess(res.status_code, 300, res.data)
        return res.json()['data']

    def add_photo(self, child, day=DAY):
        return self.client.post(
            f'{API}/entries/{day}/media{self.of(child)}', {'kind': 'photo', 'file': png('IMG_0001.PNG')},
            format='multipart',
        )

    def day(self, child, day=DAY):
        return self.client.get(f'{API}/days/{day}{self.of(child)}').json()['data']

    def notes(self, child, query='month=2026-11'):
        ending = '' if child is None else f'&child={child.id}'
        return [e['note'] for e in self.client.get(f'{API}/entries?{query}{ending}').json()['data']]

    def heart(self, query, day=DAY, remove=False):
        if remove:
            return self.client.delete(f'{API}/favorites/{day}{query}')
        return self.client.post(f'{API}/favorites{query}', {'date': day}, format='json')

    def more_children(self):
        self.user.plan = Plan.SILVER
        self.user.save(update_fields=['plan'])

    def test_the_same_day_of_two_children(self):
        saved = self.write(self.sophia, 'First tooth')
        self.assertEqual(saved['child_id'], self.sophia.id)
        self.write(self.amelia, 'First step')
        # Each child has the plan's one photo a day.
        self.assertEqual([self.add_photo(c).status_code for c in (self.sophia, self.amelia)], [201, 201])
        self.assertEqual(self.add_photo(self.amelia).status_code, 403)

        for child, note in ((self.sophia, 'First tooth'), (self.amelia, 'First step')):
            day = self.day(child)
            self.assertEqual((day['child_id'], day['entry']['child_id']), (child.id, child.id))
            self.assertEqual((day['entry']['note'], len(day['entry']['media'])), (note, 1))
            self.assertEqual(self.notes(child), [note])
            self.assertEqual(self.notes(child, 'limit=7'), [note])
            one = self.client.get(f'{API}/entries/{DAY}{self.of(child)}').json()['data']
            self.assertEqual(one['note'], note)

        photo = self.day(self.sophia)['entry']['media'][0]['id']
        self.client.delete(f'{API}/media/{photo}')
        self.write(self.sophia, '')
        self.assertIsNone(self.day(self.sophia)['entry'])
        self.assertEqual(self.notes(self.amelia), ['First step'])

    def test_a_child_of_someone_else(self):
        other = User.objects.create_user('eva@example.com', 'long-pass-91')
        leo = Child.objects.create(user=other, name='Leo')
        for child_id in (leo.id, 10**30, 'x', '-1', ''):
            query = f'child={child_id}'
            for path in (f'days/{DAY}?', f'entries/{DAY}?', 'entries?month=2026-11&', 'today?'):
                self.assertEqual(self.client.get(f'{API}/{path}{query}').status_code, 404, path + query)
            res = self.client.put(f'{API}/entries/{DAY}?{query}', {'note': 'x'}, format='json')
            self.assertEqual(res.status_code, 404)
            res = self.client.post(
                f'{API}/entries/{DAY}/media?{query}', {'kind': 'photo', 'file': png()}, format='multipart')
            self.assertEqual(res.status_code, 404)
        self.assertEqual(self.heart(f'?child={leo.id}').status_code, 404)
        self.assertFalse(DiaryEntry.objects.exists() or DayFavorite.objects.exists())

    def test_uploads_get_a_secret_address(self):
        self.add_photo(self.sophia)
        self.assertRegex(EntryMedia.objects.get().file.name, r'^entries/\d{4}/\d\d/[\w-]{22}\.png$')

    # ── Hearts ──────────────────────────────────────────────────────────────

    def test_hearts_of_two_children_and_of_the_inspiration(self):
        self.write(self.sophia, 'First tooth')
        self.write(self.amelia, 'First step')
        self.assertTrue(self.heart(f'?child={self.amelia.id}').json()['data']['is_favorite'])
        self.assertEqual([self.day(c)['is_favorite'] for c in (self.sophia, self.amelia)], [False, True])
        self.heart('?child=')
        self.heart('?child=')
        found = self.client.get(f'{API}/favorites').json()['data']
        self.assertEqual(
            {(f['child_id'], f['entry'] and f['entry']['note'], f['is_favorite']) for f in found},
            {(None, None, True), (self.amelia.id, 'First step', True)},
        )
        self.assertEqual(self.day(self.sophia)['entry']['is_favorite'], False)
        pages = self.client.get(f'{API}/inspirations?month=2026-11').json()['data']
        self.assertEqual([p['date'] for p in pages if p['is_favorite']], [DAY])

        self.heart(f'?child={self.amelia.id}', remove=True)
        self.assertEqual([f['child_id'] for f in self.client.get(f'{API}/favorites').json()['data']], [None])
        self.heart('?child=', remove=True)
        self.assertEqual(self.client.get(f'{API}/favorites').json()['data'], [])

    # ── App versions that don't know about it ───────────────────────────────

    def test_an_older_app_keeps_the_diary_of_the_first_child(self):
        self.write(None, 'Old app')
        self.add_photo(None)
        self.write(self.amelia, 'New app')
        self.assertEqual(self.notes(None), ['Old app'])
        self.assertEqual(self.notes(self.sophia), ['Old app'])
        self.assertEqual(self.day(None)['entry']['note'], 'Old app')
        home = self.client.get(f'{API}/home').json()['data']['memories']
        self.assertEqual([m['note'] for m in home], ['Old app'])
        # Its one heart is on the memory, or without one on the inspiration.
        self.heart('')
        self.heart('', '2026-11-06')
        self.assertEqual(
            set(DayFavorite.objects.values_list('child', 'date')),
            {(self.sophia.id, dt.date(2026, 11, 5)), (None, dt.date(2026, 11, 6))},
        )
        self.assertTrue(self.day(None)['is_favorite'])
        self.heart('', remove=True)
        self.heart('', '2026-11-06', remove=True)
        self.assertFalse(DayFavorite.objects.exists())

    def test_what_was_written_before_there_was_a_child(self):
        self.more_children()
        Child.objects.all().delete()
        self.write(None, 'Pregnant')
        self.heart('')
        self.heart('', '2026-11-06')
        self.assertEqual(self.notes(None), ['Pregnant'])
        first = self.client.post(f'{API}/me/children', {'name': 'Leo'}, format='json').json()['data']['id']
        self.heart('?child=')  # the inspiration of a day with a memory
        second = self.client.post(f'{API}/me/children', {'name': 'Mia'}, format='json').json()['data']['id']
        self.assertEqual(self.client.get(f'{API}/days/{DAY}?child={first}').json()['data']['entry']['note'], 'Pregnant')
        self.assertIsNone(self.client.get(f'{API}/days/{DAY}?child={second}').json()['data']['entry'])
        self.assertEqual(
            set(DayFavorite.objects.values_list('child', 'date')),
            {(first, dt.date(2026, 11, 5)), (None, dt.date(2026, 11, 5)), (None, dt.date(2026, 11, 6))},
        )

    def test_a_day_the_first_child_already_has_stays_apart(self):
        self.write(self.sophia, 'Hers')
        waiting = DiaryEntry.objects.create(user=self.user, date=dt.date(2026, 11, 5), note='Waiting')
        DiaryEntry.objects.create(user=self.user, date=dt.date(2026, 11, 6), note='Free day')
        give_to_first_child(self.user)
        self.assertEqual(self.notes(self.sophia), ['Free day', 'Hers'])
        waiting.refresh_from_db()
        self.assertEqual((waiting.child, waiting.note), (None, 'Waiting'))

    def test_the_change_of_the_database(self):
        nobody = User.objects.create_user('no-child@example.com', 'long-pass-91')
        for user in (self.user, nobody):
            DiaryEntry.objects.create(user=user, date=dt.date(2026, 11, 5), note='Old')
            for day in (5, 6):
                DayFavorite.objects.create(user=user, date=dt.date(2026, 11, day))
        import_module('diary.migrations.0003_memories_per_child').give_to_first_children(apps, None)
        self.assertEqual(
            set(DiaryEntry.objects.values_list('user', 'child')), {(self.user.id, self.sophia.id), (nobody.id, None)}
        )
        self.assertEqual(
            sorted(DayFavorite.objects.filter(user=self.user).values_list('date__day', 'child')),
            [(5, self.sophia.id), (6, None)],
        )
        self.assertEqual(set(DayFavorite.objects.filter(user=nobody).values_list('child', flat=True)), {None})

    # ── Removing a child ────────────────────────────────────────────────────

    def test_memories_go_only_when_the_app_says_so(self):
        self.write(self.sophia, 'First tooth')
        self.write(self.amelia, 'First step')
        self.add_photo(self.sophia)
        self.heart(f'?child={self.sophia.id}')
        file = Path(EntryMedia.objects.get().file.path)
        url = f'{API}/me/children/{self.sophia.id}'
        self.assertEqual(self.client.get(url).json()['data']['memories'], 1)
        res = self.client.delete(url, HTTP_ACCEPT_LANGUAGE='es')
        self.assertEqual(res.status_code, 400)
        self.assertIn('tiene recuerdos', res.json()['message'])
        self.assertTrue(file.exists() and self.notes(self.sophia))
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.delete(f'{url}?memories=delete').status_code, 200)
        self.assertFalse(file.exists() or DayFavorite.objects.exists())
        self.assertEqual([e.note for e in DiaryEntry.objects.all()], ['First step'])

    def test_a_list_of_names_never_removes_memories(self):
        self.more_children()
        self.write(self.sophia, 'First tooth')
        res = self.client.put(f'{API}/me/children', {'children': ['Leo']}, format='json')
        self.assertEqual([c['name'] for c in res.json()['data']], ['Leo', 'Sophia'])
        self.assertEqual(self.notes(self.sophia), ['First tooth'])
        res = self.client.put(f'{API}/me/children', {'children': []}, format='json')
        self.assertEqual([c['name'] for c in res.json()['data']], ['Sophia'])
