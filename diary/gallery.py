"""Mobile API — the Gallery: every photo, video and recording of the children."""

import unicodedata

from django.db.models import Count, Exists, OuterRef
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError

from common.responses import ok

from .api import _child_id
from .models import DayFavorite, DiaryEntry, EntryMedia
from .services import serialize_media

# Rows of three on a phone.
PAGE = 90


@api_view(['GET'])
def gallery(request):
    """How many files every month has, and those of one month, newest day first.

    ?child=5 (default: all), ?kind=photo|video|audio, ?favorites=1, ?search= (in the
    notes), ?month=2026-12 (default: the newest with files), ?offset=90 for the next ones.
    """
    files = _found(request)
    months = [
        {'month': f'{year}-{month:02d}', 'count': count}
        for year, month, count in files.order_by().values_list('entry__date__year', 'entry__date__month')
        .annotate(count=Count('id')).order_by('-entry__date__year', '-entry__date__month')
    ]
    month = request.query_params.get('month') or (months[0]['month'] if months else None)
    items, more = [], False
    if any(m['month'] == month for m in months):
        year, number = map(int, month.split('-'))
        offset = request.query_params.get('offset', '')
        start = min(int(offset), 10**6) if offset.isdecimal() else 0
        # One more than shown tells whether there are more.
        items = list(
            files.filter(entry__date__year=year, entry__date__month=number).select_related('entry')
            .order_by('-entry__date', 'entry__child__order', 'entry__child', 'order', 'id')[start:start + PAGE + 1]
        )
        items, more = items[:PAGE], len(items) > PAGE
    return ok({
        'months': months,
        'month': month,
        'items': [
            {**serialize_media(request, m), 'child_id': m.entry.child_id, 'date': m.entry.date.isoformat()}
            for m in items
        ],
        'more': more,
    })


def _found(request):
    params = request.query_params
    memories = DiaryEntry.objects.filter(user=request.user, child__isnull=False)
    if params.get('child'):
        memories = memories.filter(child=_child_id(request))
    if params.get('favorites') == '1':
        memories = memories.filter(
            Exists(DayFavorite.objects.filter(child=OuterRef('child'), date=OuterRef('date')))
        )
    if words := _plain(params.get('search', '')).split():
        notes = memories.exclude(note='').exclude(media=None).values_list('id', 'note').distinct()
        memories = memories.filter(id__in=[
            id for id, note in notes if all(word in _plain(note) for word in words)
        ])
    files = EntryMedia.objects.filter(entry__in=memories)
    if kind := params.get('kind'):
        if kind not in EntryMedia.Kind.values:
            raise ValidationError({'kind': 'Kind must be photo, video or audio.'})
        files = files.filter(kind=kind)
    return files


def _plain(text):
    """Without capitals and accents, so "arbol" finds "Árbol". The database can't do that."""
    letters = unicodedata.normalize('NFD', text.casefold())
    return ''.join(c for c in letters if not unicodedata.combining(c))
