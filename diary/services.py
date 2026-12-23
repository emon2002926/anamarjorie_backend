"""Daily rotation: day N of every month shows background N and quote N.

Both lists wrap, so 30 photos also cover the 31st (→ photo 1).
"""

import datetime as dt

from common.images import image_fields

from content.language import request_language
from content.models import DEFAULT_LANGUAGE, DailyQuote, RegionPhoto

from .models import DayFavorite, DiaryEntry, UserBackground


def _pick(items, day):
    if not items:
        return None
    return items[(day - 1) % len(items)]


def file_url(request, field):
    if not field:
        return ''
    url = field.url
    return request.build_absolute_uri(url) if request is not None else url


class DayResolver:
    """Resolves background + quote for many days of one user with few queries."""

    def __init__(self, user, request=None):
        self.user = user
        self.request = request
        self.language = request_language(request)
        rows = list(DailyQuote.objects.filter(language=self.language))
        if not rows and self.language != DEFAULT_LANGUAGE:
            rows = list(DailyQuote.objects.filter(language=DEFAULT_LANGUAGE))
        self._quotes = [(q.position, q.text) for q in rows if q.text.strip()]
        self._quote_by_day = dict(self._quotes)
        self._banner_by_day = {q.position: q.image for q in rows if q.image}
        self._own = []
        if user.is_paid:
            self._own = list(UserBackground.objects.filter(user=user))
        self._region_photos = {}

    def _photos_for(self, region_id):
        """{day: photo} of the region: the app language's photo, else that day's English one."""
        if region_id not in self._region_photos:
            photos = list(RegionPhoto.objects.filter(region_id=region_id)) if region_id else []
            english = {p.position: p for p in photos if p.language == DEFAULT_LANGUAGE}
            mine = {p.position: p for p in photos if p.language == self.language}
            self._region_photos[region_id] = {**english, **mine}
        return self._region_photos[region_id]

    def quote(self, date):
        # Day N shows the message saved for day N; days without one wrap over the rest.
        if date.day in self._quote_by_day:
            return self._quote_by_day[date.day]
        picked = _pick(self._quotes, date.day)
        return picked[1] if picked else ''

    def banner(self, date):
        """The custom banner image of the day, or None (the app then shows its own default)."""
        return self._banner_by_day.get(date.day)

    def background(self, date, region_id=None):
        own = _pick(self._own, date.day)
        if own is not None:
            return own.image
        region_id = region_id or self.user.region_id
        photos = self._photos_for(region_id)
        # Day N shows the photo set for day N; days without one wrap over the rest.
        photo = photos.get(date.day) or _pick([photos[day] for day in sorted(photos)], date.day)
        return photo.image if photo else None


def serialize_media(request, media):
    return {
        'id': media.id,
        'kind': media.kind,
        'url': file_url(request, media.file),
        **(image_fields(request, media.file, 'photo') if media.kind == 'photo' else {}),
    }


def serialize_entry(request, entry, resolver=None, favorite_dates=None):
    resolver = resolver or DayResolver(entry.user, request)
    if favorite_dates is None:
        is_favorite = DayFavorite.objects.filter(user=entry.user, date=entry.date).exists()
    else:
        is_favorite = entry.date in favorite_dates
    media = list(entry.media.all())
    cover = next((m for m in media if m.kind == 'photo'), None)
    return {
        'id': entry.id,
        'date': entry.date.isoformat(),
        'note': entry.note,
        **image_fields(request, cover.file if cover else None, 'cover'),
        **image_fields(request, resolver.background(entry.date, entry.region_id), 'background'),
        'media': [serialize_media(request, m) for m in media],
        'is_favorite': is_favorite,
        'updated_at': entry.updated_at.isoformat(),
    }


def day_content(user, date, request=None, resolver=None, favorite_dates=None, entries=None):
    resolver = resolver or DayResolver(user, request)
    if entries is None:
        entry = (
            DiaryEntry.objects.filter(user=user, date=date).prefetch_related('media').first()
        )
    else:
        entry = entries.get(date)
    if favorite_dates is None:
        is_favorite = DayFavorite.objects.filter(user=user, date=date).exists()
    else:
        is_favorite = date in favorite_dates
    background = resolver.background(date, entry.region_id if entry else None)
    banner = resolver.banner(date)
    return {
        'date': date.isoformat(),
        'quote': resolver.quote(date),
        **image_fields(request, background, 'background'),
        **image_fields(request, banner, 'banner'),
        'is_favorite': is_favorite,
        'entry': serialize_entry(request, entry, resolver) if entry else None,
    }


def month_bounds(month_str, today):
    """'2026-12' → (first_day, last_day) clamped to today. Defaults to this month."""
    if month_str:
        year, month = (int(p) for p in month_str.split('-', 1))
        first = dt.date(year, month, 1)
    else:
        first = today.replace(day=1)
    next_first = (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    last = min(next_first - dt.timedelta(days=1), today)
    return first, last
