"""Placeholder content so the app works before the client sends theirs.

Copies images from the Flutter project's assets folder. Safe to run again:
existing rows are left alone.
"""

import json
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from content.models import DailyQuote, Faq, Page, Region, RegionPhoto
from content.spanish import FAQS_ES, REGIONS_ES

DEFAULT_ASSETS = settings.BASE_DIR.parent / 'anamarjorie' / 'assets'

REGIONS = [
    ('Europe', 'eurupe.png'),
    ('Asia', 'asia.png'),
    ('Africa', 'africa.png'),
    ('America', 'america.png'),
    ('Serenity', 'america.png'),
]
# Placeholder daily photo: the app's diary-page design (photo + lined paper +
# PHOTO/VIDEO/AUDIO/NOTE toolbar). The client's 30 photos per region replace it.
DAILY_IMAGES = ['memoryBackground.png']

QUOTES = [
    'Every day is a new opportunity to choose kindness toward yourself.',
    'Small moments today become the memories they treasure tomorrow.',
    'You are exactly the mother your child needs.',
    'Love is in the little things you do every day.',
    'Slow down and notice the magic in ordinary days.',
    'Your patience today is a gift for a lifetime.',
]

# About / Terms / Privacy text taken from the app's current screens.
PAGES = json.loads((Path(__file__).with_name('pages_seed.json')).read_text(encoding='utf-8'))

FAQS = [
    ("What is Mom's Diary?",
     "Mom's Diary is a private space to keep your motherhood journey. Write a note for each day and add photos, videos, and voice recordings, all in a beautiful diary page."),
    ('How do I write a memory?',
     "Tap the + button on the bottom bar to open today's page, or open any day from the Memories tab. Type your note, add photos, videos, or audio with the buttons at the bottom of the page, then tap Save."),
    ('Can I add more than one child?',
     'Yes. Go to More → Children and add as many children as you like.'),
    ('Can I add photos, videos, and audio to a memory?',
     'Yes. Each plan has a daily limit for each type. The Free plan allows 1 photo and 1 voice recording per day. Paid plans allow up to 5 photos, plus a video and a voice recording. You can see the details by tapping your plan badge (for example Free) at the top of the More screen to open Subscription & Pricing.'),
    ('How do I record a voice memory?',
     'On a memory page, tap AUDIO, allow microphone access, then tap the microphone button to start and the stop button to finish. You can listen back, retake it, or add it to your memory. Recordings can be up to 5 minutes long.'),
    ('How do I remove a photo, video, or recording?',
     'Press and hold the item on the memory page and confirm that you want to remove it.'),
    ('What are the daily backgrounds and the daily inspiration?',
     'Each day of the month shows a different diary background and an inspiring message. The backgrounds depend on the region you choose, and the same photo returns on the same day every month.'),
    ('Can I change my region?',
     'Yes. Go to More → Change Region and pick a new region. All your days, including past memories, then show the backgrounds of the new region.'),
    ('Can I use my own photos as diary backgrounds?',
     'Yes, on the paid plans. Your own photos then replace the regional backgrounds.'),
    ('Where do I find my favorite days?',
     'Days you save as favorites appear in the Favorite tab, where you can also remove them.'),
    ('How can I upgrade my subscription?',
     'On the More screen, tap your plan badge (for example Free) at the top to open Subscription & Pricing, compare the Free, Monthly, and Yearly plans, and choose the one that suits you.'),
    ('How do I cancel my subscription?',
     'Subscriptions are managed through the app store or payment provider you used to subscribe. Cancel there and your plan stays active until the end of the period you already paid for. Your memories stay safe in your diary.'),
    ('I forgot my password. What should I do?',
     "On the sign-in screen tap Forgot Password, enter your email, and we will send you a verification code. Enter the code, then choose a new password. You can also change your password any time under More → Account → Change Password."),
    ('Is my diary private?',
     'Yes. Your memories are visible only to you when you are signed in. We do not sell your information or use your memories for advertising. You can read more in the Privacy Policy.'),
    ('How do I delete my account?',
     'Go to More → Account → Delete Account. This permanently removes your profile and all of your memories, photos, videos, and recordings, and it cannot be undone.'),
]


class Command(BaseCommand):
    help = 'Create placeholder regions, 30 daily photos per region, quotes, pages and FAQs.'

    def add_arguments(self, parser):
        parser.add_argument('--assets', default=str(DEFAULT_ASSETS), help='Folder with placeholder images.')
        parser.add_argument('--days', type=int, default=30)
        parser.add_argument('--refresh-text', action='store_true',
                            help='Overwrite the About / Terms / Privacy pages and the FAQs with the texts in this file.')
        parser.add_argument('--replace-photos', action='store_true',
                            help='Delete existing region photos and re-create the placeholders.')

    def handle(self, *args, assets, days, replace_photos, refresh_text=False, **options):
        assets = Path(assets)
        if not assets.is_dir():
            self.stderr.write(f'Assets folder not found: {assets} — images skipped.')
        daily = [assets / name for name in DAILY_IMAGES if (assets / name).exists()]

        for order, (name, cover) in enumerate(REGIONS):
            region, created = Region.objects.get_or_create(name=name, defaults={'order': order, 'name_es': REGIONS_ES.get(name, '')})
            if not region.cover_image and (assets / cover).exists():
                with open(assets / cover, 'rb') as fh:
                    region.cover_image.save(cover, File(fh), save=True)
            if replace_photos:
                for old in region.photos.all():
                    old.image.delete(save=False)
                    old.delete()
            if daily and not region.photos.exists():
                for position in range(1, days + 1):
                    src = daily[(position - 1) % len(daily)]
                    photo = RegionPhoto(region=region, position=position)
                    with open(src, 'rb') as fh:
                        photo.image.save(f'{region.slug}-{position:02d}{src.suffix}', File(fh), save=True)
            self.stdout.write(f'{"Created" if created else "Kept"} region {name} ({region.photos.count()} photos)')

        for position in range(1, days + 1):
            DailyQuote.objects.get_or_create(
                position=position, language='en', defaults={'text': QUOTES[(position - 1) % len(QUOTES)]}
            )
        for slug, page in PAGES.items():
            obj, created = Page.objects.get_or_create(
                slug=slug, defaults={'title': page['title'], 'body': page['body']}
            )
            is_placeholder = obj.body.startswith(('Placeholder', 'Diario de Mama is a daily'))
            if not created and is_placeholder:
                obj.title, obj.body = page['title'], page['body']
                obj.save()
        if refresh_text:
            for slug, page in PAGES.items():
                Page.objects.update_or_create(slug=slug, defaults={'title': page['title'], 'body': page['body']})
            Faq.objects.all().delete()
        if not Faq.objects.exists():
            Faq.objects.bulk_create(
                Faq(question=q, answer=a, question_es=FAQS_ES[q][0], answer_es=FAQS_ES[q][1], order=i)
                for i, (q, a) in enumerate(FAQS)
            )

        self.stdout.write(self.style.SUCCESS(
            f'Done: {Region.objects.count()} regions, {DailyQuote.objects.count()} quotes, '
            f'{Page.objects.count()} pages, {Faq.objects.count()} FAQs.'
        ))
