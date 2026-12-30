import datetime as dt
import re

from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Child, Plan, User
from billing.models import Payment
from common.testing import MediaTestCase, png
from content.models import Region
from diary.models import DiaryEntry, EntryMedia
from django.core.files.uploadedfile import SimpleUploadedFile

API = '/api/admin'


class InspirationAdminTests(APITestCase):
    def setUp(self):
        User.objects.create_superuser('boss@example.com', 'secret-mama-1', full_name='Boss')
        res = self.client.post(f'{API}/auth/login', {'email': 'boss@example.com', 'password': 'secret-mama-1'}, format='json')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['token']}")

    def test_edit_and_delete_message(self):
        self.assertEqual(self.client.put(f'{API}/inspirations/3', {'text': ' Hello '}, format='json').status_code, 200)
        self.assertEqual(self.client.put(f'{API}/inspirations/3', {'text': 'Changed'}, format='json').status_code, 200)
        quotes = self.client.get(f'{API}/inspirations').json()['quotes']
        self.assertEqual(quotes, [{'position': 3, 'text': 'Changed', 'image_url': ''}])
        self.assertEqual(self.client.put(f'{API}/inspirations/3', {'text': ' '}, format='json').status_code, 400)
        self.assertEqual(self.client.put(f'{API}/inspirations/40', {'text': 'x'}, format='json').status_code, 400)
        self.assertEqual(self.client.delete(f'{API}/inspirations/3').status_code, 200)
        self.assertEqual(self.client.delete(f'{API}/inspirations/3').status_code, 404)


class BannerImageTests(MediaTestCase):
    def setUp(self):
        User.objects.create_superuser('boss@example.com', 'secret-mama-1', full_name='Boss')
        res = self.client.post(f'{API}/auth/login', {'email': 'boss@example.com', 'password': 'secret-mama-1'}, format='json')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['token']}")

    def test_banner_languages_are_independent(self):
        url = f'{API}/inspirations/3'
        for language, message in [('en', 'Hello'), ('es', 'Hola')]:
            result = self.client.put(f'{url}?language={language}', {
                'image': png(f'{language}.png'), 'text': message,
            }, format='multipart')
            self.assertEqual(result.status_code, 200)
        spanish = self.client.get(f'{API}/inspirations?language=es').json()['quotes']
        self.assertEqual([q['text'] for q in spanish], ['Hola'])
        self.assertEqual(self.client.delete(f'{url}/image?language=es').status_code, 200)
        self.assertEqual(self.client.delete(f'{url}?language=es').status_code, 200)
        english = self.client.get(f'{API}/inspirations').json()['quotes'][0]
        self.assertEqual(english['text'], 'Hello')
        self.assertIn('en.webp', english['image_url'])

    def test_banner_image_upload_replace_remove(self):
        url = f'{API}/inspirations/5'
        res = self.client.put(url, {'image': png()}, format='multipart')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['quote']['image_url'])
        res = self.client.put(url, {'text': 'Hi'}, format='multipart')
        self.assertEqual(res.json()['quote']['text'], 'Hi')
        self.assertTrue(res.json()['quote']['image_url'])
        bad = self.client.put(url, {'image': SimpleUploadedFile('a.png', b'nope', 'image/png')}, format='multipart')
        self.assertEqual(bad.status_code, 400)
        res = self.client.delete(f'{url}/image')
        self.assertEqual(res.json()['quote']['image_url'], '')
        self.assertEqual(self.client.delete(f'{url}/image').status_code, 404)


class AdminApiTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('boss@example.com', 'secret-mama-1', full_name='Boss')
        self.u1 = User.objects.create_user('ana@example.com', 'secret-mama-1', full_name='Ana', plan=Plan.SILVER)
        self.u2 = User.objects.create_user('bea@example.com', 'secret-mama-1', full_name='Bea')
        Payment.objects.create(user=self.u1, plan=Plan.SILVER, amount='4.99', paid_at=timezone.now(),
                               payment_method='Visa •••• 4242')
        Payment.objects.create(user=self.u1, plan=Plan.SILVER, amount='4.99', status='Failed',
                               paid_at=timezone.now() - dt.timedelta(days=40))

    def login(self, email='boss@example.com', password='secret-mama-1'):
        res = self.client.post(f'{API}/auth/login', {'email': email, 'password': password, 'remember': True}, format='json')
        if res.status_code == 200:
            self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['token']}")
        return res

    def test_login_shape_and_errors(self):
        res = self.login()
        self.assertEqual(res.json()['admin']['role'], 'Super Admin')
        self.assertEqual(res.json()['admin']['sl_no'], f'#{1231 + self.admin.id}')
        bad = self.client.post(f'{API}/auth/login', {'email': 'boss@example.com', 'password': 'x'}, format='json')
        self.assertEqual(bad.status_code, 401)
        self.assertEqual(bad.json(), {'error': 'Invalid email or password.'})

    def test_app_users_cannot_use_admin_api(self):
        self.assertEqual(self.login('ana@example.com').status_code, 401)
        self.client.force_authenticate(self.u1)
        self.assertEqual(self.client.get(f'{API}/users').status_code, 403)

    def test_no_token_is_401(self):
        res = self.client.get(f'{API}/auth/me')
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json(), {'error': 'Unauthorized'})

    def test_dashboard_and_users(self):
        self.login()
        stats = self.client.get(f'{API}/dashboard/stats').json()
        self.assertEqual(stats['totalUsers'], 2)
        self.assertEqual(stats['totalPayingUsers'], 1)
        self.assertEqual(stats['newUsersLast7Days'], 2)
        self.assertEqual(stats['monthlyRevenue'], 4.99)

        page = self.client.get(f'{API}/users', {'search': 'ana', 'limit': 1}).json()
        self.assertEqual(page['pagination'], {'page': 1, 'limit': 1, 'total': 1, 'totalPages': 1})
        row = page['users'][0]
        self.assertEqual(set(row) >= {'sl_no', 'full_name', 'email', 'current_plan', 'registration_date',
                                      'status', 'last_active', 'phone', 'country'}, True)
        self.assertEqual(row['last_active'], 'Never')

        detail = self.client.get(f"{API}/users/{self.u1.id}").json()
        self.assertEqual(len(detail['payments']), 2)
        self.assertEqual([detail['user'][key] for key in ('children', 'memories', 'storage_used', 'storage_total')],
                         [0, 0, 0, 15 * 1024**3])
        self.assertEqual(self.client.get(f'{API}/users/{self.admin.id}').status_code, 404)

    def test_user_details_say_how_much_there_is_but_not_what(self):
        mia, leo = (Child.objects.create(user=self.u1, name=name) for name in ('Mia', 'Leo'))
        for child, sizes in ((mia, [1000, 200]), (leo, [30, None])):  # None: not measured yet
            entry = DiaryEntry.objects.create(user=self.u1, child=child, date=dt.date(2026, 12, 1), note='Our secret')
            for size in sizes:
                EntryMedia.objects.create(entry=entry, kind='photo', file='entries/secret.jpg', size=size)
        self.login()
        res = self.client.get(f'{API}/users/{self.u1.id}')
        user = res.json()['user']
        self.assertEqual((user['children'], user['memories'], user['storage_used']), (2, 2, 1230))
        for private in ('Mia', 'Leo', 'secret'):
            self.assertNotIn(private, res.content.decode())

    @override_settings(PLAN_TESTING=True)
    def test_only_people_who_paid_count_as_paying(self):
        User.objects.create_user('cleo@example.com', 'secret-mama-1', plan=Plan.SILVER)
        # Picked in the test phase: shown on the user, but nobody paid for it.
        User.objects.filter(pk=self.u2.pk).update(test_plan=Plan.GOLD)
        self.login()
        self.assertEqual(self.client.get(f'{API}/dashboard/stats').json()['totalPayingUsers'], 2)
        rows = self.client.get(f'{API}/users').json()['users']
        self.assertEqual([row['current_plan'] for row in rows], ['Silver', 'Gold', 'Silver'])

    def test_payments_sort_and_csv(self):
        self.login()
        rows = self.client.get(f'{API}/payments', {'sort': 'status'}).json()['payments']
        self.assertEqual([r['status'] for r in rows], ['Failed', 'Paid'])
        csv = self.client.get(f'{API}/payments/export')
        self.assertEqual(csv['Content-Type'], 'text/csv; charset=utf-8')
        lines = csv.content.decode().strip().splitlines()
        self.assertEqual(lines[0], 'Date,User Email,Plan,Amount,Status,Payment Method')
        self.assertIn('$4.99', lines[1])

    def test_administrators_crud(self):
        self.login()
        res = self.client.post(f'{API}/administrators', {'name': 'Helper', 'email': 'help@example.com',
                                                         'role': 'Admin', 'password': 'helper-mama-4'}, format='json')
        self.assertEqual(res.status_code, 201)
        new_id = res.json()['administrator']['id']
        dup = self.client.post(f'{API}/administrators', {'name': 'X', 'email': 'help@example.com',
                                                         'password': 'helper-mama-4'}, format='json')
        self.assertEqual(dup.status_code, 409)
        res = self.client.put(f'{API}/administrators/{new_id}', {'name': 'Helper 2', 'email': 'help@example.com',
                                                                 'role': 'Super Admin'}, format='json')
        self.assertEqual(res.json()['administrator']['role'], 'Super Admin')
        self.assertEqual(self.client.delete(f'{API}/administrators/{self.admin.id}').status_code, 400)
        self.assertEqual(self.client.delete(f'{API}/administrators/{new_id}').status_code, 200)

    def test_password_reset_flow(self):
        res = self.client.post(f'{API}/auth/forgot-password', {'email': 'boss@example.com'}, format='json')
        self.assertNotIn('devCode', res.json())  # only exposed when DEBUG is on
        self.assertEqual(len(mail.outbox), 1)
        code = re.search(r'\b(\d{5})\b', mail.outbox[0].body).group(1)
        token = self.client.post(f'{API}/auth/verify-code', {'email': 'boss@example.com', 'code': code},
                                 format='json').json()['resetToken']
        res = self.client.post(f'{API}/auth/reset-password', {
            'email': 'boss@example.com', 'resetToken': token,
            'newPassword': 'fresh-mama-2', 'confirmPassword': 'fresh-mama-2',
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.login(password='fresh-mama-2').status_code, 200)

    def test_account_profile_and_password(self):
        self.login()
        res = self.client.put(f'{API}/account', {
            'name': 'Boss Two', 'email': 'Boss2@Example.com', 'phone': '+8801700000000',
        }, format='multipart')
        self.assertEqual(res.status_code, 200)
        admin = res.json()['admin']
        self.assertEqual((admin['name'], admin['email'], admin['phone']),
                         ('Boss Two', 'boss2@example.com', '+8801700000000'))
        self.assertEqual(self.client.get(f'{API}/auth/me').json()['admin']['phone'], '+8801700000000')

        clash = self.client.put(f'{API}/account', {'name': 'X', 'email': 'ana@example.com'}, format='multipart')
        self.assertEqual(clash.status_code, 409)
        self.assertEqual(self.client.put(f'{API}/account', {'name': '', 'email': 'a@b.co'},
                                         format='multipart').status_code, 400)

        wrong = self.client.post(f'{API}/account/password',
                                 {'currentPassword': 'nope', 'newPassword': 'abcdef'}, format='json')
        self.assertEqual(wrong.status_code, 400)
        short = self.client.post(f'{API}/account/password',
                                 {'currentPassword': 'secret-mama-1', 'newPassword': 'abc'}, format='json')
        self.assertEqual(short.status_code, 400)
        ok = self.client.post(f'{API}/account/password',
                              {'currentPassword': 'secret-mama-1', 'newPassword': 'fresh-mama-2'}, format='json')
        self.assertEqual(ok.status_code, 200)
        self.client.credentials()
        self.assertEqual(self.login('boss2@example.com', 'fresh-mama-2').status_code, 200)

    def test_account_requires_admin(self):
        self.client.force_authenticate(self.u1)
        self.assertEqual(self.client.put(f'{API}/account', {'name': 'x', 'email': 'x@y.z'}).status_code, 403)



class RegionPhotoApiTests(MediaTestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('boss2@example.com', 'secret-mama-1', full_name='Boss')
        self.user = User.objects.create_user('mom@example.com', 'secret-mama-1')
        self.region = Region.objects.create(name='Testland')

    def test_upload_replace_list_delete(self):
        url = f'{API}/regions/{self.region.id}/photos/5'
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.put(url, {'image': png()}, format='multipart').status_code, 403)

        self.client.force_authenticate(self.admin)
        res = self.client.put(url, {'image': png()}, format='multipart')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['photo']['position'], 5)
        first_id = res.json()['photo']['id']
        res = self.client.put(url, {'image': png('b.png')}, format='multipart')
        self.assertEqual(res.json()['photo']['id'], first_id)  # replaced, not duplicated

        listing = self.client.get(f'{API}/regions/{self.region.id}/photos').json()
        self.assertEqual(listing['slots'], 31)
        self.assertEqual([p['position'] for p in listing['photos']], [5])
        self.assertEqual(self.client.get(f'{API}/regions').json()['regions'][0]['photo_count'], 1)

        self.assertEqual(self.client.delete(url).status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_backgrounds_are_separate_per_language(self):
        self.client.force_authenticate(self.admin)
        base = f'{API}/regions/{self.region.id}/photos'
        self.client.put(f'{base}/2', {'image': png()}, format='multipart')
        self.client.put(f'{base}/2?language=es', {'image': png('es.png')}, format='multipart')
        self.client.put(f'{base}/3?language=es', {'image': png('es3.png')}, format='multipart')
        en = self.client.get(base).json()
        es = self.client.get(f'{base}?language=es').json()
        self.assertEqual((en['language'], [p['position'] for p in en['photos']]), ('en', [2]))
        self.assertEqual((es['language'], [p['position'] for p in es['photos']]), ('es', [2, 3]))
        self.assertEqual(self.client.get(f'{API}/regions?language=es').json()['regions'][0]['photo_count'], 2)
        self.assertEqual(self.client.get(f'{API}/regions').json()['regions'][0]['photo_count'], 1)
        self.assertEqual(self.client.delete(f'{base}/2?language=es').status_code, 200)
        self.assertEqual(len(self.client.get(base).json()['photos']), 1)  # English untouched

    def test_the_part_of_a_photo_that_phones_show(self):
        self.user.region = self.region
        self.user.save()
        for folder, page in [('photos', 'days/2026-11-05'), ('inspiration-photos', 'inspirations?month=2026-11')]:
            url = f'{API}/regions/{self.region.id}/{folder}/5'

            def shown():
                self.client.force_authenticate(self.user)
                data = self.client.get(f'/api/v1/{page}').json()['data']
                self.client.force_authenticate(self.admin)
                return (data if isinstance(data, dict) else data[-5])['background_focus']

            def choose(focus):
                return self.client.patch(url, {'focus': focus}, format='json')

            self.client.force_authenticate(self.admin)
            self.assertEqual(choose([0, 0]).status_code, 404)
            added = self.client.put(url, {'image': png()}, format='multipart').json()['photo']
            self.assertEqual((added['focus'], shown()), ([0.5, 0.5], [0.5, 0.5]))
            self.assertEqual(choose([0.2, 1]).json()['photo'], {**added, 'focus': [0.2, 1]})
            self.assertEqual(shown(), [0.2, 1])
            for bad in (None, 0.5, [], [0.5], [0.5, 1.1], [-0.1, 0], ['0.5', 0], [True, 0], [0, 0, 0]):
                self.assertEqual(choose(bad).status_code, 400, bad)
            self.assertEqual(shown(), [0.2, 1])
            # Another photo starts in the middle again.
            self.client.put(url, {'image': png('b.png')}, format='multipart')
            self.assertEqual(shown(), [0.5, 0.5])
            self.client.force_authenticate(self.user)
            self.assertEqual(choose([0, 0]).status_code, 403)

    def test_rejects_bad_day_and_non_image(self):
        self.client.force_authenticate(self.admin)
        base = f'{API}/regions/{self.region.id}/photos'
        self.assertEqual(self.client.put(f'{base}/32', {'image': png()}, format='multipart').status_code, 400)
        bad = SimpleUploadedFile('x.png', b'not an image', content_type='image/png')
        self.assertEqual(self.client.put(f'{base}/1', {'image': bad}, format='multipart').status_code, 400)
        self.assertEqual(self.client.put(f'{base}/1', {}, format='multipart').status_code, 400)

    def test_inspiration_photos_are_apart_from_the_memory_backgrounds(self):
        base = f'{API}/regions/{self.region.id}/inspiration-photos'
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get(base).status_code, 403)
        self.assertEqual(self.client.put(f'{base}/5', {'image': png()}, format='multipart').status_code, 403)

        self.client.force_authenticate(self.admin)
        first = self.client.put(f'{base}/5', {'image': png()}, format='multipart').json()['photo']
        again = self.client.put(f'{base}/5', {'image': png('b.png')}, format='multipart').json()['photo']
        self.assertEqual((again['id'], again['position']), (first['id'], 5))  # replaced, not duplicated
        self.client.put(f'{base}/6?language=es', {'image': png('es.png')}, format='multipart')

        listing = self.client.get(base).json()
        self.assertEqual((listing['slots'], [p['position'] for p in listing['photos']]), (31, [5]))
        self.assertEqual([p['position'] for p in self.client.get(f'{base}?language=es').json()['photos']], [6])
        self.assertEqual(self.client.get(f'{API}/regions/{self.region.id}/photos').json()['photos'], [])
        region = self.client.get(f'{API}/regions').json()['regions'][0]
        self.assertEqual((region['photo_count'], region['inspiration_photo_count']), (0, 1))

        self.assertEqual(self.client.put(f'{base}/32', {'image': png()}, format='multipart').status_code, 400)
        self.assertEqual(self.client.put(f'{base}/1', {}, format='multipart').status_code, 400)
        self.assertEqual(self.client.delete(f'{base}/5').status_code, 200)
        self.assertEqual(self.client.delete(f'{base}/5').status_code, 404)
