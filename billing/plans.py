"""Fixed subscription plans. Prices and limits are placeholders until the
client confirms them — change them here only."""

from accounts.models import Plan

PLANS = {
    Plan.FREE: {
        'id': Plan.FREE.value,
        'name': 'Free',
        'price': 0,
        'currency': 'USD',
        'interval': None,
        'max_photos': 1,
        'max_videos': 0,
        'max_audio': 1,
        'own_backgrounds': False,
        'features': [
            'One diary page every day',
            '1 photo per day',
            'Daily inspiration from your region',
        ],
    },
    Plan.MONTHLY: {
        'id': Plan.MONTHLY.value,
        'name': 'Monthly',
        'price': 4.99,
        'currency': 'USD',
        'interval': 'month',
        'max_photos': 5,
        'max_videos': 1,
        'max_audio': 1,
        'own_backgrounds': True,
        'features': [
            'Up to 5 photos per day',
            'Video and audio memories',
            'Use your own photos as diary backgrounds',
        ],
    },
    Plan.YEARLY: {
        'id': Plan.YEARLY.value,
        'name': 'Yearly',
        'price': 49.99,
        'currency': 'USD',
        'interval': 'year',
        'max_photos': 5,
        'max_videos': 1,
        'max_audio': 1,
        'own_backgrounds': True,
        'features': [
            'Everything in Monthly',
            'Two months free compared to monthly',
        ],
    },
}


def plan_for(user):
    return PLANS[user.effective_plan]


def media_limit(user, kind):
    return plan_for(user)[f'max_{"audio" if kind == "audio" else kind + "s"}']
