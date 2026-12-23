"""Mobile API — the home page: the feature card and the latest memories."""

from rest_framework.decorators import api_view

from common.images import image_fields
from common.responses import ok

from .api import _today
from .models import DayFavorite, DiaryEntry
from .services import DayResolver

HOME_MEMORIES = 4

FEATURE_TITLES = {'en': 'Daily Inspiration', 'es': 'Inspiración del día'}


def _thumbnail_url(request, field):
    """One URL for the app: the optimized copy when there is one, else the original."""
    fields = image_fields(request, field)
    return fields.get('image_thumbnail_url') or fields['image_url']


@api_view(['GET'])
def home(request):
    today = _today(request)
    resolver = DayResolver(request.user, request)
    entries = list(DiaryEntry.objects.filter(user=request.user).order_by('-date')[:HOME_MEMORIES])
    favorites = set(
        DayFavorite.objects.filter(user=request.user, date__in=[e.date for e in entries])
        .values_list('date', flat=True)
    )
    return ok({
        # No image: the app always shows its own bundled banner.
        'feature_card': {
            'title': FEATURE_TITLES[resolver.language],
            'daily_inspiration': resolver.quote(today),
            'date': today.isoformat(),
        },
        # Always the day's background, never the user's attached photos.
        'memories': [
            {
                'id': e.id,
                'date': e.date.isoformat(),
                'note': e.note,
                'is_favorite': e.date in favorites,
                'background_image': _thumbnail_url(request, resolver.background(e.date)),
            }
            for e in entries
        ],
    })
