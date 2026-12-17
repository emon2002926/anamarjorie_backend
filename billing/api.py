"""Mobile API — in-app subscriptions."""

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError

from accounts.models import Plan
from accounts.serializers import user_payload
from common.responses import ok

from .apple import AppleError, fetch_transaction
from .models import StoreSubscription

# Store product id -> backend plan. Keep in sync with the app and the stores.
PLAN_BY_PRODUCT = {
    'my_time_monthly': Plan.MONTHLY,
    'my_time_yearly': Plan.YEARLY,
}


@api_view(['POST'])
def verify_subscription(request):
    """Verifies a store purchase and updates the signed-in user's plan.

    Body: {platform, product_id, proof, transaction_id}. Also used for
    Restore Purchases and for renewals the app receives while it is open.
    """
    user = request.user
    platform = str(request.data.get('platform', '')).lower()
    if platform != 'ios':
        raise ValidationError({'detail': 'Purchases on this platform are not supported yet.'})

    try:
        tx = fetch_transaction(request.data.get('transaction_id', ''))
    except AppleError as e:
        raise ValidationError({'detail': str(e)})

    plan = PLAN_BY_PRODUCT.get(tx['product_id'])
    if plan is None:
        raise ValidationError({'detail': 'Unknown subscription product.'})
    if tx['expires_at'] is None:
        raise ValidationError({'detail': 'This purchase is not a subscription.'})

    with transaction.atomic():
        existing = (
            StoreSubscription.objects.select_for_update()
            .filter(original_transaction_id=tx['original_transaction_id'])
            .first()
        )
        if existing and existing.user_id != user.id:
            raise ValidationError(
                {'detail': 'This subscription is already linked to another account.'}
            )

        StoreSubscription.objects.update_or_create(
            user=user,
            defaults={
                'platform': platform,
                'product_id': tx['product_id'],
                'original_transaction_id': tx['original_transaction_id'],
                'environment': tx['environment'],
                'is_trial': tx['is_trial'],
                'expires_at': tx['expires_at'],
            },
        )
        active = not tx['revoked'] and tx['expires_at'] > timezone.now()
        user.plan = plan if active else Plan.FREE
        user.plan_expires_at = tx['expires_at'] if active else None
        user.save(update_fields=['plan', 'plan_expires_at'])

    return ok(user_payload(user, request), 'Subscription updated.')
