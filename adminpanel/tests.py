import datetime as dt
import re

from django.core import mail
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Plan, User
from billing.models import Payment
from common.testing import MediaTestCase, png
from content.models import Region
from django.core.files.uploadedfile import SimpleUploadedFile

API = '/api/admin'


class AdminApiTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('boss@example.com', 'secret123', full_name='Boss')
        self.u1 = User.objects.create_user('ana@example.com', 'secret123', full_name='Ana', plan=Plan.MONTHLY)
        self.u2 = User.objects.create_user('bea@example.com', 'secret123', full_name='Bea')
        Payment.objects.create(user=self.u1, plan=Plan.MONTHLY, amount='4.99', paid_at=timezone.now(),
                               payment_method='Visa •••• 4242')
        Payment.objects.create(user=self.u1, plan=Plan.MONTHLY, amount='4.99', status='Failed',
                               paid_at=timezone.now() - dt.timedelta(days=40))

    def login(self, email='boss@example.com', password='secret123'):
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
        self.assertEqual(self.client.get(f'{API}/users/{self.admin.id}').status_code, 404)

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
                                                         'role': 'Admin', 'password': 'helper1'}, format='json')
        self.assertEqual(res.status_code, 201)
        new_id = res.json()['administrator']['id']
        dup = self.client.post(f'{API}/administrators', {'name': 'X', 'email': 'help@example.com',
                                                         'password': 'helper1'}, format='json')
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
            'newPassword': 'brandnew', 'confirmPassword': 'brandnew',
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.login(password='brandnew').status_code, 200)

    def test_settings_api_key(self):
        self.login()
        self.client.put(f'{API}/settings/api-key', {'apiKey': ' abc '}, format='json')
        self.assertEqual(self.client.get(f'{API}/settings/api-key').json()['apiKey'], 'abc')


class RegionPhotoApiTests(MediaTestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('boss2@example.com', 'secret123', full_name='Boss')
        self.user = User.objects.create_user('mom@example.com', 'secret123')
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

    def test_rejects_bad_day_and_non_image(self):
        self.client.force_authenticate(self.admin)
        base = f'{API}/regions/{self.region.id}/photos'
        self.assertEqual(self.client.put(f'{base}/32', {'image': png()}, format='multipart').status_code, 400)
        bad = SimpleUploadedFile('x.png', b'not an image', content_type='image/png')
        self.assertEqual(self.client.put(f'{base}/1', {'image': bad}, format='multipart').status_code, 400)
        self.assertEqual(self.client.put(f'{base}/1', {}, format='multipart').status_code, 400)
