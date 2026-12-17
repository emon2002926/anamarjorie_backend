from datetime import timedelta
from unittest import mock

from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User

from .apple import AppleError

URL = '/api/v1/subscription/verify'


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
