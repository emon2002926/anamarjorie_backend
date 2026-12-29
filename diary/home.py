"""Mobile API — the home page: the feature card and the latest memories."""

from rest_framework.decorators import api_view

from common.images import image_fields
from common.responses import ok

from .api import _child_id, _diary, _today
from .services import DayResolver, hearts

HOME_MEMORIES = 4

FEATURE_TITLES = {'en': 'Daily Inspiration', 'es': 'Inspiración del día'}


def _thumbnail_url(request, picture):
    """One URL for the app: the optimized copy when there is one, else the original."""
    fields = image_fields(request, picture.image if picture else None)
    return fields.get('image_thumbnail_url') or fields['image_url']


@api_view(['GET'])
def home(request):
    today = _today(request)
    resolver = DayResolver(request.user, request)
    # Only app versions from before children had their own diary show these.
    child_id = _child_id(request)
    entries = list(_diary(request.user, child_id)[:HOME_MEMORIES])
    favorites = hearts(request.user, child=child_id)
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
                'is_favorite': (child_id, e.date) in favorites,
                'background_image': _thumbnail_url(request, resolver.background(e.date)),
            }
            for e in entries
        ],
    })
