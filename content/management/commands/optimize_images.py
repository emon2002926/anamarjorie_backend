from django.core.management.base import BaseCommand
from common.images import generate_safely
from content.image_hooks import IMAGES
from diary.models import EntryMedia


class Command(BaseCommand):
    help = 'Build missing WebP variants. Safe to interrupt and resume.'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, help='Stop after this many new images')

    def handle(self, *args, **options):
        made = skipped = failed = 0
        for model, (attr, kind) in IMAGES.items():
            rows = model.objects.exclude(**{attr: ''}).only(attr).order_by('pk')
            if model is EntryMedia:
                rows = rows.filter(kind='photo')
            for row in rows.iterator(chunk_size=50):
                if options['limit'] is not None and made >= options['limit']:
                    break
                result = generate_safely(getattr(row, attr), kind)
                if result is None:
                    failed += 1
                elif result:
                    made += 1
                else:
                    skipped += 1
        self.stdout.write(f'Images processed: {made}, already current: {skipped}, failed: {failed}')
