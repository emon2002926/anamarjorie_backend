import datetime as dt
from unittest import mock

from accounts.models import User
from common.testing import MediaTestCase, png
from content.models import DailyQuote, Region, RegionPhoto

from .models import DayFavorite, DiaryEntry, EntryMedia

URL = '/api/v1/home'


class HomeTests(MediaTestCase):
    def setUp(self):
        self.region = Region.objects.create(name='Europe')
        for pos in range(1, 11):
            RegionPhoto.objects.create(region=self.region, position=pos, image=png(f'eu{pos}.png'))
        DailyQuote.objects.create(position=9, text='Quote 9')
        self.user = User.objects.create_user('mama@example.com', 'secret123', region=self.region)
        self.client.force_authenticate(self.user)

    def get_home(self, **headers):
        with mock.patch('diary.home._today', return_value=dt.date(2026, 11, 9)):
            res = self.client.get(URL, **headers)
        self.assertEqual(res.status_code, 200)
        return res.json()['data']

    def add_entry(self, day, note='', user=None):
        return DiaryEntry.objects.create(
            user=user or self.user, date=dt.date(2026, 11, day), note=note, region=self.region
        )

    def test_requires_login(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(URL).status_code, 401)

    def test_feature_card_has_text_but_no_image(self):
        quote = DailyQuote.objects.get(position=9)
        quote.image = png('banner9.png')
        quote.save()
        self.assertEqual(self.get_home()['feature_card'], {
            'title': 'Daily Inspiration',
            'daily_inspiration': 'Quote 9',
            'date': '2026-11-09',
        })

    def test_feature_card_follows_app_language(self):
        DailyQuote.objects.create(position=9, language='es', text='Hola')
        card = self.get_home(HTTP_ACCEPT_LANGUAGE='es-MX')['feature_card']
        self.assertEqual(card['title'], 'Inspiración del día')
        self.assertEqual(card['daily_inspiration'], 'Hola')

    def test_only_the_latest_four_memories(self):
        for day in (3, 1, 6, 2, 5, 4):
            self.add_entry(day, f'Note {day}')
        other = User.objects.create_user('other@example.com', 'secret123')
        self.add_entry(8, 'Private', user=other)
        with mock.patch('diary.home._today', return_value=dt.date(2026, 11, 9)):
            memories = self.client.get(URL, {'limit': 10}).json()['data']['memories']
        self.assertEqual([m['note'] for m in memories], ['Note 6', 'Note 5', 'Note 4', 'Note 3'])

    def test_memory_shows_the_background_not_the_users_photo(self):
        entry = self.add_entry(2, 'First steps')
        EntryMedia.objects.create(entry=entry, kind='photo', file=png('mine.png'))
        memory = self.get_home()['memories'][0]
        self.assertEqual(set(memory), {'id', 'date', 'note', 'is_favorite', 'background_image'})
        self.assertIn('eu2', memory['background_image'])

    def test_memories_say_which_days_are_favorites(self):
        self.add_entry(1)
        self.add_entry(2)
        other = User.objects.create_user('other@example.com', 'secret123')
        DayFavorite.objects.create(user=self.user, date=dt.date(2026, 11, 1))
        DayFavorite.objects.create(user=other, date=dt.date(2026, 11, 2))
        self.assertEqual([m['is_favorite'] for m in self.get_home()['memories']], [False, True])

    def test_without_content(self):
        RegionPhoto.objects.all().delete()
        DailyQuote.objects.all().delete()
        data = self.get_home()
        self.assertEqual(data['memories'], [])
        self.assertEqual(data['feature_card']['daily_inspiration'], '')
