import re
from datetime import timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import EARLIER_PLANS, Child, Plan, User
from common.testing import MediaTestCase, png, recording, video

from .apple import AppleError
from .plans import OFFERED, PLANS, longest, media_limit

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
        self.assertEqual(self.user.plan, 'Silver')
        self.assertTrue(self.user.is_paid)

    @mock.patch('billing.api.fetch_transaction')
    def test_expired_or_revoked_stays_basic(self, fetch):
        fetch.return_value = tx(expires_at=timezone.now() - timedelta(days=1))
        self.assertEqual(self.post().status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.effective_plan, 'Basic')
        fetch.return_value = tx(revoked=True)
        self.post()
        self.user.refresh_from_db()
        self.assertEqual(self.user.plan, 'Basic')

    @mock.patch('billing.api.fetch_transaction')
    def test_one_purchase_cannot_unlock_two_accounts(self, fetch):
        fetch.return_value = tx()
        self.post()
        self.client.force_authenticate(self.other)
        res = self.post()
        self.assertEqual(res.status_code, 400)
        self.other.refresh_from_db()
        self.assertEqual(self.other.plan, 'Basic')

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


def upload(kind, seconds=30):
    return {'photo': png, 'video': lambda: video(seconds), 'audio': lambda: recording(seconds)}[kind]()


class PlanListTests(APITestCase):
    def test_the_app_gets_what_the_client_set(self):
        """The table in the client's PDF, with the video and storage limits of 30 December 2026."""
        plans = self.client.get(f'{API}/plans').json()['data']
        table = [
            ('Basic', 0, 0, 1, 1, 1, 60, 0, 0, 1),
            ('Silver', 3.99, 29.99, 3, 5, 5, 300, 1, 180, 15),
            ('Gold', 6.99, 49.99, None, 20, 10, 600, 3, 180, 30),
        ]
        keys = ('id', 'price', 'price_year', 'max_children', 'max_photos', 'max_audio', 'max_audio_seconds',
                'max_videos', 'max_video_seconds', 'storage_gb')
        self.assertEqual([tuple(p[k] for k in keys) for p in plans], table)
        self.assertEqual([p['interval'] for p in plans], [None, 'month', 'month'])

    def test_texts_say_the_same_numbers_as_the_limits(self):
        for plan in map(PLANS.get, OFFERED):
            limits = [plan['max_photos'], plan['max_videos'], plan['max_audio']]
            numbers = [int(n) for n in re.findall(r'\d+', ' '.join(plan['features']))]
            self.assertEqual(numbers, [n for n in limits if n], plan['id'])


@override_settings(PLAN_TESTING=True)
class ChangePlanTests(MediaTestCase):
    def setUp(self):
        self.user = User.objects.create_user('mama@example.com', 'secret-mama-1')
        self.mia, self.leo = (
            Child.objects.create(user=self.user, name=name, order=i) for i, name in enumerate(('Mia', 'Leo'))
        )
        self.client.force_authenticate(self.user)

    def change(self, plan, **headers):
        return self.client.post(f'{API}/subscription/change', {'plan': plan}, format='json', **headers)

    def me(self):
        return self.client.get(f'{API}/me').json()['data']

    def add(self, kind, day='2026-11-05', *, seconds=30, said=True, child=None, **headers):
        body = {'kind': kind, 'file': upload(kind, seconds)}
        if said and kind != 'photo':
            body['seconds'] = str(seconds)
        return self.client.post(
            f'{API}/entries/{day}/media?child={(child or self.mia).id}', body, format='multipart', **headers)

    def kinds(self, day='2026-11-05'):
        entry = self.client.get(f'{API}/entries/{day}?child={self.mia.id}').json()['data']
        return [m['kind'] for m in entry['media']]

    def test_every_plan_allows_exactly_what_it_says(self):
        for number, plan in enumerate(OFFERED, start=1):
            res = self.change(plan)
            self.assertEqual((res.status_code, res.json()['data']['plan']['id']), (200, plan))
            self.assertEqual(self.me()['plan'], PLANS[plan])
            for kind in KINDS:
                limit = media_limit(self.user, kind)
                for child in (self.mia, self.leo):  # each has the whole allowance
                    with self.subTest(plan=plan.value, kind=kind, child=child.name):
                        codes = [self.add(kind, f'2026-11-0{number}', child=child).status_code
                                 for _ in range(limit + 1)]
                        self.assertEqual(codes, [201] * limit + [403])

    def test_videos_and_recordings_can_be_as_long_as_the_plan_says(self):
        for number, plan in enumerate(OFFERED, start=1):
            self.change(plan)
            for kind in ('video', 'audio'):
                most = longest(self.user, kind)
                if not most:
                    continue
                with self.subTest(plan=plan.value, kind=kind):
                    day = f'2026-11-0{number}'
                    self.assertEqual(self.add(kind, day, seconds=most + 5).status_code, 403)
                    kept = self.add(kind, day, seconds=most + 0.4)
                    self.assertEqual(kept.status_code, 201)
                    self.assertEqual(kept.json()['data']['media'][-1]['seconds'], most + 0.4)

    def test_a_refused_length_says_why_and_leaves_nothing(self):
        res = self.add('audio', seconds=75)
        self.assertEqual(res.json()['message'], 'The Basic plan allows recordings of up to 1 min.')
        self.change(Plan.SILVER)
        res = self.add('video', seconds=200, HTTP_ACCEPT_LANGUAGE='es')
        self.assertEqual(res.json()['message'], 'El plan Plata permite videos de hasta 3 min.')
        self.assertEqual(self.client.get(f'{API}/entries/2026-11-05?child={self.mia.id}').status_code, 404)

    def test_the_app_cannot_say_another_length_than_the_file(self):
        res = self.client.post(
            f'{API}/entries/2026-11-05/media?child={self.mia.id}',
            {'kind': 'audio', 'file': recording(300), 'seconds': '10'}, format='multipart')
        self.assertEqual(res.status_code, 403)

    def test_a_file_without_a_length_goes_by_what_the_app_says(self):
        def add(day, said):
            return self.client.post(
                f'{API}/entries/{day}/media?child={self.mia.id}',
                {'kind': 'audio', 'file': SimpleUploadedFile('a.mp3', b'sound', 'audio/mpeg'), 'seconds': said},
                format='multipart')
        self.assertEqual(add('2026-11-01', '200').status_code, 403)
        self.assertEqual(add('2026-11-01', '20').json()['data']['media'][0]['seconds'], 20)
        for i, nonsense in enumerate(('nan', 'inf', '-5', 'abc', ''), start=2):
            res = add(f'2026-11-0{i}', nonsense)
            self.assertEqual((res.status_code, res.json()['data']['media'][0]['seconds']), (201, None))

    def test_earlier_app_versions_keep_their_long_recordings_while_testing(self):
        """They record 5 minutes on every plan and delete what is refused."""
        self.assertEqual(self.add('audio', seconds=290, said=False).status_code, 201)
        with self.settings(PLAN_TESTING=False):
            self.assertEqual(self.add('audio', '2026-11-06', seconds=290, said=False).status_code, 403)

    def test_a_smaller_plan_keeps_everything_but_adds_nothing(self):
        self.change(Plan.GOLD)
        before = ['photo'] * 6 + ['video', 'video'] + ['audio'] * 5
        for kind in before:
            self.assertEqual(self.add(kind, seconds=60).status_code, 201)
        self.change(Plan.SILVER)
        self.assertEqual(self.kinds(), before)
        self.assertEqual([self.add(kind).status_code for kind in KINDS], [403] * 3)
        # Two photos less than the six: there is room for one again.
        entry = self.client.get(f'{API}/entries/2026-11-05?child={self.mia.id}').json()['data']
        for media in entry['media'][:2]:
            self.client.delete(f"{API}/media/{media['id']}")
        self.assertEqual([self.add('photo').status_code for _ in range(2)], [201, 403])
        # Another day has its own allowance.
        self.assertEqual(self.add('photo', '2026-11-06').status_code, 201)

    def test_earlier_names_still_work(self):
        for earlier, now in EARLIER_PLANS.items():
            res = self.change(earlier)
            self.assertEqual((res.status_code, res.json()['data']['plan']['id']), (200, now), earlier)
        # A server of the version before may write one while the new one starts.
        User.objects.filter(pk=self.user.pk).update(test_plan='Pro', plan='Free')
        self.user.refresh_from_db()
        self.assertEqual(self.me()['plan']['id'], 'Gold')
        with self.settings(PLAN_TESTING=False):
            self.assertEqual(self.me()['plan']['id'], 'Basic')

    def test_the_setting_ends_the_test_for_everyone(self):
        self.assertTrue(self.me()['plan_testing'])
        self.change(Plan.GOLD)
        with self.settings(PLAN_TESTING=False):
            me = self.me()
            self.assertEqual((me['plan']['id'], me['plan_testing']), ('Basic', False))
            self.assertEqual(self.add('video').status_code, 403)
            res = self.change(Plan.GOLD)
            self.assertEqual(res.status_code, 403)
            self.assertEqual(res.json()['message'], 'Plans cannot be changed yet. You have not been charged.')

    def test_a_plan_that_was_paid_for_comes_back(self):
        User.objects.filter(pk=self.user.pk).update(plan=Plan.SILVER)
        self.user.refresh_from_db()
        self.change(Plan.BASIC)
        self.assertEqual((self.me()['plan']['id'], self.user.is_paid), ('Basic', False))
        with self.settings(PLAN_TESTING=False):
            self.assertEqual((self.me()['plan']['id'], self.user.is_paid), ('Silver', True))

    def test_only_offered_plans_and_only_when_signed_in(self):
        for plan in ('gold', '', None, ['Gold'], {'id': 'Gold'}, 3):
            self.assertEqual(self.change(plan).status_code, 400, plan)
        self.assertEqual(self.me()['plan']['id'], 'Basic')
        self.client.force_authenticate(None)
        self.assertEqual(self.change(Plan.GOLD).status_code, 401)

    def test_messages_in_spanish(self):
        spanish = {'HTTP_ACCEPT_LANGUAGE': 'es'}
        self.assertEqual(self.add('video', **spanish).json()['message'],
                         'Los recuerdos en video no están incluidos en el plan Básico.')
        self.assertEqual(self.change(Plan.SILVER, **spanish).json()['message'], 'Plan cambiado.')
        for _ in range(5):
            self.add('photo')
        self.assertEqual(self.add('photo', **spanish).json()['message'], 'El plan Plata permite 5 fotos por día.')


@override_settings(PLAN_TESTING=True)
class ChildLimitTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user('mama@example.com', 'secret-mama-1')
        self.client.force_authenticate(self.user)

    def plan(self, plan):
        User.objects.filter(pk=self.user.pk).update(test_plan=plan)
        self.user.refresh_from_db()

    def add(self, name, **headers):
        return self.client.post(f'{API}/me/children', {'name': name}, format='json', **headers)

    def names(self, names):
        return self.client.put(f'{API}/me/children', {'children': names}, format='json')

    def there(self):
        return list(self.user.children.values_list('name', flat=True))

    def test_every_plan_has_room_for_the_children_it_says(self):
        for plan, room in ((Plan.BASIC, 1), (Plan.SILVER, 3)):
            self.user.children.all().delete()
            self.plan(plan)
            codes = [self.add(f'Child {i}').status_code for i in range(room + 1)]
            self.assertEqual(codes, [201] * room + [403], plan)
        self.plan(Plan.GOLD)
        self.assertEqual({self.add(f'More {i}').status_code for i in range(12)}, {201})

    def test_the_message_says_how_many(self):
        self.add('Mia')
        self.assertEqual(self.add('Leo').json()['message'],
                         'The Basic plan includes 1 child. With a bigger plan you can add more.')
        self.plan(Plan.SILVER)
        for name in ('Leo', 'Ana'):
            self.add(name)
        self.assertEqual(self.add('Noa', HTTP_ACCEPT_LANGUAGE='es').json()['message'],
                         'El plan Plata incluye 3 hijos. Con un plan más grande puedes añadir más.')

    def test_children_who_are_there_stay_and_can_be_written_about(self):
        self.plan(Plan.SILVER)
        ids = [self.add(name).json()['data']['id'] for name in ('Mia', 'Leo', 'Ana')]
        self.plan(Plan.BASIC)
        self.assertEqual(self.there(), ['Mia', 'Leo', 'Ana'])
        note = self.client.put(f'{API}/entries/2026-11-05?child={ids[2]}', {'note': 'First steps'}, format='json')
        self.assertEqual(note.status_code, 201)
        renamed = self.client.patch(f'{API}/me/children/{ids[1]}', {'name': 'Leon'}, format='json')
        self.assertEqual(renamed.status_code, 200)
        self.client.delete(f'{API}/me/children/{ids[1]}')
        self.assertEqual(self.add('Noa').status_code, 403)

    def test_app_versions_that_send_all_names_have_the_same_limit(self):
        self.assertEqual(self.names(['Mia']).status_code, 200)
        self.assertEqual(self.names(['Mia', 'Leo']).status_code, 403)
        self.assertEqual(self.there(), ['Mia'])
        self.assertEqual(self.names(['Maya']).status_code, 200)
        self.plan(Plan.SILVER)
        self.names(['Maya', 'Leo', 'Ana'])
        self.plan(Plan.BASIC)
        # Renaming and removing still work with more children than the plan has now.
        self.assertEqual(self.names(['Maya', 'Leon', 'Ana']).status_code, 200)
        self.assertEqual(self.names(['Maya', 'Leon']).status_code, 200)
        self.assertEqual(self.there(), ['Maya', 'Leon'])
