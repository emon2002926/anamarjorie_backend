import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = 'Create (or promote) a Super Admin who can sign in to the admin panel and /django-admin/.'

    def add_arguments(self, parser):
        parser.add_argument('--email', required=True)
        parser.add_argument('--name', default='')
        parser.add_argument('--password', help='Prompted for when omitted.')

    def handle(self, *args, email, name, password, **options):
        email = email.strip().lower()
        password = password or getpass.getpass('Password: ')
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(' '.join(exc.messages)) from exc
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            user = User.objects.create_superuser(email=email, password=password, full_name=name)
            self.stdout.write(self.style.SUCCESS(f'Created Super Admin {email}'))
        else:
            user.is_staff = user.is_superuser = True
            user.admin_role = User.AdminRole.SUPER_ADMIN
            if name:
                user.full_name = name
            user.set_password(password)
            user.save()
            self.stdout.write(self.style.SUCCESS(f'Promoted {email} to Super Admin'))
