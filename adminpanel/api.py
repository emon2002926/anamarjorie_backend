"""Admin panel API (/api/admin/). Paths and JSON shapes match the panel's
public/app.js; errors are {"error": "..."} (see common.exceptions)."""

import csv
import datetime as dt

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.exceptions import AuthenticationFailed, NotFound, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import AccessToken

from accounts.emails import send_reset_code
from accounts.limits import check_sign_in
from accounts.models import PasswordResetCode, Plan, User
from billing.models import Payment
from billing.plans import storage
from content.language import normalize_language
from content.models import DailyQuote, InspirationPhoto, Region, RegionPhoto
from common.images import image_fields
from common.parsers import JSONObjectParser
from common.photos import clean_upload, compressed


class IsPanelAdmin(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_staff and user.is_active)


def admin_api(methods):
    """@api_view + staff-only permission."""
    def wrap(fn):
        return api_view(methods)(permission_classes([IsPanelAdmin])(fn))
    return wrap


def public_api(methods):
    def wrap(fn):
        return api_view(methods)(permission_classes([AllowAny])(fn))
    return wrap


# ── formatting ───────────────────────────────────────────────────────────────

def fmt_date(value):
    return value.strftime('%d %b %Y') if value else ''


def last_active_label(value):
    if value is None:
        return 'Never'
    days = (timezone.localdate() - timezone.localtime(value).date()).days
    if days <= 0:
        return 'Today'
    if days == 1:
        return 'Yesterday'
    return f'{days} days ago'


def admin_row(user, request=None):
    return {
        'id': user.id,
        'sl_no': user.sl_no,
        'name': user.full_name or user.email,
        'email': user.email,
        'phone': user.phone or '',
        'role': user.admin_role or 'Admin',
        **image_fields(request, user.avatar, 'avatar'),
        'created_at': timezone.localtime(user.date_joined).strftime('%Y-%m-%d %H:%M:%S'),
    }


def user_row(user):
    return {
        'id': user.id,
        'sl_no': user.sl_no,
        'full_name': user.full_name,
        'email': user.email,
        'current_plan': user.effective_plan,
        'registration_date': fmt_date(timezone.localtime(user.date_joined)),
        'status': user.status,
        'last_active': last_active_label(user.last_active_at),
        'phone': user.phone,
        'country': user.country or (user.region.name if user.region else ''),
        'region': user.region.name if user.region else '',
    }


def payment_row(p):
    paid_at = timezone.localtime(p.paid_at)
    return {
        'id': p.id,
        'payment_date': fmt_date(paid_at),
        'iso_date': paid_at.date().isoformat(),
        'user_email': p.user_email,
        'plan': p.plan,
        'amount': float(p.amount),
        'status': p.status,
        'payment_method': p.payment_method,
    }


def _check_new_password(password, user=None):
    try:
        validate_password(password, user)
    except DjangoValidationError as exc:
        raise ValidationError(exc.messages[0]) from exc


def _checked_image(upload, kind=None):
    """The file to store. A 'background' or 'banner' is made small first."""
    try:
        return compressed(upload, kind) if kind else clean_upload(upload)
    except ValidationError as exc:
        raise ValidationError('This image is damaged or not a PNG, JPG or WEBP file.') from exc


def _staff_by_email(email):
    return User.objects.filter(email__iexact=str(email).strip(), is_staff=True, is_active=True).first()


# ── auth ─────────────────────────────────────────────────────────────────────

@public_api(['POST'])
def login(request):
    email = str(request.data.get('email', '')).strip().lower()
    password = str(request.data.get('password', ''))
    if not email or not password:
        raise ValidationError('Email and password are required.')
    check_sign_in(email)
    user = authenticate(request, email=email, password=password)
    if user is None or not user.is_staff:
        raise AuthenticationFailed('Invalid email or password.')
    token = AccessToken.for_user(user)
    lifetime = (
        settings.ADMIN_REMEMBER_TOKEN_LIFETIME
        if request.data.get('remember') else settings.ADMIN_TOKEN_LIFETIME
    )
    token.set_exp(lifetime=lifetime)
    return Response({'admin': admin_row(user, request), 'token': str(token)})


@public_api(['POST'])
def logout(request):
    # Tokens are stateless; the panel forgets its token.
    return Response({'ok': True})


@admin_api(['GET'])
def me(request):
    return Response({'admin': admin_row(request.user, request)})


@public_api(['POST'])
def forgot_password(request):
    email = str(request.data.get('email', '')).strip()
    if not email:
        raise ValidationError('Email address is required.')
    admin = _staff_by_email(email)
    if admin is None:
        raise NotFound('No administrator account found with this email.')
    row = PasswordResetCode.issue(admin.email)
    send_reset_code(admin.email, row.code)
    body = {'ok': True, 'message': 'Verification code sent to your email.'}
    if settings.DEBUG:
        body['devCode'] = row.code
    return Response(body)


@public_api(['POST'])
def verify_code(request):
    email = str(request.data.get('email', '')).strip()
    code = str(request.data.get('code', '')).strip()
    if not email or len(code) != 5:
        raise ValidationError('Please enter the 5-digit verification code.')
    token = PasswordResetCode.verify_code(email, code)
    if not token:
        raise ValidationError('Invalid or expired verification code.')
    return Response({'ok': True, 'resetToken': token})


@public_api(['POST'])
def reset_password(request):
    data = request.data
    email, token = data.get('email'), data.get('resetToken')
    new, confirm = str(data.get('newPassword') or ''), str(data.get('confirmPassword') or '')
    if not email or not token or not new:
        raise ValidationError('All fields are required.')
    if new != confirm:
        raise ValidationError('Passwords do not match.')
    _check_new_password(new)
    admin = _staff_by_email(email)
    if admin is None or not PasswordResetCode.consume_token(email, token):
        raise ValidationError('Reset session expired. Please request a new code.')
    admin.set_password(new)
    admin.save(update_fields=['password'])
    return Response({'ok': True})


# ── dashboard ────────────────────────────────────────────────────────────────

@admin_api(['GET'])
def dashboard_stats(request):
    users = User.objects.app_users()
    now = timezone.now()
    today_start = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = today_start.replace(day=1)
    paying = users.exclude(plan=Plan.BASIC).filter(
        Q(plan_expires_at__isnull=True) | Q(plan_expires_at__gt=now)
    )
    revenue = Payment.objects.filter(
        status__in=[Payment.Status.PAID, Payment.Status.ACTIVE], paid_at__gte=month_start
    ).aggregate(total=Sum('amount'))['total'] or 0
    return Response({
        'activeUsersToday': users.filter(last_active_at__gte=today_start).count(),
        'newUsersLast7Days': users.filter(date_joined__gte=now - dt.timedelta(days=7)).count(),
        'totalUsers': users.count(),
        'totalPayingUsers': paying.count(),
        'monthlyRevenue': float(revenue),
    })


# ── users ────────────────────────────────────────────────────────────────────

def _int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@admin_api(['GET'])
def users(request):
    search = str(request.query_params.get('search', '')).strip()
    page = min(10**6, max(1, _int(request.query_params.get('page'), 1)))
    limit = min(50, max(1, _int(request.query_params.get('limit'), 10)))

    qs = User.objects.app_users().select_related('region').order_by('id')
    if search:
        query = Q(full_name__icontains=search) | Q(email__icontains=search)
        digits = search.lstrip('#')
        if digits.isdecimal():
            query |= Q(id=int(digits) - 1231)
        qs = qs.filter(query)

    total = qs.count()
    rows = qs[(page - 1) * limit: page * limit]
    return Response({
        'users': [user_row(u) for u in rows],
        'pagination': {
            'page': page,
            'limit': limit,
            'total': total,
            'totalPages': max(1, -(-total // limit)),
        },
    })


@admin_api(['GET'])
def user_detail(request, user_id):
    user = User.objects.app_users().select_related('region').filter(id=user_id).first()
    if user is None:
        raise NotFound('User not found.')
    payments = Payment.objects.filter(Q(user=user) | Q(user_email__iexact=user.email))
    space = storage(user)
    return Response({
        'user': {
            **user_row(user),
            # Only how much there is, never what it is.
            'children': user.children.count(),
            'memories': user.entries.count(),
            'storage_used': space['used'],
            'storage_total': space['total'],
        },
        'payments': [payment_row(p) for p in payments],
    })


# ── payments ─────────────────────────────────────────────────────────────────

PAYMENT_SORTS = {
    'date_desc': ['-paid_at', 'id'],
    'date_asc': ['paid_at', 'id'],
    'amount_desc': ['-amount', 'id'],
    'status': ['status', 'id'],
}


@admin_api(['GET'])
def payments(request):
    order = PAYMENT_SORTS.get(str(request.query_params.get('sort', 'date_desc')), PAYMENT_SORTS['date_desc'])
    return Response({'payments': [payment_row(p) for p in Payment.objects.order_by(*order)]})


@admin_api(['GET'])
def payments_export(request):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="diario-de-mama-payments.csv"'
    writer = csv.writer(response)
    writer.writerow(['Date', 'User Email', 'Plan', 'Amount', 'Status', 'Payment Method'])
    for p in Payment.objects.order_by('-paid_at', 'id'):
        row = payment_row(p)
        writer.writerow([
            row['payment_date'], row['user_email'], row['plan'],
            f"${row['amount']:g}", row['status'], row['payment_method'],
        ])
    return response


# ── administrators ───────────────────────────────────────────────────────────

def _valid_role(role):
    return User.AdminRole.SUPER_ADMIN if role == 'Super Admin' else User.AdminRole.ADMIN


@admin_api(['GET', 'POST'])
def administrators(request):
    if request.method == 'POST':
        name = str(request.data.get('name', '')).strip()
        email = str(request.data.get('email', '')).strip().lower()
        password = str(request.data.get('password') or '')
        if not name or not email:
            raise ValidationError('Name and email are required.')
        if User.objects.filter(email__iexact=email).exists():
            return Response(
                {'error': 'An account with this email already exists.'},
                status=status.HTTP_409_CONFLICT,
            )
        _check_new_password(password)
        user = User.objects.create_user(
            email=email, password=password, full_name=name, is_staff=True,
            admin_role=_valid_role(request.data.get('role')),
        )
        return Response({'administrator': admin_row(user, request)}, status=status.HTTP_201_CREATED)

    admins = User.objects.filter(is_staff=True).order_by('id')
    return Response({'administrators': [admin_row(a, request) for a in admins]})


@admin_api(['PUT', 'DELETE'])
def administrator_detail(request, admin_id):
    admin = User.objects.filter(id=admin_id, is_staff=True).first()
    if admin is None:
        raise NotFound('Administrator not found.')

    if request.method == 'DELETE':
        if admin.id == request.user.id:
            raise ValidationError('You cannot delete your own active account.')
        admin.delete()
        return Response({'ok': True})

    name = str(request.data.get('name', '')).strip()
    email = str(request.data.get('email', '')).strip().lower()
    if not name or not email:
        raise ValidationError('Name and email are required.')
    if User.objects.filter(email__iexact=email).exclude(id=admin.id).exists():
        return Response(
            {'error': 'Another account already uses this email.'},
            status=status.HTTP_409_CONFLICT,
        )
    admin.full_name = name
    admin.email = email
    admin.admin_role = _valid_role(request.data.get('role'))
    admin.save(update_fields=['full_name', 'email', 'admin_role'])
    return Response({'administrator': admin_row(admin, request)})


# ── account (the signed-in admin's own settings) ─────────────────────────────

@admin_api(['PUT'])
@parser_classes([MultiPartParser, FormParser, JSONObjectParser])
def account(request):
    user = request.user
    name = str(request.data.get('name', '')).strip()
    email = str(request.data.get('email', '')).strip().lower()
    phone = str(request.data.get('phone', '')).strip()
    if not name or not email:
        raise ValidationError('Name and email are required.')
    if len(phone) > 30:
        raise ValidationError('Phone number is too long.')
    if User.objects.filter(email__iexact=email).exclude(id=user.id).exists():
        return Response(
            {'error': 'Another account already uses this email.'},
            status=status.HTTP_409_CONFLICT,
        )

    image = request.FILES.get('image')
    if image is not None:
        if image.size > 5 * 1024 * 1024:
            raise ValidationError('The image must be smaller than 5 MB.')
        image = _checked_image(image)
        if user.avatar:
            user.avatar.delete(save=False)
        user.avatar = image

    user.full_name = name
    user.email = email
    user.phone = phone
    user.save()
    return Response({'admin': admin_row(user, request)})


@admin_api(['POST'])
def account_password(request):
    user = request.user
    current = str(request.data.get('currentPassword') or '')
    new = str(request.data.get('newPassword') or '')
    if not user.check_password(current):
        raise ValidationError('Your current password is incorrect.')
    if new == current:
        raise ValidationError('Choose a password different from your current one.')
    _check_new_password(new, user)
    user.set_password(new)
    user.save(update_fields=['password'])
    # Every device is signed out now; this token keeps the one in use signed in
    # for as long as before.
    token = AccessToken.for_user(user)
    token['exp'] = request.auth['exp']
    return Response({'ok': True, 'token': str(token)})


# ── daily backgrounds (region photos) ────────────────────────────────────────

MAX_PHOTO_POSITION = 31  # day 31 of a month; fewer photos simply wrap around


def _get_region(region_id):
    region = Region.objects.filter(id=region_id).first()
    if region is None:
        raise NotFound('Region not found.')
    return region


def _language(request):
    return normalize_language(request.query_params.get('language'))


def _photo_row(request, photo):
    return {
        'id': photo.id, 'position': photo.position, 'focus': [photo.focus_x, photo.focus_y],
        **image_fields(request, photo.image, 'image'),
    }


@admin_api(['GET'])
def regions(request):
    language = _language(request)
    return Response({'regions': [
        {'id': r.id, 'name': r.name,
         'photo_count': r.photos.filter(language=language).count(),
         'inspiration_photo_count': r.inspiration_photos.filter(language=language).count(),
         **image_fields(request, r.cover_image, 'image')}
        for r in Region.objects.order_by('order', 'id')
    ]})


def _list_photos(request, model, region_id):
    region = _get_region(region_id)
    language = _language(request)
    photos = model.objects.filter(region=region, language=language).order_by('position')
    return Response({
        'region': {'id': region.id, 'name': region.name},
        'language': language,
        'slots': MAX_PHOTO_POSITION,
        'photos': [_photo_row(request, p) for p in photos],
    })


def _share(value):
    """A number from 0 to 1."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ValidationError('Choose a part of the photo.')
    return value


def _change_photo(request, model, region_id, position):
    """PUT sets or replaces the photo of a day; PATCH {focus: [x, y]} chooses the part
    of it that phones show; DELETE removes it."""
    region = _get_region(region_id)
    _check_day(position)
    language = _language(request)
    photo = model.objects.filter(region=region, language=language, position=position).first()

    if request.method == 'DELETE':
        if photo is None:
            raise NotFound('There is no background for this day.')
        photo.image.delete(save=False)
        photo.delete()
        return Response({'ok': True})

    if request.method == 'PATCH':
        if photo is None:
            raise NotFound('There is no background for this day.')
        focus = request.data.get('focus')
        if not isinstance(focus, list) or len(focus) != 2:
            raise ValidationError('Choose a part of the photo.')
        photo.focus_x, photo.focus_y = map(_share, focus)
        photo.save(update_fields=['focus_x', 'focus_y'])
        return Response({'photo': _photo_row(request, photo)})

    upload = request.FILES.get('image')
    if upload is None:
        raise ValidationError('Please choose an image.')
    if upload.size > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        raise ValidationError(f'Images must be smaller than {settings.MAX_UPLOAD_SIZE_MB} MB.')
    upload = _checked_image(upload, 'background')

    if photo is None:
        photo = model(region=region, language=language, position=position)
    else:
        photo.image.delete(save=False)
        photo.focus_x = photo.focus_y = 0.5
    photo.image = upload
    photo.save()
    return Response({'photo': _photo_row(request, photo)}, status=status.HTTP_200_OK)


@admin_api(['GET'])
def region_photos(request, region_id):
    return _list_photos(request, RegionPhoto, region_id)


@admin_api(['PUT', 'PATCH', 'DELETE'])
@parser_classes([MultiPartParser, FormParser, JSONObjectParser])
def region_photo(request, region_id, position):
    return _change_photo(request, RegionPhoto, region_id, position)


@admin_api(['GET'])
def inspiration_photos(request, region_id):
    """The backgrounds of the Daily Inspiration page."""
    return _list_photos(request, InspirationPhoto, region_id)


@admin_api(['PUT', 'PATCH', 'DELETE'])
@parser_classes([MultiPartParser, FormParser, JSONObjectParser])
def inspiration_photo(request, region_id, position):
    return _change_photo(request, InspirationPhoto, region_id, position)


# ── home banner (daily inspiration): message + optional image per day ──────

MAX_QUOTE_LENGTH = 300


def _quote_row(request, quote):
    return {'position': quote.position, 'text': quote.text, **image_fields(request, quote.image, 'image')}


def _check_day(position):
    if not 1 <= position <= MAX_PHOTO_POSITION:
        raise ValidationError(f'Day must be between 1 and {MAX_PHOTO_POSITION}.')


@admin_api(['GET'])
def inspirations(request):
    return Response({
        'slots': MAX_PHOTO_POSITION,
        'quotes': [_quote_row(request, q) for q in DailyQuote.objects.filter(language=_language(request)).order_by('position')],
    })


@admin_api(['PUT', 'DELETE'])
@parser_classes([MultiPartParser, FormParser, JSONObjectParser])
def inspiration(request, position):
    """PUT saves the message and/or banner image of a day; DELETE removes the whole day."""
    _check_day(position)
    quote = DailyQuote.objects.filter(position=position, language=_language(request)).first()

    if request.method == 'DELETE':
        if quote is None:
            raise NotFound('There is nothing saved for this day.')
        quote.image.delete(save=False)
        quote.delete()
        return Response({'ok': True})

    upload = request.FILES.get('image')
    has_text = 'text' in request.data
    text = str(request.data.get('text') or '').strip()
    if upload is None and not has_text:
        raise ValidationError('Please write a message or choose an image.')
    if len(text) > MAX_QUOTE_LENGTH:
        raise ValidationError(f'Messages can be at most {MAX_QUOTE_LENGTH} characters.')
    if upload is not None:
        if upload.size > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
            raise ValidationError(f'Images must be smaller than {settings.MAX_UPLOAD_SIZE_MB} MB.')
        upload = _checked_image(upload, 'banner')
    if has_text and not text and upload is None and not (quote and quote.image):
        raise ValidationError('Please write a message.')

    if quote is None:
        quote = DailyQuote(position=position, language=_language(request))
    if has_text:
        quote.text = text
    if upload is not None:
        if quote.image:
            quote.image.delete(save=False)
        quote.image = upload
    quote.save()
    return Response({'quote': _quote_row(request, quote)})


@admin_api(['DELETE'])
def inspiration_image(request, position):
    """Remove only the banner image (the day falls back to its background)."""
    _check_day(position)
    quote = DailyQuote.objects.filter(position=position, language=_language(request)).first()
    if quote is None or not quote.image:
        raise NotFound('There is no banner image for this day.')
    quote.image.delete(save=False)
    quote.image = ''
    if quote.text.strip():
        quote.save()
        return Response({'quote': _quote_row(request, quote)})
    quote.delete()
    return Response({'quote': None})
