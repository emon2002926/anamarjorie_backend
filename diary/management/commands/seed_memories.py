"""Seed sample diary entries for one user (dev only).

    python manage.py seed_memories --email imanemon796055@gmail.com
"""

import datetime as dt

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from content.models import RegionPhoto
from diary.models import DiaryEntry, EntryMedia

# (day offset from the 1st of the month, note, attach a photo?)
SAMPLES = [
    (1, 'Her first real giggle today. I replayed it in my head all evening.', True),
    (3, 'Rainy afternoon. We built a blanket fort and read three books inside it.', False),
    (5, 'He took his first steps from the sofa to the table. I cried, he clapped.', True),
    (8, 'Tired, but grateful. A slow morning with coffee that was still hot.', False),
    (10, 'Park day. She waved at every dog and every dog waved back.', True),
    (12, 'Made pancakes shaped like stars. Most of them ended up as blobs.', False),
    (14, 'Bedtime story number 400 and she still asks for the one about the moon.', True),
    (15, 'Quiet day. Remembering that I am exactly the mother my child needs.', False),
]

# Used by --full: a note for most days of the month, a photo every third entry.
NOTE_POOL = [
    'Slow morning, pancakes and cartoons in pajamas.',
    'She said "mama" and then looked very proud of herself.',
    'Nap time lasted three whole hours. I did nothing and it was perfect.',
    'A walk after lunch. He pointed at every bird and shouted.',
    'Bath time splashes everywhere. The bathroom floor is now a lake.',
    'We drew with chalk outside until the light went orange.',
    'Rough night, but the morning cuddle made up for it.',
    'Tried a new fruit today. Verdict: the face said it all.',
    'Dancing in the kitchen while dinner cooked.',
    'Visited grandma. Cookies, stories and a lot of hugs.',
    'She helped me water the plants and soaked the cat instead.',
    'First time he fell asleep on my shoulder in months.',
    'Rainy day puzzle marathon. Nine pieces, big celebration.',
    'Learned a new word today. Now he says it about forty times an hour.',
    'Quiet evening, bedtime story and a very sleepy goodnight.',
]


class Command(BaseCommand):
    help = 'Create sample diary entries (with some photos) for one user.'

    def add_arguments(self, parser):
        parser.add_argument('--email', required=True)
        parser.add_argument('--year', type=int, default=dt.date.today().year)
        parser.add_argument('--month', type=int, default=dt.date.today().month)
        parser.add_argument('--full', action='store_true',
                            help='Fill most days of the month instead of the short sample list.')

    def handle(self, *args, email, year, month, full=False, **opts):
        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            raise CommandError(f'No user with email {email}')

        photos = list(RegionPhoto.objects.filter(region_id=user.region_id)[:30])
        samples = SAMPLES
        if full:
            last = (dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)).day
            days = [d for d in range(1, last + 1) if d % 3 != 0]
            samples = [(d, NOTE_POOL[(d + month) % len(NOTE_POOL)], i % 3 == 0)
                       for i, d in enumerate(days)]
        made = 0
        child = user.children.first()
        for i, (day, note, with_photo) in enumerate(samples):
            date = dt.date(year, month, day)
            entry, created = DiaryEntry.objects.update_or_create(
                user=user, child=child, date=date,
                defaults={'note': note, 'region_id': user.region_id},
            )
            made += created
            if with_photo and photos and not entry.media.exists():
                src = photos[(i * 3) % len(photos)].image
                with src.open('rb') as fh:
                    media = EntryMedia(entry=entry, kind=EntryMedia.Kind.PHOTO, order=0)
                    media.file.save(f'seed-{date.isoformat()}.png', ContentFile(fh.read()), save=True)
        self.stdout.write(self.style.SUCCESS(
            f'{made} new / {len(samples) - made} updated entries for {user.email} ({year}-{month:02d})'))
