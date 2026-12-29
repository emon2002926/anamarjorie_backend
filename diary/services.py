"""Daily rotation: day N of every month shows background N and quote N.

Both lists wrap, so 30 photos also cover the 31st (→ photo 1).
"""

import datetime as dt

from common.images import image_fields

from content.language import request_language
from content.models import DEFAULT_LANGUAGE, DailyQuote, InspirationPhoto, RegionPhoto

from .models import DayFavorite, DiaryEntry, UserBackground


def give_to_first_child(user):
    """What was written before the account had a child belongs to the first one."""
    first = user.children.first()
    if first is None:
        return
    written = user.entries.filter(child=None).exclude(date__in=first.entries.values('date'))
    dates = list(written.values_list('date', flat=True))
    if dates:
        written.update(child=first)
        # Their hearts go along; the others are of the day's inspiration.
        user.favorites.filter(child=None, date__in=dates).update(child=first)


def hearts(user, **which):
    """{(child id or None, date)}: None is the heart of the day's inspiration."""
    return set(DayFavorite.objects.filter(user=user, **which).values_list('child', 'date'))


def _pick(items, day):
    if not items:
        return None
    return items[(day - 1) % len(items)]


def background_fields(request, picture):
    """The day's [picture] (a RegionPhoto, InspirationPhoto or UserBackground, or None)
    and which part of it a phone shows, from 0 to 1 across and down."""
    return {
        **image_fields(request, picture.image if picture else None, 'background'),
        'background_focus': [getattr(picture, 'focus_x', 0.5), getattr(picture, 'focus_y', 0.5)],
    }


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
        rows = list(DailyQuote.objects.filter(language__in={self.language, DEFAULT_LANGUAGE}))
        english = [q for q in rows if q.language == DEFAULT_LANGUAGE]
        mine = [q for q in rows if q.language == self.language]
        # A day without a quote in the app language shows that day's English one.
        self._quote_by_day = {q.position: q.text for q in english + mine if q.text.strip()}
        self._quotes = sorted(self._quote_by_day.items())
        self._banner_by_day = {q.position: q.image for q in mine or english if q.image}
        self._own = []
        if user.is_paid:
            self._own = list(UserBackground.objects.filter(user=user))
        self._photos = {}

    def _photos_of(self, model):
        """{day: photo} of the user's region: the app language's photo, else that day's English one."""
        if model not in self._photos:
            region_id = self.user.region_id
            photos = list(model.objects.filter(region_id=region_id)) if region_id else []
            english = {p.position: p for p in photos if p.language == DEFAULT_LANGUAGE}
            mine = {p.position: p for p in photos if p.language == self.language}
            self._photos[model] = {**english, **mine}
        return self._photos[model]

    def _photo(self, model, date):
        """Day N shows the photo set for day N; days without one wrap over the rest."""
        photos = self._photos_of(model)
        return photos.get(date.day) or _pick([photos[day] for day in sorted(photos)], date.day)

    def quote(self, date):
        # Day N shows the message saved for day N; days without one wrap over the rest.
        if date.day in self._quote_by_day:
            return self._quote_by_day[date.day]
        picked = _pick(self._quotes, date.day)
        return picked[1] if picked else ''

    def banner(self, date):
        """The custom banner image of the day, or None (the app then shows its own default)."""
        return self._banner_by_day.get(date.day)

    def background(self, date):
        """The day's background in the user's current region (also for older memories)."""
        return _pick(self._own, date.day) or self._photo(RegionPhoto, date)

    def inspiration_background(self, date):
        """What is behind the quote on the Daily Inspiration page: the photo the admin set
        for exactly this day, also when the user has an own background. A day without one
        shows its normal background, never the inspiration photo of another day."""
        return self._photos_of(InspirationPhoto).get(date.day) or self.background(date)


def serialize_media(request, media):
    return {
        'id': media.id,
        'kind': media.kind,
        'url': file_url(request, media.file),
        'seconds': media.seconds,
        **(image_fields(request, media.file, 'photo') if media.kind == 'photo' else {}),
    }


def serialize_entry(request, entry, resolver=None, favorites=None):
    resolver = resolver or DayResolver(entry.user, request)
    if favorites is None:
        favorites = hearts(entry.user, child=entry.child_id, date=entry.date)
    media = list(entry.media.all())
    cover = next((m for m in media if m.kind == 'photo'), None)
    return {
        'id': entry.id,
        'child_id': entry.child_id,
        'date': entry.date.isoformat(),
        'note': entry.note,
        **image_fields(request, cover.file if cover else None, 'cover'),
        **background_fields(request, resolver.background(entry.date)),
        'media': [serialize_media(request, m) for m in media],
        'is_favorite': (entry.child_id, entry.date) in favorites,
        'updated_at': entry.updated_at.isoformat(),
    }


def day_content(user, child_id, date, request=None, *, entry, resolver=None, favorites=None, background=None):
    """One day of the diary of a child, or without [child_id] of the inspiration.

    [background] replaces the day's own background; [entry], the memory of the day,
    keeps its own."""
    resolver = resolver or DayResolver(user, request)
    if favorites is None:
        favorites = hearts(user, date=date)
    background = background or resolver.background(date)
    banner = resolver.banner(date)
    return {
        'child_id': child_id,
        'date': date.isoformat(),
        'quote': resolver.quote(date),
        **background_fields(request, background),
        **image_fields(request, banner, 'banner'),
        'is_favorite': (child_id, date) in favorites,
        'entry': serialize_entry(request, entry, resolver, favorites) if entry else None,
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
