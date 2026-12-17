"""App Store Server API client — verifies a transaction directly with Apple.

The app only sends a transaction id. We ask Apple what it really is, so a
forged request cannot unlock premium.
https://developer.apple.com/documentation/appstoreserverapi
"""

import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

import jwt
from django.conf import settings

PRODUCTION = 'https://api.storekit.itunes.apple.com'
SANDBOX = 'https://api.storekit-sandbox.itunes.apple.com'


class AppleError(Exception):
    """Raised with a message that is safe to show the user."""


def _configured():
    return all(
        [
            settings.APPLE_BUNDLE_ID,
            settings.APPLE_ISSUER_ID,
            settings.APPLE_KEY_ID,
            settings.APPLE_PRIVATE_KEY_PATH,
        ]
    )


def _token():
    with open(settings.APPLE_PRIVATE_KEY_PATH, 'rb') as f:
        key = f.read()
    now = int(time.time())
    return jwt.encode(
        {
            'iss': settings.APPLE_ISSUER_ID,
            'iat': now,
            'exp': now + 1200,
            'aud': 'appstoreconnect-v1',
            'bid': settings.APPLE_BUNDLE_ID,
        },
        key,
        algorithm='ES256',
        headers={'kid': settings.APPLE_KEY_ID},
    )


def _get(base, transaction_id):
    req = urllib.request.Request(
        f'{base}/inApps/v1/transactions/{transaction_id}',
        headers={'Authorization': f'Bearer {_token()}'},
    )
    with urllib.request.urlopen(req, timeout=15) as res:
        return json.loads(res.read())


def fetch_transaction(transaction_id):
    """Returns Apple's decoded transaction for [transaction_id].

    Production is tried first, then sandbox (TestFlight and App Review use
    sandbox purchases against the production build).
    """
    if not _configured():
        raise AppleError('Subscriptions are not configured on the server yet.')
    transaction_id = ''.join(ch for ch in str(transaction_id) if ch.isdigit())
    if not transaction_id:
        raise AppleError('Missing transaction id.')

    payload = None
    for base in (PRODUCTION, SANDBOX):
        try:
            payload = _get(base, transaction_id)
            break
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                continue  # not found in this environment
            raise AppleError('The App Store could not be reached. Please try again.')
        except (urllib.error.URLError, TimeoutError):
            raise AppleError('The App Store could not be reached. Please try again.')
    if payload is None:
        raise AppleError('This purchase was not found in the App Store.')

    # The body came straight from Apple over TLS with our own credentials, so
    # the signed payload is decoded without re-checking its certificate chain.
    info = jwt.decode(
        payload['signedTransactionInfo'],
        options={'verify_signature': False},
        algorithms=['ES256'],
    )
    if info.get('bundleId') != settings.APPLE_BUNDLE_ID:
        raise AppleError('This purchase belongs to a different app.')

    def _ms(value):
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc) if value else None

    return {
        'product_id': info.get('productId', ''),
        'original_transaction_id': str(info.get('originalTransactionId', '')),
        'expires_at': _ms(info.get('expiresDate')),
        'revoked': bool(info.get('revocationDate')),
        'is_trial': info.get('offerType') == 1,
        'environment': info.get('environment', ''),
    }
