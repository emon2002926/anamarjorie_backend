"""Mobile API — authentication and profile."""

from django.contrib.auth import authenticate
from django.db import transaction
from django.db.models import Max
from rest_framework import serializers, status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.exceptions import AuthenticationFailed, NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from billing.plans import plan_for
from common.i18n import tr
from common.photos import clean_upload
from common.responses import created, ok
from diary.services import give_to_first_child

from .authentication import check_session
from .emails import send_reset_code, send_signup_code
from .limits import check_sign_in
from .models import Child, PasswordResetCode, User
from .serializers import (
    ChangePasswordSerializer,
    ChildSerializer,
    DeleteAccountSerializer,
    ProfileSerializer,
    RegisterSerializer,
    ResetPasswordSerializer,
    child_payload,
    user_payload,
)


def _tokens(user):
    refresh = RefreshToken.for_user(user)
    return {'access': str(refresh.access_token), 'refresh': str(refresh)}


def _auth_payload(user, request):
    return {**_tokens(user), 'user': user_payload(user, request)}


@api_view(['POST'])
@permission_classes([AllowAny])
def register_send_code(request):
    """Step 1 of sign-up: email a 5-digit code to prove the address is theirs."""
    email = str(request.data.get('email', '')).strip().lower()
    try:
        serializers.EmailField().run_validation(email)
    except serializers.ValidationError:
        raise ValidationError({'email': ['Enter a valid email address.']})
    if User.objects.filter(email__iexact=email).exists():
        raise ValidationError({'email': ['An account with this email already exists.']})
    row = PasswordResetCode.issue(email)
    send_signup_code(email, row.code)
    return ok(None, 'A 5-digit verification code has been sent to your email.')


@api_view(['POST'])
@permission_classes([AllowAny])
def register(request):
    """Step 2 of sign-up: create the account once the emailed code is correct."""
    serializer = RegisterSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    email = serializer.validated_data['email']
    code = str(request.data.get('code', '')).strip()
    if len(code) != 5:
        raise ValidationError({'code': ['Please enter the 5-digit verification code.']})
    if not PasswordResetCode.consume_code(email, code):
        raise ValidationError({'code': ['Invalid or expired verification code.']})
    with transaction.atomic():
        user = serializer.save()
    return created(_auth_payload(user, request), 'Account created.')


@api_view(['POST'])
@permission_classes([AllowAny])
def login(request):
    email = str(request.data.get('email', '')).strip().lower()
    password = str(request.data.get('password', ''))
    if not email or not password:
        raise ValidationError({'detail': 'Email and password are required.'})
    check_sign_in(email)
    user = authenticate(request, email=email, password=password)
    if user is None:
        raise AuthenticationFailed('Invalid email or password.')
    if user.status == User.Status.INACTIVE:
        raise AuthenticationFailed('This account is inactive. Please contact support.')
    return ok(_auth_payload(user, request), 'Signed in.')


@api_view(['POST'])
@permission_classes([AllowAny])
def refresh_token(request):
    try:
        refresh = RefreshToken(str(request.data.get('refresh', '')))
        user = User.objects.get(pk=refresh['user_id'], is_active=True)
    except (TokenError, KeyError, ValueError, User.DoesNotExist) as exc:
        raise AuthenticationFailed('Session expired. Please sign in again.') from exc
    check_session(user, refresh)
    return ok({'access': str(refresh.access_token)})


@api_view(['POST'])
@permission_classes([AllowAny])
def forgot_password(request):
    email = str(request.data.get('email', '')).strip().lower()
    if not email:
        raise ValidationError({'detail': 'Email address is required.'})
    if not User.objects.filter(email__iexact=email, is_active=True).exists():
        raise NotFound('User does not exist.')
    row = PasswordResetCode.issue(email)
    send_reset_code(email, row.code)
    return ok(None, 'A 5-digit code has been sent to your email.')


@api_view(['POST'])
@permission_classes([AllowAny])
def verify_otp(request):
    email = str(request.data.get('email', '')).strip()
    code = str(request.data.get('code', '')).strip()
    if len(code) != 5:
        raise ValidationError({'detail': 'Please enter the 5-digit verification code.'})
    token = PasswordResetCode.verify_code(email, code)
    if not token:
        raise ValidationError({'detail': 'Invalid or expired verification code.'})
    return ok({'reset_token': token}, 'Code verified.')


@api_view(['POST'])
@permission_classes([AllowAny])
def reset_password(request):
    serializer = ResetPasswordSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    if not PasswordResetCode.consume_token(data['email'], data['reset_token']):
        raise ValidationError({'detail': 'Reset session expired. Please request a new code.'})
    user = User.objects.filter(email__iexact=data['email']).first()
    if user is None:
        raise ValidationError({'detail': 'Reset session expired. Please request a new code.'})
    user.set_password(data['password'])
    user.save(update_fields=['password'])
    return ok(None, 'Password updated. You can now sign in.')


@api_view(['POST'])
def change_password(request):
    serializer = ChangePasswordSerializer(data=request.data, context={'user': request.user})
    serializer.is_valid(raise_exception=True)
    request.user.set_password(serializer.validated_data['new_password'])
    request.user.save(update_fields=['password'])
    # Every device is signed out now; these keep the one in use signed in.
    return ok(_tokens(request.user), 'Password changed successfully.')


@api_view(['DELETE'])
def delete_account(request):
    serializer = DeleteAccountSerializer(data=request.data, context={'user': request.user})
    serializer.is_valid(raise_exception=True)
    request.user.delete()
    return ok(None, 'Your account has been deleted.')


@api_view(['GET', 'PATCH'])
def me(request):
    if request.method == 'PATCH':
        serializer = ProfileSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(user_payload(request.user, request), 'Profile updated successfully.')
    return ok(user_payload(request.user, request))


@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser])
def upload_avatar(request):
    image = request.FILES.get('image')
    if image is None:
        raise ValidationError({'detail': 'Please choose an image.'})
    image = clean_upload(image)
    user = request.user
    if user.avatar:
        user.avatar.delete(save=False)
    user.avatar = image
    user.save(update_fields=['avatar'])
    return ok(user_payload(user, request), 'Profile photo updated.')


def _check_room(user, adding=1):
    """Children who are there already always stay, also when the plan got smaller."""
    plan = plan_for(user)
    most = plan['max_children']
    if most is not None and user.children.count() + adding > most:
        raise PermissionDenied(tr(
            'The {plan} plan includes {limit} {noun}. With a bigger plan you can add more.',
            plan=plan['name'], limit=most, noun='child' if most == 1 else 'children',
        ))


def _save_names(user, names):
    """App versions that know only names send the whole list. A child keeps its
    photo and birthday: it is found by its name, or by its place when it was renamed.
    One with memories is never removed like this: those versions say they are kept."""
    before = list(user.children.all())
    left = {child.id: child for child in before}
    found = {}
    for i, name in enumerate(names):
        same = next((c for c in left.values() if c.name == name), None)
        if same:
            found[i] = left.pop(same.id)
    if len(names) >= len(before):  # else one was removed, and the places have moved
        for i, child in enumerate(before):
            if i not in found and child.id in left:
                found[i] = left.pop(child.id)
    user.children.filter(id__in=left, entries=None).delete()
    if len(found) < len(names):
        _check_room(user, len(names) - len(found))
    for i, name in enumerate(names):
        child = found.get(i) or Child(user=user)
        child.name, child.order = name, i
        child.save(update_fields=['name', 'order'] if child.pk else None)
    for i, child in enumerate(user.children.filter(id__in=left), start=len(names)):
        child.order = i
        child.save(update_fields=['order'])
    give_to_first_child(user)


@api_view(['GET', 'POST', 'PUT'])
def children(request):
    user = request.user
    if request.method == 'POST':
        serializer = ChildSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            _check_room(user)
            last = user.children.aggregate(last=Max('order'))['last']
            child = Child.objects.create(
                user=user, order=0 if last is None else last + 1, **serializer.validated_data
            )
            give_to_first_child(user)
        return created(child_payload(child, request), 'Child added.')
    if request.method == 'PUT':
        names = request.data.get('children')
        if not isinstance(names, list):
            raise ValidationError({'children': 'Send a list of names.'})
        names = [str(n).strip()[:100] for n in names if str(n).strip()]
        with transaction.atomic():
            _save_names(user, names)
    data = [child_payload(c, request) for c in user.children.all()]
    message = 'Children saved.' if request.method == 'PUT' else ''
    return ok(data, message, status=status.HTTP_200_OK)


def _own_child(request, child_id):
    child = request.user.children.filter(id=child_id).first()
    if child is None:
        raise NotFound('Child not found.')
    return child


@api_view(['GET', 'PATCH', 'DELETE'])
def child_detail(request, child_id):
    child = _own_child(request, child_id)
    if request.method == 'GET':
        # The app says how many memories go with the child before it removes one.
        return ok({**child_payload(child, request), 'memories': child.entries.count()})
    if request.method == 'DELETE':
        if child.entries.exists() and request.query_params.get('memories') != 'delete':
            raise ValidationError({'detail': 'This child has memories. Update the app to remove them together.'})
        child.delete()
        return ok(None, 'Child removed.')
    serializer = ChildSerializer(child, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return ok(child_payload(child, request), 'Child saved.')


@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser])
def upload_child_photo(request, child_id):
    child = _own_child(request, child_id)
    image = request.FILES.get('image')
    if image is None:
        raise ValidationError({'detail': 'Please choose an image.'})
    image = clean_upload(image)
    if child.photo:
        child.photo.delete(save=False)
    child.photo = image
    child.save(update_fields=['photo'])
    return ok(child_payload(child, request), 'Photo updated.')
