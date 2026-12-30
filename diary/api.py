"""Mobile API — daily pages, diary entries, media, favorites, own backgrounds."""

import datetime as dt
import math

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, parser_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser

from billing.plans import longest, media_limit, plan_for, storage
from common.i18n import tr
from common.images import image_fields
from common.media_length import seconds_of
from common.photos import clean_upload, compressed
from common.responses import created, ok

from .models import DayFavorite, DiaryEntry, EntryMedia, UserBackground
from .services import DayResolver, background_fields, day_content, hearts, month_bounds, serialize_entry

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

# A phone stops a recording a moment after the limit.
LENGTH_TOLERANCE = 2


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


def _child_id(request):
    """Whose diary the request is about (?child=5).

    App versions from before children had their own diary don't say it: they show the
    one of the first child, or for an account without children what waits for the first."""
    wanted = request.query_params.get('child')
    children = request.user.children.values_list('id', flat=True)
    if wanted is None:
        return children.first()
    child_id = children.filter(id=int(wanted)).first() if wanted.isdecimal() else None
    if child_id is None:
        raise NotFound('Child not found.')
    return child_id


def _diary(user, child_id):
    """The memories of one child."""
    return DiaryEntry.objects.filter(user=user, child=child_id).prefetch_related('media')


def _day(request, date):
    child_id = _child_id(request)
    entry = _diary(request.user, child_id).filter(date=date).first()
    return ok(day_content(request.user, child_id, date, request, entry=entry))


@api_view(['GET'])
def today(request):
    return _day(request, _today(request))


@api_view(['GET'])
def day(request, date):
    return _day(request, _parse_date(request, date))


@api_view(['GET'])
def inspirations(request):
    """Daily inspiration pages for a month (newest first), up to today."""
    user = request.user
    first, last = _parse_month(request)
    if last < first:
        return ok([])
    resolver = DayResolver(user, request)
    entries = {e.date: e for e in _diary(user, _child_id(request)).filter(date__range=(first, last))}
    favorites = hearts(user, date__range=(first, last))
    days = [last - dt.timedelta(days=i) for i in range((last - first).days + 1)]
    data = [
        day_content(user, None, d, request, entry=entries.get(d), resolver=resolver, favorites=favorites,
                    background=resolver.inspiration_background(d))
        for d in days
    ]
    return ok(data)


@api_view(['GET'])
def entries(request):
    user = request.user
    first, last = _parse_month(request)
    resolver = DayResolver(user, request)
    child_id = _child_id(request)
    qs = _diary(user, child_id)
    limit = request.query_params.get('limit')
    if limit and limit.isdecimal():
        qs = qs[: min(int(limit), MAX_ENTRIES)]
    else:
        qs = qs.filter(date__range=(first, last))
    favorites = hearts(user, child=child_id)
    return ok([serialize_entry(request, e, resolver, favorites) for e in qs])


@api_view(['GET', 'PUT'])
def entry(request, date):
    user = request.user
    date = _parse_date(request, date)
    child_id = _child_id(request)
    if request.method == 'PUT':
        note = request.data.get('note', '')
        if not isinstance(note, str):
            raise ValidationError({'note': 'Note must be text.'})
        known = _diary(user, child_id).filter(date=date)
        if not note.strip() and not EntryMedia.objects.filter(entry__in=known).exists():
            # Nothing would be left in this memory.
            known.delete()
            return ok(_empty_entry(request, child_id, date), 'Removed.')
        obj, was_created = DiaryEntry.objects.get_or_create(
            user=user, child_id=child_id, date=date, defaults={'note': note, 'region': user.region}
        )
        if not was_created:
            obj.note = note
            obj.save(update_fields=['note', 'updated_at'])
        payload = serialize_entry(request, obj)
        return created(payload, 'Memory saved.') if was_created else ok(payload, 'Memory saved.')

    obj = _diary(user, child_id).filter(date=date).first()
    if obj is None:
        raise NotFound('No memory saved for this day yet.')
    return ok(serialize_entry(request, obj))


def _empty_entry(request, child_id, date):
    """What the app gets for a day that has no memory any more."""
    background = DayResolver(request.user, request).background(date)
    return {
        'id': None, 'child_id': child_id, 'date': date.isoformat(), 'note': '', 'media': [],
        **image_fields(request, None, 'cover'), **background_fields(request, background),
        'is_favorite': (child_id, date) in hearts(request.user, date=date),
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


def _checked_length(request, file, kind):
    """How many seconds [file] lasts, if the plan allows that."""
    said = request.data.get('seconds')
    try:
        seconds = seconds_of(file) or float(said or 0)
    except ValueError:
        seconds = 0
    if not math.isfinite(seconds) or seconds <= 0:
        return None
    # App versions from before the lengths don't say one, record 5 minutes on every
    # plan, and lose what is refused. They are let through while plans are tested.
    if said is None and settings.PLAN_TESTING:
        return seconds
    most = longest(request.user, kind)
    if seconds > most + LENGTH_TOLERANCE:
        raise PermissionDenied(tr(
            'The {plan} plan allows {noun} of up to {minutes} min.',
            plan=plan_for(request.user)['name'], minutes=most // 60,
            noun='videos' if kind == EntryMedia.Kind.VIDEO else 'recordings',
        ))
    return seconds


def _check_storage(user, file):
    """Files that are there already always stay, also when the plan got smaller."""
    space = storage(user)
    if space['used'] + file.size > space['total']:
        raise PermissionDenied(tr(
            'Not enough storage left. The {plan} plan includes {gb} GB.',
            plan=plan_for(user)['name'], gb=plan_for(user)['storage_gb'],
        ))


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

    child_id = _child_id(request)
    limit = media_limit(user, kind)
    plan_name = plan_for(user)['name']
    with transaction.atomic():
        obj, _ = DiaryEntry.objects.get_or_create(
            user=user, child_id=child_id, date=date, defaults={'region': user.region}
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
        _check_storage(user, file)
        EntryMedia.objects.create(
            entry=obj, kind=kind, file=file, order=obj.media.count(), size=file.size,
            seconds=None if kind == EntryMedia.Kind.PHOTO else _checked_length(request, file, kind),
        )
    obj.save(update_fields=['updated_at'])
    return created({**serialize_entry(request, obj), 'storage': storage(user)}, 'Added to your memory.')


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
    return ok({**payload, 'storage': storage(request.user)}, 'Removed.')


def _hearted(request, date):
    """Whose heart it is on [date]: ?child=5 the memory of that child, ?child= (empty)
    the day's inspiration. Older app versions have one heart for both: it is on the
    memory if there is one."""
    if request.query_params.get('child') == '':
        return None
    child_id = _child_id(request)
    if 'child' in request.query_params or _diary(request.user, child_id).filter(date=date).exists():
        return child_id
    return None


@api_view(['GET', 'POST'])
def favorites(request):
    user = request.user
    if request.method == 'POST':
        date = _parse_date(request, request.data.get('date', ''))
        child_id = _hearted(request, date)
        DayFavorite.objects.get_or_create(user=user, child_id=child_id, date=date)
        entry = _diary(user, child_id).filter(date=date).first() if child_id else None
        return created(day_content(user, child_id, date, request, entry=entry), 'Added to favorites.')

    resolver = DayResolver(user, request)
    found = list(DayFavorite.objects.filter(user=user).values_list('child', 'date'))
    entries = {
        (e.child_id, e.date): e
        for e in DiaryEntry.objects.filter(user=user, date__in={date for _, date in found}).prefetch_related('media')
    }
    data = [
        day_content(user, child_id, date, request, entry=entries.get((child_id, date)), resolver=resolver,
                    favorites=set(found))
        for child_id, date in found
    ]
    return ok(data)


@api_view(['DELETE'])
def remove_favorite(request, date):
    date = _parse_date(request, date, allow_future=True)
    DayFavorite.objects.filter(user=request.user, child=_hearted(request, date), date=date).delete()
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
        image = compressed(image, 'background')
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
