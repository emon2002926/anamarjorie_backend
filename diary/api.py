"""Mobile API — daily pages, diary entries, media, favorites, own backgrounds."""

import datetime as dt

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, parser_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser

from billing.plans import media_limit, plan_for
from common.i18n import tr
from common.images import image_fields
from common.photos import clean_upload
from common.responses import created, ok

from .models import DayFavorite, DiaryEntry, EntryMedia, UserBackground
from .services import DayResolver, day_content, month_bounds, serialize_entry

MEDIA_TYPES = {
    EntryMedia.Kind.PHOTO: ('image/',),
    EntryMedia.Kind.VIDEO: ('video/',),
    EntryMedia.Kind.AUDIO: ('audio/',),
}
MEDIA_EXTENSIONS = {
    EntryMedia.Kind.PHOTO: {'.jpg', '.jpeg', '.png', '.heic', '.heif', '.webp'},
    EntryMedia.Kind.VIDEO: {'.mp4', '.mov', '.m4v', '.3gp', '.webm'},
    EntryMedia.Kind.AUDIO: {'.m4a', '.aac', '.mp3', '.wav', '.ogg'},
}

MAX_ENTRIES = 1000


def _today(request):
    try:
        offset = int(request.headers.get('X-UTC-Offset-Minutes', ''))
    except ValueError:
        offset = None
    if offset is not None and -720 <= offset <= 840:
        return timezone.localdate(timezone=dt.timezone(dt.timedelta(minutes=offset)))
    return timezone.localdate()


def _parse_date(request, value, *, allow_future=False):
    try:
        date = dt.date.fromisoformat(str(value))
    except ValueError as exc:
        raise ValidationError({'detail': 'Use a date like 2026-12-07.'}) from exc
    if not allow_future and date > _today(request):
        raise ValidationError({'detail': 'You can only write about today or earlier days.'})
    return date


def _parse_month(request):
    try:
        return month_bounds(request.query_params.get('month'), _today(request))
    except (ValueError, OverflowError) as exc:
        raise ValidationError({'detail': 'Use a month like 2026-12.'}) from exc


def _entries_by_date(user, first, last):
    qs = DiaryEntry.objects.filter(user=user, date__range=(first, last)).prefetch_related('media')
    return {e.date: e for e in qs}


@api_view(['GET'])
def today(request):
    return ok(day_content(request.user, _today(request), request))


@api_view(['GET'])
def day(request, date):
    return ok(day_content(request.user, _parse_date(request, date), request))


@api_view(['GET'])
def inspirations(request):
    """Daily inspiration pages for a month (newest first), up to today."""
    user = request.user
    first, last = _parse_month(request)
    if last < first:
        return ok([])
    resolver = DayResolver(user, request)
    entries = _entries_by_date(user, first, last)
    favorites = set(
        DayFavorite.objects.filter(user=user, date__range=(first, last)).values_list('date', flat=True)
    )
    days = [last - dt.timedelta(days=i) for i in range((last - first).days + 1)]
    data = [
        day_content(user, d, request, resolver=resolver, favorite_dates=favorites, entries=entries,
                    background=resolver.inspiration_background(d))
        for d in days
    ]
    return ok(data)


@api_view(['GET'])
def entries(request):
    user = request.user
    first, last = _parse_month(request)
    resolver = DayResolver(user, request)
    qs = DiaryEntry.objects.filter(user=user, date__range=(first, last)).prefetch_related('media')
    limit = request.query_params.get('limit')
    if limit and limit.isdecimal():
        qs = DiaryEntry.objects.filter(user=user).prefetch_related('media')[: min(int(limit), MAX_ENTRIES)]
    favorites = set(DayFavorite.objects.filter(user=user).values_list('date', flat=True))
    return ok([serialize_entry(request, e, resolver, favorite_dates=favorites) for e in qs])


@api_view(['GET', 'PUT'])
def entry(request, date):
    user = request.user
    date = _parse_date(request, date)
    if request.method == 'PUT':
        note = request.data.get('note', '')
        if not isinstance(note, str):
            raise ValidationError({'note': 'Note must be text.'})
        if not note.strip() and not EntryMedia.objects.filter(entry__user=user, entry__date=date).exists():
            # Nothing would be left in this memory.
            DiaryEntry.objects.filter(user=user, date=date).delete()
            return ok(_empty_entry(request, date), 'Removed.')
        obj, was_created = DiaryEntry.objects.get_or_create(
            user=user, date=date, defaults={'note': note, 'region': user.region}
        )
        if not was_created:
            obj.note = note
            obj.save(update_fields=['note', 'updated_at'])
        payload = serialize_entry(request, obj)
        return created(payload, 'Memory saved.') if was_created else ok(payload, 'Memory saved.')

    obj = DiaryEntry.objects.filter(user=user, date=date).prefetch_related('media').first()
    if obj is None:
        raise NotFound('No memory saved for this day yet.')
    return ok(serialize_entry(request, obj))


def _empty_entry(request, date):
    """What the app gets for a day that has no memory any more."""
    background = DayResolver(request.user, request).background(date)
    return {
        'id': None, 'date': date.isoformat(), 'note': '', 'media': [],
        **image_fields(request, None, 'cover'), **image_fields(request, background, 'background'),
        'is_favorite': DayFavorite.objects.filter(user=request.user, date=date).exists(),
        'updated_at': None,
    }


def _delete_if_empty(entry):
    """A day with no note and no files is not a memory."""
    if not entry.note.strip() and not entry.media.exists():
        entry.delete()


def _checked_upload(upload, kind):
    """The file to store: checked, and for a photo without its location."""
    if upload.size > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        raise ValidationError({'detail': tr('Files must be smaller than {mb} MB.', mb=settings.MAX_UPLOAD_SIZE_MB)})
    name = upload.name.lower()
    ext = name[name.rfind('.'):] if '.' in name else ''
    content_type = (upload.content_type or '').lower()
    if ext not in MEDIA_EXTENSIONS[kind] and not content_type.startswith(MEDIA_TYPES[kind]):
        raise ValidationError({'detail': f'This file is not a supported {kind}.'})
    return clean_upload(upload) if kind == EntryMedia.Kind.PHOTO else upload


@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser])
def add_media(request, date):
    user = request.user
    date = _parse_date(request, date)
    kind = str(request.data.get('kind', EntryMedia.Kind.PHOTO)).lower()
    if kind not in EntryMedia.Kind.values:
        raise ValidationError({'kind': 'Kind must be photo, video or audio.'})
    upload = request.FILES.get('file') or request.FILES.get('image')
    if upload is None:
        raise ValidationError({'detail': 'Please choose a file.'})

    limit = media_limit(user, kind)
    plan_name = plan_for(user)['name']
    with transaction.atomic():
        obj, _ = DiaryEntry.objects.get_or_create(
            user=user, date=date, defaults={'region': user.region}
        )
        used = obj.media.filter(kind=kind).count()
        if limit == 0:
            raise PermissionDenied(tr(
                '{kind} memories are not included in the {plan} plan.', kind=kind.capitalize(), plan=plan_name,
            ))
        if used >= limit:
            noun = kind if limit == 1 else f'{kind}s'
            raise PermissionDenied(tr(
                'The {plan} plan allows {limit} {noun} per day.', plan=plan_name, limit=limit, noun=noun,
            ))
        file = _checked_upload(upload, kind)
        EntryMedia.objects.create(entry=obj, kind=kind, file=file, order=obj.media.count())
    obj.save(update_fields=['updated_at'])
    return created(serialize_entry(request, obj), 'Added to your memory.')


@api_view(['DELETE'])
def delete_media(request, media_id):
    media = EntryMedia.objects.filter(id=media_id, entry__user=request.user).select_related('entry').first()
    if media is None:
        raise NotFound('Media not found.')
    entry = media.entry
    with transaction.atomic():
        media.delete()
        # The app reads an answer without a note and files as "nothing left".
        payload = serialize_entry(request, entry)
        _delete_if_empty(entry)
    return ok(payload, 'Removed.')


@api_view(['GET', 'POST'])
def favorites(request):
    user = request.user
    if request.method == 'POST':
        date = _parse_date(request, request.data.get('date', ''))
        DayFavorite.objects.get_or_create(user=user, date=date)
        return created(day_content(user, date, request), 'Added to favorites.')

    resolver = DayResolver(user, request)
    fav_dates = list(DayFavorite.objects.filter(user=user).values_list('date', flat=True))
    entries_map = {
        e.date: e
        for e in DiaryEntry.objects.filter(user=user, date__in=fav_dates).prefetch_related('media')
    }
    fav_set = set(fav_dates)
    data = [
        day_content(user, d, request, resolver=resolver, favorite_dates=fav_set, entries=entries_map)
        for d in fav_dates
    ]
    return ok(data)


@api_view(['DELETE'])
def remove_favorite(request, date):
    date = _parse_date(request, date, allow_future=True)
    DayFavorite.objects.filter(user=request.user, date=date).delete()
    return ok(None, 'Removed from favorites.')


def _require_own_backgrounds(user):
    if not plan_for(user)['own_backgrounds']:
        raise PermissionDenied('Using your own photos as backgrounds is part of the paid plans.')


def _background_list(request, user):
    return [
        {'id': b.id, 'position': b.position, **image_fields(request, b.image, 'image')}
        for b in UserBackground.objects.filter(user=user)
    ]


@api_view(['GET', 'POST'])
@parser_classes([MultiPartParser, FormParser])
def backgrounds(request):
    user = request.user
    _require_own_backgrounds(user)
    if request.method == 'POST':
        image = request.FILES.get('image')
        if image is None:
            raise ValidationError({'detail': 'Please choose an image.'})
        try:
            position = int(request.data.get('position', 0))
        except (TypeError, ValueError):
            position = 0
        if not 1 <= position <= 31:
            raise ValidationError({'position': 'Position must be a day between 1 and 31.'})
        image = clean_upload(image)
        existing = UserBackground.objects.filter(user=user, position=position).first()
        if existing:
            existing.image.delete(save=False)
            existing.image = image
            existing.save(update_fields=['image'])
        else:
            UserBackground.objects.create(user=user, position=position, image=image)
        return created(_background_list(request, user), 'Background saved.')
    return ok(_background_list(request, user))


@api_view(['DELETE'])
def delete_background(request, background_id):
    user = request.user
    _require_own_backgrounds(user)
    bg = UserBackground.objects.filter(id=background_id, user=user).first()
    if bg is None:
        raise NotFound('Background not found.')
    bg.delete()
    return ok(_background_list(request, user), 'Background removed.')
