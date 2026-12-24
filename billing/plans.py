"""Fixed subscription plans. Prices and limits are placeholders until the
client confirms them — change them here only: the app shows what is set here.
Older app versions show `features` as it is, so keep its numbers the same as the
limits."""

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
            '1 voice recording per day',
            'Daily inspiration from your region',
        ],
    },
    Plan.STANDARD: {
        'id': Plan.STANDARD.value,
        'name': 'Standard',
        'price': 2.99,
        'currency': 'USD',
        'interval': 'month',
        'max_photos': 3,
        'max_videos': 0,
        'max_audio': 1,
        'own_backgrounds': True,
        'features': [
            'Up to 3 photos per day',
            '1 voice recording per day',
        ],
    },
    Plan.PREMIUM: {
        'id': Plan.PREMIUM.value,
        'name': 'Premium',
        'price': 4.99,
        'currency': 'USD',
        'interval': 'month',
        'max_photos': 5,
        'max_videos': 1,
        'max_audio': 1,
        'own_backgrounds': True,
        'features': [
            'Up to 5 photos per day',
            '1 video and 1 voice recording per day',
        ],
    },
    Plan.PRO: {
        'id': Plan.PRO.value,
        'name': 'Pro',
        'price': 9.99,
        'currency': 'USD',
        'interval': 'month',
        'max_photos': 10,
        'max_videos': 3,
        'max_audio': 3,
        'own_backgrounds': True,
        'features': [
            'Up to 10 photos per day',
            '3 videos and 3 voice recordings per day',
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
            '1 video and 1 voice recording per day',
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

# What people can choose from, smallest first. Monthly and Yearly are only for
# accounts that still have them.
OFFERED = [Plan.FREE, Plan.STANDARD, Plan.PREMIUM, Plan.PRO]


def plan_for(user):
    return PLANS[user.effective_plan]


def media_limit(user, kind):
    return plan_for(user)[f'max_{"audio" if kind == "audio" else kind + "s"}']
