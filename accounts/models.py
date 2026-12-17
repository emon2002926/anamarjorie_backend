import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class Plan(models.TextChoices):
    FREE = 'Free', 'Free'
    MONTHLY = 'Monthly', 'Monthly'
    YEARLY = 'Yearly', 'Yearly'


class UserManager(BaseUserManager):
    """Users log in with their email; `username` is not used."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError('Email is required.')
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault('is_staff', False)
        extra.setdefault('is_superuser', False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault('is_staff', True)
        extra.setdefault('is_superuser', True)
        extra.setdefault('admin_role', User.AdminRole.SUPER_ADMIN)
        return self._create_user(email, password, **extra)

    def app_users(self):
        """Mobile-app users (admins are not listed in the admin panel's Users page)."""
        return self.filter(is_staff=False)


class User(AbstractUser):
    class Status(models.TextChoices):
        ACTIVE = 'Active', 'Active'
        INACTIVE = 'Inactive', 'Inactive'

    class AdminRole(models.TextChoices):
        NONE = '', 'Not an admin'
        ADMIN = 'Admin', 'Admin'
        SUPER_ADMIN = 'Super Admin', 'Super Admin'

    username = None
    first_name = None
    last_name = None
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150, blank=True)
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    country = models.CharField(max_length=80, blank=True)
    avatar = models.ImageField(upload_to='avatars/', blank=True)
    region = models.ForeignKey(
        'content.Region', null=True, blank=True, on_delete=models.SET_NULL, related_name='users'
    )
    notifications_enabled = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)

    plan = models.CharField(max_length=10, choices=Plan.choices, default=Plan.FREE)
    plan_expires_at = models.DateTimeField(null=True, blank=True)

    admin_role = models.CharField(max_length=12, choices=AdminRole.choices, default='', blank=True)
    last_active_at = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.email

    @property
    def sl_no(self):
        return f'#{1231 + (self.id or 0)}'

    @property
    def is_paid(self):
        if self.plan == Plan.FREE:
            return False
        return self.plan_expires_at is None or self.plan_expires_at > timezone.now()

    @property
    def effective_plan(self):
        return self.plan if self.is_paid else Plan.FREE


class Child(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='children')
    name = models.CharField(max_length=100)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']
        verbose_name_plural = 'children'

    def __str__(self):
        return self.name


class PasswordResetCode(models.Model):
    """5-digit email code → one-time reset token. Used by app users and admins."""

    email = models.EmailField(db_index=True)
    code = models.CharField(max_length=5)
    reset_token = models.CharField(max_length=64, blank=True, db_index=True)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']

    @classmethod
    def issue(cls, email):
        email = email.lower()
        cls.objects.filter(email=email, used=False).update(used=True)
        return cls.objects.create(
            email=email,
            code=f'{secrets.randbelow(90000) + 10000}',
            expires_at=timezone.now() + timedelta(minutes=settings.RESET_CODE_TTL_MINUTES),
        )

    @classmethod
    def verify_code(cls, email, code):
        row = cls.objects.filter(email=email.lower(), code=str(code).strip(), used=False).first()
        if not row or row.expires_at < timezone.now():
            return None
        row.reset_token = secrets.token_hex(24)
        row.save(update_fields=['reset_token'])
        return row.reset_token

    @classmethod
    def consume_code(cls, email, code):
        """Check a 5-digit code and use it up (sign-up verification)."""
        row = cls.objects.filter(email=email.lower(), code=str(code).strip(), used=False).first()
        if not row or row.expires_at < timezone.now():
            return False
        row.used = True
        row.save(update_fields=['used'])
        return True

    @classmethod
    def consume_token(cls, email, token):
        row = cls.objects.filter(
            email=email.lower(), reset_token=str(token), used=False
        ).exclude(reset_token='').first()
        if not row or row.expires_at < timezone.now():
            return False
        row.used = True
        row.save(update_fields=['used'])
        return True
