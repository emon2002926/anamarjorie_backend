"""The subscription plans, as the client set them in December 2026. Change prices
and limits here only: the app shows what is set here. Everything "a day" counts for
each child."""

from django.db.models import Sum

from accounts.models import Plan


def _plan(plan, price, price_year, *, children, photos, videos, audio, video_minutes, audio_minutes, storage_gb):
    paid = price > 0
    return {
        'id': plan.value,
        'name': plan.label,
        'price': price,
        'price_year': price_year,
        'currency': 'USD',
        'interval': 'month' if paid else None,
        'max_children': children,  # None: as many as they like
        'max_photos': photos,
        'max_videos': videos,
        'max_audio': audio,
        'max_video_seconds': video_minutes * 60,
        'max_audio_seconds': audio_minutes * 60,
        'storage_gb': storage_gb,
        'own_backgrounds': paid,
        # Only the first app versions show these. Later ones write their own from the limits.
        'features': [
            _up_to(photos, 'photo'),
            *([_up_to(videos, 'video')] if videos else []),
            _up_to(audio, 'voice recording'),
        ],
    }


def _up_to(count, noun):
    return f'1 {noun} per day' if count == 1 else f'Up to {count} {noun}s per day'


PLANS = {
    Plan.BASIC: _plan(
        Plan.BASIC, 0, 0, children=1, photos=1, videos=0, audio=1,
        video_minutes=0, audio_minutes=1, storage_gb=1),
    Plan.SILVER: _plan(
        Plan.SILVER, 3.99, 29.99, children=3, photos=5, videos=1, audio=5,
        video_minutes=1, audio_minutes=5, storage_gb=20),
    Plan.GOLD: _plan(
        Plan.GOLD, 6.99, 49.99, children=None, photos=20, videos=5, audio=10,
        video_minutes=3, audio_minutes=10, storage_gb=100),
}

# What people can choose from, smallest first.
OFFERED = [Plan.BASIC, Plan.SILVER, Plan.GOLD]


def plan_for(user):
    return PLANS[user.effective_plan]


def media_limit(user, kind):
    """How many files of [kind] a child can have on one day."""
    return plan_for(user)[f'max_{"audio" if kind == "audio" else kind + "s"}']


def longest(user, kind):
    """How many seconds a video or recording can last."""
    return plan_for(user)[f'max_{kind}_seconds']


def storage(user):
    """How many bytes of files the user keeps, and how many the plan has room for."""
    from diary.models import EntryMedia  # diary builds on this module

    used = EntryMedia.objects.filter(entry__user=user).aggregate(total=Sum('size'))['total'] or 0
    return {'used': used, 'total': plan_for(user)['storage_gb'] * 1024**3}
