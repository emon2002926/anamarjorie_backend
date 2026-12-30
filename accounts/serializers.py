from datetime import timedelta

from django.conf import settings
from django.contrib.auth import password_validation
from django.utils import timezone
from rest_framework import serializers

from billing.plans import plan_for, storage
from content.language import localized, request_language
from content.models import Region
from common.images import image_fields

from .models import Child, User


def child_payload(child, request):
    return {
        'id': child.id,
        'name': child.name,
        'birthday': child.birthday.isoformat() if child.birthday else None,
        **image_fields(request, child.photo, 'photo'),
    }


def user_payload(user, request):
    region = user.region
    return {
        'id': user.id,
        'full_name': user.full_name,
        'email': user.email,
        'address': user.address,
        **image_fields(request, user.avatar, 'avatar'),
        'region': {
            'id': region.id,
            'name': region.name,
            'display_name': localized(region, 'name', request_language(request)),
        } if region else None,
        'notifications_enabled': user.notifications_enabled,
        'plan': plan_for(user),
        'plan_testing': settings.PLAN_TESTING,
        'storage': storage(user),
        'plan_expires_at': user.plan_expires_at.isoformat() if user.plan_expires_at else None,
        'children': [child_payload(c, request) for c in user.children.all()],
    }


class RegionField(serializers.PrimaryKeyRelatedField):
    def get_queryset(self):
        return Region.objects.filter(is_active=True)


class RegisterSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    region = RegionField(required=False, allow_null=True)
    children = serializers.ListField(
        child=serializers.CharField(max_length=100, allow_blank=True), required=False
    )

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return value

    def validate_password(self, value):
        password_validation.validate_password(value)
        return value

    def create(self, data):
        user = User.objects.create_user(
            email=data['email'],
            password=data['password'],
            full_name=data['full_name'].strip(),
            region=data.get('region'),
        )
        names = [n.strip() for n in data.get('children', []) if n.strip()]
        Child.objects.bulk_create(
            Child(user=user, name=name, order=i) for i, name in enumerate(names)
        )
        return user


class ProfileSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, required=False)
    address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    region = RegionField(required=False)
    notifications_enabled = serializers.BooleanField(required=False)

    def update(self, user, data):
        for key, value in data.items():
            setattr(user, key, value.strip() if isinstance(value, str) else value)
        user.save(update_fields=list(data.keys()))
        return user


class ChildSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    birthday = serializers.DateField(required=False, allow_null=True)

    def validate_birthday(self, value):
        # One day more: somewhere it is tomorrow already.
        if value and value > timezone.localdate() + timedelta(days=1):
            raise serializers.ValidationError('The birthday cannot be in the future.')
        return value

    def update(self, child, data):
        for key, value in data.items():
            setattr(child, key, value)
        child.save(update_fields=list(data.keys()))
        return child


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField()
    new_password = serializers.CharField()

    def validate_old_password(self, value):
        if not self.context['user'].check_password(value):
            raise serializers.ValidationError('Your current password is incorrect.')
        return value

    def validate_new_password(self, value):
        password_validation.validate_password(value, self.context['user'])
        return value


class DeleteAccountSerializer(serializers.Serializer):
    password = serializers.CharField()

    def validate_password(self, value):
        if not self.context['user'].check_password(value):
            raise serializers.ValidationError('Incorrect password.')
        return value


class ResetPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()
    reset_token = serializers.CharField()
    password = serializers.CharField()

    def validate_password(self, value):
        password_validation.validate_password(value)
        return value
