"""Guessing is stopped, and a new password signs out the other devices."""

from datetime import timedelta
from unittest import mock

from django.test import override_settings
from django.utils import timezone

from common.testing import MediaTestCase

from .models import PasswordResetCode, SignInGuard, User

APP, PANEL = '/api/v1', '/api/admin'
OLD, NEW = 'long-pass-91', 'other-pass-92'


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class SecurityTestCase(MediaTestCase):
    def setUp(self):
        self.ana = User.objects.create_user('ana@example.com', OLD)
        self.boss = User.objects.create_user(
            'boss@example.com', OLD, is_staff=True, admin_role=User.AdminRole.SUPER_ADMIN)

    def post(self, url, data, token=None):
        extra = {'HTTP_AUTHORIZATION': f'Bearer {token}'} if token else {}
        return self.client.post(url, data, format='json', **extra)

    def login(self, password, email='ana@example.com', base=APP):
        return self.post(f'{base}/auth/login', {'email': email, 'password': password})

    def later(self, **delta):
        return mock.patch('django.utils.timezone.now', return_value=timezone.now() + timedelta(**delta))


class GuessingTests(SecurityTestCase):
    def test_a_code_stops_working_after_five_wrong_tries(self):
        for base, path, email in ((APP, 'verify-otp', 'ana@example.com'), (PANEL, 'verify-code', 'boss@example.com')):
            code = PasswordResetCode.issue(email).code
            wrong = '00000'
            for _ in range(5):
                self.assertEqual(self.post(f'{base}/auth/{path}', {'email': email, 'code': wrong}).status_code, 400)
            res = self.post(f'{base}/auth/{path}', {'email': email, 'code': code})
            self.assertEqual(res.status_code, 429)
            self.assertIn('Please ask for a new code', str(res.data))
            code = PasswordResetCode.issue(email).code
            self.assertEqual(self.post(f'{base}/auth/{path}', {'email': email, 'code': code}).status_code, 200)

    def test_sign_up_codes_stop_working_too(self):
        code = PasswordResetCode.issue('new@example.com').code
        body = {'full_name': 'N', 'email': 'new@example.com', 'password': OLD}
        for _ in range(5):
            self.assertEqual(self.post(f'{APP}/auth/register', {**body, 'code': '00000'}).status_code, 400)
        self.assertEqual(self.post(f'{APP}/auth/register', {**body, 'code': code}).status_code, 429)

    def test_asking_for_codes_again_and_again_is_limited(self):
        ask = lambda: self.post(f'{APP}/auth/forgot-password', {'email': 'ana@example.com'}).status_code
        self.assertEqual([ask() for _ in range(6)], [200] * 5 + [429])
        self.assertEqual(self.post(f'{PANEL}/auth/forgot-password', {'email': 'boss@example.com'}).status_code, 200)
        PasswordResetCode.objects.update(created_at=timezone.now() - timedelta(hours=2))
        self.assertEqual([ask() for _ in range(6)], [200] * 5 + [429])
        PasswordResetCode.objects.update(created_at=timezone.now() - timedelta(hours=2))
        self.assertEqual(ask(), 429)  # ten in one day

    def test_wrong_passwords_make_the_next_try_wait(self):
        for base, email in ((APP, 'ana@example.com'), (PANEL, 'boss@example.com')):
            for _ in range(5):
                self.assertEqual(self.login('wrong', email, base).status_code, 401)
            res = self.login(OLD, email, base)  # even the right one has to wait
            self.assertEqual(res.status_code, 429)
            self.assertIn('Please wait a minute', str(res.data))
            with self.later(seconds=61):
                self.assertEqual(self.login('wrong', email, base).status_code, 401)
                self.assertIn('wait 2 minutes', str(self.login(OLD, email, base).data))
            with self.later(minutes=4):
                self.assertEqual(self.login(OLD, email, base).status_code, 200)
            self.assertFalse(SignInGuard.objects.exists())

    def test_the_wait_is_never_longer_than_fifteen_minutes(self):
        SignInGuard.objects.create(email='ana@example.com', failures=400)
        self.login('wrong')
        self.assertIn('wait 15 minutes', str(self.login(OLD).data))

    def test_one_person_waiting_does_not_stop_others(self):
        for _ in range(6):
            self.login('wrong')
        self.assertEqual(self.login(OLD, 'boss@example.com', PANEL).status_code, 200)

    def test_django_admin_waits_too(self):
        User.objects.filter(pk=self.boss.pk).update(is_superuser=True)
        for _ in range(5):
            self.assertFalse(self.client.login(email='boss@example.com', password='wrong'))
        self.assertFalse(self.client.login(email='boss@example.com', password=OLD))

    def test_a_reset_password_ends_the_wait(self):
        for _ in range(6):
            self.login('wrong')
        token = PasswordResetCode.verify_code('ana@example.com', PasswordResetCode.issue('ana@example.com').code)
        self.post(f'{APP}/auth/reset-password', {'email': 'ana@example.com', 'reset_token': token, 'password': NEW})
        self.assertEqual(self.login(NEW).status_code, 200)


class SignOutTests(SecurityTestCase):
    def session(self, email='ana@example.com', base=APP):
        """A sign-in from a while ago."""
        past = timezone.now() - timedelta(minutes=5)
        with mock.patch('rest_framework_simplejwt.tokens.aware_utcnow', return_value=past):
            data = self.login(OLD, email, base).data
        return data['data'] if base == APP else data

    def works(self, token, url=f'{APP}/me'):
        return self.client.get(url, HTTP_AUTHORIZATION=f'Bearer {token}').status_code == 200

    def refreshes(self, token):
        return self.post(f'{APP}/auth/token/refresh', {'refresh': token}).status_code == 200

    def test_changing_the_password_keeps_only_this_device(self):
        phone, tablet = self.session(), self.session()
        self.assertTrue(self.works(tablet['access']) and self.refreshes(tablet['refresh']))
        res = self.post(f'{APP}/auth/change-password', {'old_password': OLD, 'new_password': NEW}, phone['access'])
        self.assertEqual(res.status_code, 200)
        for old in (phone, tablet):
            self.assertFalse(self.works(old['access']))
            self.assertFalse(self.refreshes(old['refresh']))
        self.assertTrue(self.works(res.data['data']['access']))
        self.assertTrue(self.refreshes(res.data['data']['refresh']))

    def test_a_reset_signs_out_every_device(self):
        phone = self.session()
        token = PasswordResetCode.verify_code('ana@example.com', PasswordResetCode.issue('ana@example.com').code)
        res = self.post(f'{APP}/auth/reset-password', {'email': 'ana@example.com', 'reset_token': token, 'password': NEW})
        self.assertEqual(res.status_code, 200)
        self.assertFalse(self.works(phone['access']) or self.refreshes(phone['refresh']))
        self.assertEqual(self.login(NEW).status_code, 200)

    def test_the_panel_keeps_only_this_browser(self):
        mine, other = self.session('boss@example.com', PANEL), self.session('boss@example.com', PANEL)
        res = self.post(f'{PANEL}/account/password', {'currentPassword': OLD, 'newPassword': NEW}, mine['token'])
        url = f'{PANEL}/auth/me'
        self.assertFalse(self.works(mine['token'], url) or self.works(other['token'], url))
        self.assertTrue(self.works(res.data['token'], url))

    def test_other_changes_sign_nobody_out(self):
        phone = self.session()
        self.client.patch(f'{APP}/me', {'full_name': 'Ana'}, format='json', HTTP_AUTHORIZATION=f'Bearer {phone["access"]}')
        self.ana.refresh_from_db()
        self.ana.save()
        self.assertTrue(self.works(phone['access']) and self.refreshes(phone['refresh']))

    def test_a_deleted_account_cannot_refresh(self):
        phone = self.session()
        self.ana.delete()
        self.assertFalse(self.refreshes(phone['refresh']))


class PasswordRuleTests(SecurityTestCase):
    def test_short_and_common_passwords_are_refused(self):
        for password in ('123456', 'short-1', '12345678', 'password1'):
            self.client.force_authenticate(self.ana)
            res = self.post(f'{APP}/auth/change-password', {'old_password': OLD, 'new_password': password})
            self.assertEqual(res.status_code, 400, password)
            self.client.force_authenticate(self.boss)
            res = self.post(f'{PANEL}/account/password', {'currentPassword': OLD, 'newPassword': password})
            self.assertEqual(res.status_code, 400, password)
            res = self.post(f'{PANEL}/administrators', {'name': 'N', 'email': 'n@example.com', 'password': password})
            self.assertEqual(res.status_code, 400, password)

    def test_the_reason_is_in_the_app_language(self):
        self.client.force_authenticate(self.ana)
        for password in ('123456', '12345678'):
            res = self.client.post(
                f'{APP}/auth/change-password', {'old_password': OLD, 'new_password': password},
                format='json', HTTP_ACCEPT_LANGUAGE='es')
            self.assertIn('contraseña', res.data['message'])
            self.assertNotIn('password', res.data['message'])

    def test_people_with_an_old_short_password_can_still_sign_in(self):
        self.ana.set_password('123456')
        self.ana.save()
        self.assertEqual(self.login('123456').status_code, 200)
