from django.core.management.base import BaseCommand

from common.media_length import seconds_of
from diary.models import EntryMedia


class Command(BaseCommand):
    help = 'Save the size and length of files stored before uploads were measured. Safe to repeat.'

    def handle(self, *args, **options):
        measured = failed = 0
        rows = EntryMedia.objects.filter(size=None).order_by('pk')
        for row in rows.iterator(chunk_size=50):
            try:
                with row.file.open('rb') as file:
                    row.size = file.size
                    row.seconds = None if row.kind == EntryMedia.Kind.PHOTO else seconds_of(file)
            except OSError as exc:
                failed += 1
                self.stderr.write(f'Could not measure {row.file.name}: {exc}')
                continue
            # Without save(): the file itself did not change. It may be gone meanwhile.
            measured += EntryMedia.objects.filter(pk=row.pk).update(size=row.size, seconds=row.seconds)
        self.stdout.write(f'Files measured: {measured}, failed: {failed}')
