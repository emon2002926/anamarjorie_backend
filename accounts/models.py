import secrets
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models import F
from django.utils import timezone


# The plans before December 2026. App versions from then still ask for them.
EARLIER_PLANS = {
    'Free': 'Basic', 'Standard': 'Silver', 'Premium': 'Silver', 'Pro': 'Gold',
    'Monthly': 'Silver', 'Yearly': 'Silver',
}


class Plan(models.TextChoices):
    BASIC = 'Basic', 'Basic'
    SILVER = 'Silver', 'Silver'
    GOLD = 'Gold', 'Gold'

    @classmethod
    def named(cls, name):
        """The plan called [name], also by its earlier name; None when there is none."""
        name = EARLIER_PLANS.get(name, name) if isinstance(name, str) else None
        return cls(name) if name in cls.values else None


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

    plan = models.CharField(max_length=10, choices=Plan.choices, default=Plan.BASIC)
    plan_expires_at = models.DateTimeField(null=True, blank=True)
    # Test phase: the plan picked in the app without paying. It only counts while
    # settings.PLAN_TESTING is on; the real plan above stays as it is.
    # db_default: the version before this one can still create accounts.
    test_plan = models.CharField(
        max_length=10, choices=Plan.choices, blank=True, default='', db_default=''
    )

    admin_role = models.CharField(max_length=12, choices=AdminRole.choices, default='', blank=True)
    last_active_at = models.DateTimeField(null=True, blank=True)
    # Sign-ins made before this moment no longer count (see accounts.authentication).
    sessions_valid_from = models.DateTimeField(null=True, blank=True, editable=False)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        # set_password() keeps the new password here until it is saved. A changed
        # password signs out every device, wherever it was changed.
        changed = self._password is not None and self.pk is not None
        if changed:
            self.sessions_valid_from = timezone.now()
            if kwargs.get('update_fields') is not None:
                kwargs['update_fields'] = {*kwargs['update_fields'], 'sessions_valid_from'}
        super().save(*args, **kwargs)
        if changed:
            SignInGuard.objects.filter(email=self.email.lower()).delete()

    @property
    def sl_no(self):
        return f'#{1231 + (self.id or 0)}'

    @property
    def effective_plan(self):
        """The plan that counts right now."""
        plan = self.plan
        if settings.PLAN_TESTING and self.test_plan:
            plan = self.test_plan
        elif self.plan_expires_at is not None and self.plan_expires_at <= timezone.now():
            plan = Plan.BASIC
        return Plan.named(plan) or Plan.BASIC

    @property
    def is_paid(self):
        return self.effective_plan != Plan.BASIC


def child_photo_path(child, filename):
    """Uploaded files open without signing in, so nobody may be able to guess the address."""
    return f'children/{secrets.token_urlsafe(16)}{Path(filename).suffix.lower()}'


class Child(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='children')
    name = models.CharField(max_length=100)
    birthday = models.DateField(null=True, blank=True)
    # db_default: the version before this one can still add children.
    photo = models.ImageField(upload_to=child_photo_path, blank=True, default='', db_default='')
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']
        verbose_name_plural = 'children'

    def __str__(self):
        return self.name


class SignInGuard(models.Model):
    """Wrong passwords in a row for one email (see accounts.limits)."""

    email = models.CharField(max_length=254, unique=True)
    failures = models.PositiveIntegerField(default=0)
    wait_until = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(default=timezone.now, db_index=True)


class PasswordResetCode(models.Model):
    """5-digit email code → one-time reset token. Used by app users and admins."""

    MAX_TRIES = 5
    # New codes for one email: without this, asking again would give endless tries.
    MAX_CODES = ((timedelta(hours=1), 5), (timedelta(days=1), 10))

    email = models.EmailField(db_index=True)
    code = models.CharField(max_length=5)
    reset_token = models.CharField(max_length=64, blank=True, db_index=True)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)
    tries = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']

    @classmethod
    def issue(cls, email):
        from .limits import TooManyTries

        email = email.lower()
        codes = cls.objects.filter(email=email)
        for period, most in cls.MAX_CODES:
            if codes.filter(created_at__gt=timezone.now() - period).count() >= most:
                raise TooManyTries('You asked for too many codes. Please try again later.')
        codes.filter(used=False).update(used=True)
        return cls.objects.create(
            email=email,
            code=f'{secrets.randbelow(90000) + 10000}',
            expires_at=timezone.now() + timedelta(minutes=settings.RESET_CODE_TTL_MINUTES),
        )

    @classmethod
    def _matching(cls, email, code):
        """The open code of [email] if [code] is right. After MAX_TRIES it stops working."""
        from .limits import TooManyTries

        row = cls.objects.filter(email=email.lower(), used=False).first()
        if not row or row.expires_at < timezone.now():
            return None
        # Counted before comparing, so tries sent at the same moment all count.
        counted = cls.objects.filter(pk=row.pk, tries__lt=cls.MAX_TRIES).update(tries=F('tries') + 1)
        if not counted:
            raise TooManyTries('Too many wrong codes. Please ask for a new code.')
        return row if secrets.compare_digest(row.code.encode(), str(code).strip().encode()) else None

    @classmethod
    def verify_code(cls, email, code):
        row = cls._matching(email, code)
        if row is None:
            return None
        row.reset_token = secrets.token_hex(24)
        row.save(update_fields=['reset_token'])
        return row.reset_token

    @classmethod
    def consume_code(cls, email, code):
        """Check a 5-digit code and use it up (sign-up verification)."""
        row = cls._matching(email, code)
        if row is None:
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
