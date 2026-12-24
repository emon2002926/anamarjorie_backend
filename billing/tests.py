import re
from datetime import timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Plan, User
from common.testing import MediaTestCase, png

from .apple import AppleError
from .plans import OFFERED, PLANS, media_limit

API = '/api/v1'
URL = f'{API}/subscription/verify'
KINDS = ('photo', 'video', 'audio')


def tx(**over):
    base = {
        'product_id': 'my_time_monthly',
        'original_transaction_id': '1000',
        'expires_at': timezone.now() + timedelta(days=30),
        'revoked': False,
        'is_trial': True,
        'environment': 'Sandbox',
    }
    return {**base, **over}


class VerifySubscriptionTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email='a@example.com', password='x')
        self.other = User.objects.create_user(email='b@example.com', password='x')
        self.client.force_authenticate(self.user)

    def post(self, **over):
        body = {'platform': 'ios', 'product_id': 'my_time_monthly', 'proof': 'jws', 'transaction_id': '1'}
        return self.client.post(URL, {**body, **over}, format='json')

    @mock.patch('billing.api.fetch_transaction')
    def test_active_purchase_unlocks_the_plan(self, fetch):
        fetch.return_value = tx()
        res = self.post()
        self.assertEqual(res.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.plan, 'Monthly')
        self.assertTrue(self.user.is_paid)

    @mock.patch('billing.api.fetch_transaction')
    def test_expired_or_revoked_stays_free(self, fetch):
        fetch.return_value = tx(expires_at=timezone.now() - timedelta(days=1))
        self.assertEqual(self.post().status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.effective_plan, 'Free')
        fetch.return_value = tx(revoked=True)
        self.post()
        self.user.refresh_from_db()
        self.assertEqual(self.user.plan, 'Free')

    @mock.patch('billing.api.fetch_transaction')
    def test_one_purchase_cannot_unlock_two_accounts(self, fetch):
        fetch.return_value = tx()
        self.post()
        self.client.force_authenticate(self.other)
        res = self.post()
        self.assertEqual(res.status_code, 400)
        self.other.refresh_from_db()
        self.assertEqual(self.other.plan, 'Free')

    @mock.patch('billing.api.fetch_transaction')
    def test_unknown_product_and_apple_errors_are_rejected(self, fetch):
        fetch.return_value = tx(product_id='something_else')
        self.assertEqual(self.post().status_code, 400)
        fetch.side_effect = AppleError('nope')
        self.assertEqual(self.post().status_code, 400)

    def test_requires_login_and_ios(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.post().status_code, 401)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.post(platform='android').status_code, 400)


def upload(kind):
    if kind == 'photo':
        return png()
    name, content_type = {'video': ('clip.mp4', 'video/mp4'), 'audio': ('voice.m4a', 'audio/mp4')}[kind]
    return SimpleUploadedFile(name, b'fake-bytes', content_type=content_type)


class PlanListTests(APITestCase):
    def test_the_app_gets_the_four_plans_smallest_first(self):
        plans = self.client.get(f'{API}/plans').json()['data']
        self.assertEqual([p['id'] for p in plans], ['Free', 'Standard', 'Premium', 'Pro'])
        # The app offers the next plan in the list to someone who reached a limit.
        for smaller, bigger in zip(plans, plans[1:]):
            for limit in ('max_photos', 'max_videos', 'max_audio', 'price'):
                self.assertLessEqual(smaller[limit], bigger[limit])

    def test_texts_say_the_same_numbers_as_the_limits(self):
        for plan in map(PLANS.get, OFFERED):
            limits = [plan['max_photos'], plan['max_videos'], plan['max_audio']]
            numbers = [int(n) for n in re.findall(r'\d+', ' '.join(plan['features']))]
            self.assertEqual(numbers, [n for n in limits if n], plan['id'])


@override_settings(PLAN_TESTING=True)
class ChangePlanTests(MediaTestCase):
    def setUp(self):
        self.user = User.objects.create_user('mama@example.com', 'secret-mama-1')
        self.client.force_authenticate(self.user)

    def change(self, plan, **headers):
        return self.client.post(f'{API}/subscription/change', {'plan': plan}, format='json', **headers)

    def me(self):
        return self.client.get(f'{API}/me').json()['data']

    def add(self, kind, day='2026-11-05', **headers):
        return self.client.post(
            f'{API}/entries/{day}/media', {'kind': kind, 'file': upload(kind)}, format='multipart', **headers)

    def kinds(self, day='2026-11-05'):
        return [m['kind'] for m in self.client.get(f'{API}/entries/{day}').json()['data']['media']]

    def test_every_plan_allows_exactly_what_it_says(self):
        for number, plan in enumerate(OFFERED, start=1):
            res = self.change(plan)
            self.assertEqual((res.status_code, res.json()['data']['plan']['id']), (200, plan))
            self.assertEqual(self.me()['plan'], PLANS[plan])
            for kind in KINDS:
                with self.subTest(plan=plan.value, kind=kind):
                    limit = media_limit(self.user, kind)
                    codes = [self.add(kind, f'2026-11-0{number}').status_code for _ in range(limit + 1)]
                    self.assertEqual(codes, [201] * limit + [403])

    def test_a_smaller_plan_keeps_everything_but_adds_nothing(self):
        self.change(Plan.PRO)
        for kind in ['photo'] * 4 + ['video', 'audio', 'audio']:
            self.assertEqual(self.add(kind).status_code, 201)
        self.change(Plan.STANDARD)
        self.assertEqual(self.kinds(), ['photo'] * 4 + ['video', 'audio', 'audio'])
        self.assertEqual([self.add(kind).status_code for kind in KINDS], [403] * 3)
        # Two photos less than the four: there is room for one again.
        for media in self.client.get(f'{API}/entries/2026-11-05').json()['data']['media'][:2]:
            self.client.delete(f"{API}/media/{media['id']}")
        self.assertEqual([self.add('photo').status_code for _ in range(2)], [201, 403])
        # Another day has its own allowance.
        self.assertEqual(self.add('photo', '2026-11-06').status_code, 201)

    def test_the_setting_ends_the_test_for_everyone(self):
        self.assertTrue(self.me()['plan_testing'])
        self.change(Plan.PRO)
        with self.settings(PLAN_TESTING=False):
            me = self.me()
            self.assertEqual((me['plan']['id'], me['plan_testing']), ('Free', False))
            self.assertEqual(self.add('video').status_code, 403)
            res = self.change(Plan.PRO)
            self.assertEqual(res.status_code, 403)
            self.assertEqual(res.json()['message'], 'Plans cannot be changed yet. You have not been charged.')

    def test_a_plan_that_was_paid_for_comes_back(self):
        User.objects.filter(pk=self.user.pk).update(plan=Plan.PREMIUM)
        self.user.refresh_from_db()
        self.change(Plan.FREE)
        self.assertEqual((self.me()['plan']['id'], self.user.is_paid), ('Free', False))
        with self.settings(PLAN_TESTING=False):
            self.assertEqual((self.me()['plan']['id'], self.user.is_paid), ('Premium', True))

    def test_only_offered_plans_and_only_when_signed_in(self):
        for plan in ('Monthly', 'pro', '', None, ['Pro'], {'id': 'Pro'}):
            self.assertEqual(self.change(plan).status_code, 400, plan)
        self.assertEqual(self.me()['plan']['id'], 'Free')
        self.client.force_authenticate(None)
        self.assertEqual(self.change(Plan.PRO).status_code, 401)

    def test_messages_in_spanish(self):
        spanish = {'HTTP_ACCEPT_LANGUAGE': 'es'}
        self.assertEqual(self.change(Plan.STANDARD, **spanish).json()['message'], 'Plan cambiado.')
        for _ in range(3):
            self.add('photo')
        self.assertEqual(self.add('photo', **spanish).json()['message'], 'El plan Estándar permite 3 fotos por día.')
        self.assertEqual(self.add('video', **spanish).json()['message'],
                         'Los recuerdos en video no están incluidos en el plan Estándar.')
