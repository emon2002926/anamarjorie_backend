"""However badly a request is formed, the answer is a clear error, never a crash."""

import json

from django.test import override_settings

from accounts.models import Child, SignInGuard, User
from content.models import Region

from .testing import MediaTestCase

BODIES = [b'[]', b'[1, 2]', b'"text"', b'5', b'null', b'true', b'{', b'\xff\xfe', b'{"a": NaN}']
VALUES = [
    None, 5, -1, 10**30, 1.5, True, [], [1], [[1]], [{}], [None], {}, {'a': 1},
    '', ' ', '\x00', 'a\x00b', '\ud800', '²', '9' * 400, 'x' * 20_000,
]
# Address, method and a body whose values are replaced one by one.
APP = [
    ('auth/register/send-code', 'post', {'email': 'n@example.com'}),
    ('auth/register', 'post', {
        'full_name': 'N', 'email': 'n@example.com', 'password': 'long-pass-91', 'code': '12345',
        'region': 1, 'children': ['A'],
    }),
    ('auth/login', 'post', {'email': 'ana@example.com', 'password': 'x'}),
    ('auth/token/refresh', 'post', {'refresh': 'x'}),
    ('auth/forgot-password', 'post', {'email': 'ana@example.com'}),
    ('auth/verify-otp', 'post', {'email': 'ana@example.com', 'code': '12345'}),
    ('auth/reset-password', 'post', {
        'email': 'ana@example.com', 'reset_token': 'x', 'password': 'long-pass-91',
    }),
    ('auth/change-password', 'post', {'old_password': 'x', 'new_password': 'long-pass-91'}),
    ('auth/account', 'delete', {'password': 'x'}),
    ('me', 'patch', {'full_name': 'N', 'address': 'x', 'region': 1, 'notifications_enabled': True}),
    ('me/children', 'post', {'name': 'A', 'birthday': '2024-02-29'}),
    ('me/children/1', 'patch', {'name': 'A', 'birthday': '2024-02-29'}),
    ('me/children/1/photo', 'post', {'image': 'x'}),
    ('me/children', 'put', {'children': ['A']}),
    ('entries/2026-12-01', 'put', {'note': 'x'}),
    ('entries/2026-12-01?child=1', 'put', {'note': 'x'}),
    ('favorites', 'post', {'date': '2026-12-01'}),
    ('subscription/verify', 'post', {
        'platform': 'ios', 'product_id': 'x', 'proof': 'x', 'transaction_id': '1',
    }),
    ('subscription/change', 'post', {'plan': 'Pro'}),
]
PANEL = [
    ('auth/login', 'post', {'email': 'boss@example.com', 'password': 'x', 'remember': True}),
    ('auth/forgot-password', 'post', {'email': 'boss@example.com'}),
    ('auth/verify-code', 'post', {'email': 'boss@example.com', 'code': '12345'}),
    ('auth/reset-password', 'post', {
        'email': 'boss@example.com', 'resetToken': 'x', 'newPassword': 'long-pass-91',
        'confirmPassword': 'long-pass-91',
    }),
    ('administrators', 'post', {
        'name': 'N', 'email': 'n@example.com', 'password': 'long-pass-91', 'role': 'Admin',
    }),
    ('account', 'put', {'name': 'Boss', 'email': 'boss@example.com', 'phone': '1'}),
    ('account/password', 'post', {'currentPassword': 'x', 'newPassword': 'long-pass-91'}),
    ('inspirations/1', 'put', {'text': 'x'}),
]
QUERY_VALUES = ['', '²', '-1', '0', '9' * 30, 'x', '2026-13', '0000-01', '9999-12', '2026-1-1', '%00', '#²', '#' + '9' * 30]
APP_QUERIES = [
    'entries?month=', 'entries?limit=', 'entries?child=', 'inspirations?month=', 'days/2026-12-01?child=',
    'home?child=', 'gallery?child=', 'gallery?month=', 'gallery?offset=', 'gallery?kind=', 'gallery?search=',
]
PANEL_QUERIES = [
    'users?search=', 'users?page=', 'users?limit=', 'payments?sort=', 'regions?language=',
    'inspirations?language=',
]
PATHS = [
    ('get', '/api/v1/days/{}'), ('get', '/api/v1/entries/{}'), ('delete', '/api/v1/favorites/{}'),
    ('get', '/api/v1/pages/{}'), ('delete', '/api/v1/media/{}'), ('delete', '/api/v1/me/children/{}'),
    ('get', '/api/admin/users/{}'),
    ('get', '/api/admin/regions/{}/photos'), ('delete', '/api/admin/regions/1/photos/{}'),
    ('delete', '/api/admin/inspirations/{}'), ('delete', '/api/admin/administrators/{}'),
    ('get', '/media/{}'),
]
PATH_VALUES = ['0', '9' * 30, 'x', '0001-01-01', '9999-12-31', '%00', '..%2f..%2fdb.sqlite3', '%F0%9F%98%80']


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'], PLAN_TESTING=True)
class BadRequestTests(MediaTestCase):
    def setUp(self):
        self.client.raise_request_exception = False
        region = Region.objects.first() or Region.objects.create(name='London', slug='london')
        self.ana = User.objects.create_user('ana@example.com', 'long-pass-91', region=region)
        Child.objects.create(id=1, user=self.ana, name='A')
        self.boss = User.objects.create_user(
            'boss@example.com', 'long-pass-91', is_staff=True, admin_role=User.AdminRole.SUPER_ADMIN,
        )
        self.crashes, self.sent = [], 0

    def send(self, method, url, body=None, **extra):
        SignInGuard.objects.all().delete()  # waiting would hide a crash
        self.sent += 1
        data = json.dumps(body).encode() if isinstance(body, dict) else body
        kwargs = {'data': data, 'content_type': 'application/json'} if data is not None else {}
        response = getattr(self.client, method)(url, **kwargs, **extra)
        if response.status_code >= 500 and response.status_code != 503:
            self.crashes.append(f'{method.upper()} {url} {str(body)[:90]}')
        return response

    def check_bodies(self, base, addresses, user):
        for path, method, good in addresses:
            for signed_in in (True, False):
                self.client.force_authenticate(user if signed_in else None)
                for body in BODIES:
                    self.send(method, base + path, body)
            self.client.force_authenticate(user)
            for key in good:
                for value in VALUES:
                    self.send(method, base + path, {**good, key: value})
        self.assertGreater(self.sent, 500)
        self.assertEqual(self.crashes, [])

    def test_app_bodies(self):
        self.check_bodies('/api/v1/', APP, self.ana)

    def test_panel_bodies(self):
        self.check_bodies('/api/admin/', PANEL, self.boss)

    def test_addresses_and_filters(self):
        for base, user, queries in (
            ('/api/v1/', self.ana, APP_QUERIES), ('/api/admin/', self.boss, PANEL_QUERIES),
        ):
            self.client.force_authenticate(user)
            for query in queries:
                for value in QUERY_VALUES:
                    self.send('get', base + query + value.replace('#', '%23'))
        for method, url in PATHS:
            self.client.force_authenticate(self.boss if '/admin/' in url else self.ana)
            for value in PATH_VALUES:
                self.send(method, url.format(value))
        self.client.force_authenticate(self.ana)
        for offset in ('²', '9' * 30, '-1', 'x'):
            self.send('get', '/api/v1/today', HTTP_X_UTC_OFFSET_MINUTES=offset)
        self.assertEqual(self.crashes, [])
