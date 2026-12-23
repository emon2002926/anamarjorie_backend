"""Read-only: lists the days that have no background of their own.

    python manage.py check_backgrounds
"""

from collections import defaultdict
from hashlib import sha256

from django.core.management.base import BaseCommand

from content.models import LANGUAGES, Region

DAYS = range(1, 32)


def _digest(field):
    try:
        with field.storage.open(field.name) as fh:
            return sha256(fh.read()).hexdigest()
    except OSError:
        return None


def _days(days):
    return ', '.join(map(str, sorted(days))) or '-'


class Command(BaseCommand):
    help = 'List days whose background is missing, or is the same image as another day.'

    def handle(self, *args, **options):
        for region in Region.objects.order_by('order', 'id'):
            for language, label in LANGUAGES:
                days_by_image = defaultdict(list)
                missing = set(DAYS)
                broken = []
                for photo in region.photos.filter(language=language):
                    missing.discard(photo.position)
                    digest = _digest(photo.image)
                    if digest is None:
                        broken.append(photo.position)
                    else:
                        days_by_image[digest].append(photo.position)
                self.stdout.write(f'{region.name} / {label}')
                self.stdout.write(f'  no image:    {_days(missing)}')
                if broken:
                    self.stdout.write(f'  file lost:   {_days(broken)}')
                for days in days_by_image.values():
                    if len(days) > 1:
                        self.stdout.write(f'  same image:  {_days(days)}')
