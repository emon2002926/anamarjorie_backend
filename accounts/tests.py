import re

from django.core import mail
from django.core.mail.backends.base import BaseEmailBackend
from django.test import override_settings

from common.testing import MediaTestCase
from content.models import Region

from .models import PasswordResetCode, Plan, User

API = '/api/v1'


class BrokenMailBackend(BaseEmailBackend):
    """Stands in for an SMTP server that rejects the login or can't be reached."""

    def send_messages(self, email_messages):
        raise ConnectionRefusedError('smtp.example.com refused the connection')


class AuthFlowTests(MediaTestCase):
    def setUp(self):
        self.region = Region.objects.create(name='Europe')

    def register(self, email='mama@example.com', code=None):
        if code is None:
            self.client.post(f'{API}/auth/register/send-code', {'email': email}, format='json')
            code = PasswordResetCode.objects.filter(email=email.lower()).first().code
        return self.client.post(f'{API}/auth/register', {
            'full_name': 'Ana Mama', 'email': email, 'password': 'secret-mama-1',
            'region': self.region.id, 'children': ['Lucía', ' ', 'Mateo'], 'code': code,
        }, format='json')

    def test_register_needs_the_emailed_code(self):
        res = self.client.post(f'{API}/auth/register/send-code', {'email': 'new@example.com'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertRegex(mail.outbox[0].body, r'\b\d{5}\b')
        self.assertEqual(self.register('new@example.com', code='00000').status_code, 400)
        self.assertFalse(User.objects.filter(email='new@example.com').exists())
        code = PasswordResetCode.objects.get(email='new@example.com').code
        self.assertEqual(self.register('new@example.com', code=code).status_code, 201)
        # a used code cannot be replayed
        self.assertEqual(self.register('other@example.com', code=code).status_code, 400)

    def test_send_code_rejects_taken_or_bad_email(self):
        self.register()
        taken = self.client.post(f'{API}/auth/register/send-code', {'email': 'mama@example.com'}, format='json')
        self.assertEqual(taken.status_code, 400)
        bad = self.client.post(f'{API}/auth/register/send-code', {'email': 'nope'}, format='json')
        self.assertEqual(bad.status_code, 400)

    @override_settings(EMAIL_BACKEND='accounts.tests.BrokenMailBackend')
    def test_mail_failure_is_a_readable_503_not_an_html_500(self):
        with self.assertLogs('accounts.emails', level='ERROR'):
            res = self.client.post(f'{API}/auth/register/send-code', {'email': 'new@example.com'}, format='json')
        self.assertEqual(res.status_code, 503)
        self.assertFalse(res.json()['success'])
        self.assertIn("couldn't send the verification email", res.json()['message'])
        # the same guard protects forgot-password
        User.objects.create_user(email='mama@example.com', password='secret-mama-1', full_name='Ana')
        with self.assertLogs('accounts.emails', level='ERROR'):
            res = self.client.post(f'{API}/auth/forgot-password', {'email': 'mama@example.com'}, format='json')
        self.assertEqual(res.status_code, 503)

    def test_register_returns_tokens_and_user(self):
        res = self.register()
        self.assertEqual(res.status_code, 201)
        body = res.json()
        self.assertTrue(body['success'])
        self.assertIn('access', body['data'])
        user = body['data']['user']
        self.assertEqual(user['region']['name'], 'Europe')
        self.assertEqual([c['name'] for c in user['children']], ['Lucía', 'Mateo'])
        self.assertEqual(user['plan']['id'], 'Basic')

    def test_duplicate_email_rejected_with_message(self):
        self.register()
        res = self.register('MAMA@example.com')
        self.assertEqual(res.status_code, 400)
        self.assertFalse(res.json()['success'])
        self.assertIn('already exists', res.json()['message'])

    def test_login_and_me(self):
        self.register()
        res = self.client.post(f'{API}/auth/login', {'email': 'Mama@Example.com', 'password': 'secret-mama-1'}, format='json')
        self.assertEqual(res.status_code, 200)
        token = res.json()['data']['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        me = self.client.get(f'{API}/me').json()['data']
        self.assertEqual(me['email'], 'mama@example.com')
        self.assertIsNotNone(User.objects.get().last_active_at)

    def test_wrong_password_is_401(self):
        self.register()
        res = self.client.post(f'{API}/auth/login', {'email': 'mama@example.com', 'password': 'nope'}, format='json')
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json()['message'], 'Invalid email or password.')

    def test_unauthenticated_is_401(self):
        self.assertEqual(self.client.get(f'{API}/me').status_code, 401)

    def test_forgot_verify_reset(self):
        self.register()
        mail.outbox.clear()
        self.client.post(f'{API}/auth/forgot-password', {'email': 'mama@example.com'}, format='json')
        self.assertEqual(len(mail.outbox), 1)
        code = re.search(r'\b(\d{5})\b', mail.outbox[0].body).group(1)

        bad = self.client.post(f'{API}/auth/verify-otp', {'email': 'mama@example.com', 'code': '00000'}, format='json')
        self.assertEqual(bad.status_code, 400)

        res = self.client.post(f'{API}/auth/verify-otp', {'email': 'mama@example.com', 'code': code}, format='json')
        token = res.json()['data']['reset_token']
        res = self.client.post(f'{API}/auth/reset-password', {
            'email': 'mama@example.com', 'reset_token': token, 'password': 'fresh-mama-2',
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(User.objects.get().check_password('fresh-mama-2'))
        # token is single-use
        again = self.client.post(f'{API}/auth/reset-password', {
            'email': 'mama@example.com', 'reset_token': token, 'password': 'other-mama-3',
        }, format='json')
        self.assertEqual(again.status_code, 400)

    def test_forgot_password_unknown_email_says_user_missing(self):
        res = self.client.post(f'{API}/auth/forgot-password', {'email': 'nobody@example.com'}, format='json')
        self.assertEqual(res.status_code, 404)
        self.assertIn('does not exist', str(res.json()))
        self.assertEqual(len(mail.outbox), 0)

    def test_profile_children_password_delete(self):
        token = self.register().json()['data']['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        asia = Region.objects.create(name='Asia')

        res = self.client.patch(f'{API}/me', {'full_name': 'Ana M', 'region': asia.id,
                                              'notifications_enabled': True}, format='json')
        self.assertEqual(res.json()['data']['region']['name'], 'Asia')

        User.objects.update(plan=Plan.SILVER)
        res = self.client.put(f'{API}/me/children', {'children': ['Uno', 'Dos', 'Tres']}, format='json')
        self.assertEqual(len(res.json()['data']), 3)

        res = self.client.post(f'{API}/auth/change-password', {'old_password': 'wrong', 'new_password': 'fresh-mama-2'}, format='json')
        self.assertEqual(res.status_code, 400)
        res = self.client.post(f'{API}/auth/change-password', {'old_password': 'secret-mama-1', 'new_password': 'fresh-mama-2'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['data']['access']}")

        self.assertEqual(self.client.delete(f'{API}/auth/account').status_code, 400)
        self.assertEqual(self.client.delete(f'{API}/auth/account', {'password': 'wrong'}, format='json').status_code, 400)
        self.assertTrue(User.objects.exists())
        self.assertEqual(self.client.delete(f'{API}/auth/account', {'password': 'fresh-mama-2'}, format='json').status_code, 200)
        self.assertFalse(User.objects.exists())
