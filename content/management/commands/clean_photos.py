import os
import shutil
import tempfile

from django.core.management.base import BaseCommand

from accounts.models import User
from common.images import directory, generate_safely
from common.photos import without_details
from content.image_hooks import IMAGES
from diary.models import EntryMedia, UserBackground


class Command(BaseCommand):
    help = 'Remove the location, time and device from photos stored before uploads were cleaned. Safe to repeat.'

    def handle(self, *args, **options):
        cleaned = already = failed = 0
        for model in (User, UserBackground, EntryMedia):
            attr, kind = IMAGES[model]
            rows = model.objects.exclude(**{attr: ''}).only(attr).order_by('pk')
            if model is EntryMedia:
                rows = rows.filter(kind=EntryMedia.Kind.PHOTO)
            for row in rows.iterator(chunk_size=50):
                field = getattr(row, attr)
                try:
                    if not self.clean(field.path):
                        already += 1
                        continue
                except FileNotFoundError:
                    continue  # removed meanwhile
                except Exception as exc:
                    failed += 1
                    self.stderr.write(f'Could not clean {field.name}: {exc}')
                    continue
                cleaned += 1
                # The small copies belong to the old file.
                shutil.rmtree(directory(field.name), ignore_errors=True)
                generate_safely(field, kind)
        self.stdout.write(f'Photos cleaned: {cleaned}, already clean: {already}, failed: {failed}')

    def clean(self, path):
        with open(path, 'rb') as file:
            data = file.read()
        clean = without_details(data)
        if clean == data:
            return False
        # Written beside the photo, then swapped in, so it is never half written.
        handle, temp = tempfile.mkstemp(dir=os.path.dirname(path))
        try:
            with os.fdopen(handle, 'wb') as file:
                file.write(clean)
            shutil.copymode(path, temp)
            os.replace(temp, path)
        except BaseException:
            os.unlink(temp)
            raise
        return True
