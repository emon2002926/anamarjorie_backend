"""Children with a photo and a birthday, and the older apps that only know names."""

import datetime as dt
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from common.images import directory
from common.test_photos import SAID, photo
from common.testing import MediaTestCase, png

from .models import Child, Plan, User

URL = '/api/v1/me/children'


class ChildrenTests(MediaTestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'long-pass-91', plan=Plan.GOLD)
        self.client.force_authenticate(self.user)

    def add(self, name='Sophia', **fields):
        res = self.client.post(URL, {'name': name, **fields}, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        return res.json()['data']

    def add_photo(self, child_id, image=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f'{URL}/{child_id}/photo', {'image': image or png('IMG_0001.PNG')}, format='multipart'
            )

    def save_names(self, *names):
        """What the app did before children had a photo."""
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.put(URL, {'children': list(names)}, format='json')
        self.assertEqual(res.status_code, 200)
        return res.json()['data']

    def test_add_change_and_remove(self):
        child = self.add('  Sophia ', birthday='2020-05-17')
        self.assertEqual(
            {k: child[k] for k in ('name', 'birthday', 'photo_url')},
            {'name': 'Sophia', 'birthday': '2020-05-17', 'photo_url': ''},
        )
        self.add('Amelia')
        res = self.client.patch(f'{URL}/{child["id"]}', {'birthday': None}, format='json')
        self.assertEqual((res.json()['data']['name'], res.json()['data']['birthday']), ('Sophia', None))
        res = self.client.patch(f'{URL}/{child["id"]}', {'name': 'Sofía', 'birthday': '2020-05-18'}, format='json')
        self.assertEqual(res.status_code, 200)
        me = self.client.get('/api/v1/me').json()['data']['children']
        self.assertEqual([(c['name'], c['birthday']) for c in me], [('Sofía', '2020-05-18'), ('Amelia', None)])
        self.assertEqual(self.client.delete(f'{URL}/{child["id"]}').status_code, 200)
        self.assertEqual([c['name'] for c in self.client.get(URL).json()['data']], ['Amelia'])

    def test_a_new_child_is_always_the_last(self):
        ids = [self.add(name)['id'] for name in 'ABC']
        for child_id in ids[:2]:
            self.client.delete(f'{URL}/{child_id}')
        self.add('D')
        self.assertEqual([c['name'] for c in self.client.get(URL).json()['data']], ['C', 'D'])

    def test_bad_values_are_explained(self):
        for name in ('', '   ', 'x' * 101):
            self.assertEqual(self.client.post(URL, {'name': name}, format='json').status_code, 400)
        self.assertEqual(self.client.post(URL, {'birthday': '2020-05-17'}, format='json').status_code, 400)
        later = (timezone.localdate() + dt.timedelta(days=3)).isoformat()
        for birthday in (later, '2020-02-30', 'soon'):
            res = self.client.post(URL, {'name': 'A', 'birthday': birthday}, format='json')
            self.assertEqual(res.status_code, 400)
        res = self.client.post(URL, {'name': 'A', 'birthday': later}, format='json', HTTP_ACCEPT_LANGUAGE='es')
        self.assertEqual(res.json()['message'], 'Fecha de nacimiento: No puede ser una fecha futura.')
        self.assertFalse(Child.objects.exists())

    def test_born_today_where_it_is_tomorrow_already(self):
        self.add('Baby', birthday=(timezone.localdate() + dt.timedelta(days=1)).isoformat())

    def test_photo_is_clean_small_and_has_a_secret_address(self):
        child = self.add()
        upload = SimpleUploadedFile('IMG_0001.jpg', photo(size=(900, 700)), 'image/jpeg')
        data = self.add_photo(child['id'], upload).json()['data']
        row = Child.objects.get()
        self.assertNotIn('IMG_0001', data['photo_url'])
        self.assertRegex(row.photo.name, r'^children/[\w-]{22}\.jpg$')
        self.assertNotIn(SAID.encode(), Path(row.photo.path).read_bytes())
        self.assertIn('/optimized/', self.client.get(URL).json()['data'][0]['photo_thumbnail_url'])

        # A new photo replaces the files of the old one.
        old, copies = Path(row.photo.path), directory(row.photo.name)
        self.assertEqual(self.add_photo(child['id']).status_code, 200)
        self.assertFalse(old.exists() or copies.exists())
        self.assertEqual(self.client.get('/api/v1/me').json()['data']['children'][0]['photo_url'][-4:], '.png')

    def test_a_damaged_photo_keeps_the_old_one(self):
        child = self.add()
        self.add_photo(child['id'])
        name = Child.objects.get().photo.name
        bad = SimpleUploadedFile('a.jpg', b'not a photo', 'image/jpeg')
        self.assertEqual(self.add_photo(child['id'], bad).status_code, 400)
        self.assertEqual(self.client.post(f'{URL}/{child["id"]}/photo', {}, format='multipart').status_code, 400)
        self.assertEqual(Child.objects.get().photo.name, name)
        self.assertTrue(Path(Child.objects.get().photo.path).exists())

    def test_the_photo_goes_with_the_child_and_with_the_account(self):
        first, second = self.add('A'), self.add('B')
        for child in (first, second):
            self.add_photo(child['id'])
        files = [Path(c.photo.path) for c in Child.objects.all()]
        with self.captureOnCommitCallbacks(execute=True):
            self.client.delete(f'{URL}/{first["id"]}')
        self.assertEqual([f.exists() for f in files], [False, True])
        with self.captureOnCommitCallbacks(execute=True):
            self.client.delete('/api/v1/auth/account', {'password': 'long-pass-91'}, format='json')
        self.assertFalse(files[1].exists())

    def test_nobody_else_can_reach_a_child(self):
        child = self.add()
        self.client.force_authenticate(User.objects.create_user('eva@example.com', 'long-pass-91'))
        self.assertEqual(self.client.patch(f'{URL}/{child["id"]}', {'name': 'X'}, format='json').status_code, 404)
        self.assertEqual(self.client.delete(f'{URL}/{child["id"]}').status_code, 404)
        self.assertEqual(self.add_photo(child['id']).status_code, 404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post(URL, {'name': 'X'}, format='json').status_code, 401)
        self.assertEqual(Child.objects.get().name, 'Sophia')

    # ── The app versions that send a list of names ──────────────────────────

    def test_an_old_app_keeps_photos_and_birthdays(self):
        first = self.add('Sophia', birthday='2020-05-17')
        second = self.add('Amelia', birthday='2023-01-02')
        self.add_photo(first['id'])
        saved = self.client.get(URL).json()['data']
        self.assertEqual(self.save_names('Sophia', 'Amelia'), saved)

        renamed = self.save_names('Sofía', 'Amelia', 'Leo')
        self.assertEqual([c['id'] for c in renamed[:2]], [first['id'], second['id']])
        self.assertEqual(renamed[0], {**saved[0], 'name': 'Sofía'})
        self.assertIsNone(renamed[2]['birthday'])

        moved = self.save_names('Leo', 'Sofía')
        self.assertEqual([c['id'] for c in moved], [renamed[2]['id'], first['id']])
        self.assertEqual(moved[1]['photo_url'], saved[0]['photo_url'])
        self.assertFalse(Child.objects.filter(id=second['id']).exists())

    def test_an_old_app_never_gives_a_photo_to_another_child(self):
        first = self.add('Sophia')
        self.add('Amelia')
        self.add_photo(first['id'])
        left = self.save_names('Mia')
        self.assertEqual(left[0]['photo_url'], '')
        self.assertEqual(Child.objects.count(), 1)

    def test_two_children_with_the_same_name(self):
        ids = [self.add('Ana')['id'], self.add('Ana')['id']]
        self.assertEqual([c['id'] for c in self.save_names('Ana', 'Ana')], ids)
        self.assertEqual(self.save_names(), [])
