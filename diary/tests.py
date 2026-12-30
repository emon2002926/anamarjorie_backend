import datetime as dt
import re
from importlib import import_module
from unittest import mock

from django.apps import apps

from accounts.models import Plan, User
from common.testing import MediaTestCase, png
from content.models import DailyQuote, InspirationPhoto, Region, RegionPhoto

from .models import DiaryEntry, EntryMedia, UserBackground

API = '/api/v1'


class DiaryTests(MediaTestCase):
    def setUp(self):
        self.europe = Region.objects.create(name='Europe')
        self.asia = Region.objects.create(name='Asia')
        for pos in range(1, 31):
            RegionPhoto.objects.create(region=self.europe, position=pos, image=png(f'eu{pos}.png'))
            RegionPhoto.objects.create(region=self.asia, position=pos, image=png(f'as{pos}.png'))
        for pos in range(1, 31):
            DailyQuote.objects.create(position=pos, text=f'Quote {pos}')
        self.user = User.objects.create_user('mama@example.com', 'secret-mama-1', region=self.europe)
        self.client.force_authenticate(self.user)

    def fake_today(self, date):
        return mock.patch('diary.api._today', return_value=date)

    def test_account_deletion_removes_original_media_after_commit(self):
        entry = DiaryEntry.objects.create(user=self.user, date=dt.date(2026, 11, 1))
        photo = EntryMedia.objects.create(entry=entry, kind='photo', file=png())
        storage, name = photo.file.storage, photo.file.name
        with self.captureOnCommitCallbacks(execute=True):
            self.user.delete()
            self.assertTrue(storage.exists(name))
        self.assertFalse(storage.exists(name))

    def test_local_midnight_for_day_reads_and_writes(self):
        now = dt.datetime(2026, 11, 1, 22, tzinfo=dt.timezone.utc)
        with mock.patch('django.utils.timezone.now', return_value=now):
            headers = {'HTTP_X_UTC_OFFSET_MINUTES': '330'}
            self.assertEqual(self.client.get(f'{API}/today', **headers).json()['data']['date'],
                             '2026-11-02')
            url = f'{API}/entries/2026-11-02'
            self.assertEqual(self.client.put(url, {'note': 'today'}, format='json', **headers).status_code, 201)
            self.assertEqual(self.client.put(url, {'note': 'tomorrow'}, format='json').status_code, 400)

    def test_rotation_by_day_of_month(self):
        day1 = self.client.get(f'{API}/days/2026-11-01').json()['data']
        day1_next_month = self.client.get(f'{API}/days/2026-10-01').json()['data']
        day31 = self.client.get(f'{API}/days/2026-10-31').json()['data']
        self.assertEqual(day1['quote'], 'Quote 1')
        self.assertIn('eu1', day1['background_url'])
        self.assertEqual(day1['background_url'], day1_next_month['background_url'])
        # 30 photos → the 31st wraps to photo 1
        self.assertEqual(day31['quote'], 'Quote 1')
        self.assertIn('eu1', day31['background_url'])

    def test_home_banner_follows_app_language(self):
        url = f'{API}/days/2026-11-03'
        spanish = {'HTTP_ACCEPT_LANGUAGE': 'es-MX'}
        self.assertEqual(self.client.get(url, **spanish).json()['data']['quote'], 'Quote 3')
        DailyQuote.objects.create(position=3, language='es', text='Hola', image=png('hola.png'))
        day = self.client.get(url, **spanish).json()['data']
        self.assertEqual(day['quote'], 'Hola')
        self.assertIn('hola.png', day['banner_url'])
        # One Spanish quote changes only its own day.
        self.assertEqual(self.client.get(f'{API}/days/2026-11-04', **spanish).json()['data']['quote'], 'Quote 4')
        self.assertEqual(self.client.get(url).json()['data']['quote'], 'Quote 3')

    def test_banner_is_empty_without_a_custom_image(self):
        day = self.client.get(f'{API}/days/2026-11-03').json()['data']
        self.assertTrue(day['background_url'])
        self.assertFalse(day['banner_url'])

    def test_spanish_backgrounds_with_english_fallback(self):
        url = f'{API}/days/2026-11-03'
        es = {'HTTP_ACCEPT_LANGUAGE': 'es-MX,es;q=0.9'}
        # No Spanish photos yet → English ones are used.
        self.assertIn('eu3', self.client.get(url, **es).json()['data']['background_url'])
        RegionPhoto.objects.create(region=self.europe, language='es', position=3, image=png('es3.png'))
        self.assertIn('es3', self.client.get(url, **es).json()['data']['background_url'])
        # Other languages and the default stay on the English photo.
        self.assertIn('eu3', self.client.get(url).json()['data']['background_url'])
        self.assertIn('eu3', self.client.get(url, HTTP_ACCEPT_LANGUAGE='fr').json()['data']['background_url'])

    def test_each_day_has_its_own_background_in_a_partly_filled_language(self):
        es = {'HTTP_ACCEPT_LANGUAGE': 'es'}
        RegionPhoto.objects.create(region=self.europe, language='es', position=1, image=png('es1.png'))
        RegionPhoto.objects.create(region=self.europe, language='es', position=3, image=png('es3.png'))

        def names(**headers):
            days = self.client.get(f'{API}/inspirations', {'month': '2026-10'}, **headers).json()['data']
            return [d['background_url'].rsplit('/', 1)[-1] for d in reversed(days)]

        with self.fake_today(dt.date(2026, 11, 4)):
            spanish, english = names(**es), names()
        self.assertEqual(len(spanish), 31)
        # One Spanish photo is not repeated over the month: other days use their English photo.
        self.assertTrue(spanish[2].startswith('es3'))
        self.assertTrue(spanish[1].startswith('eu2'))
        self.assertTrue(spanish[29].startswith('eu30'))
        self.assertEqual(len(set(spanish[:30])), 30)
        self.assertEqual(len(set(english[:30])), 30)
        # Day 31 has no photo in any language → wraps to day 1 of the same language.
        self.assertEqual(spanish[30], spanish[0])
        self.assertEqual(english[30], english[0])

    def inspiration_backgrounds(self, **headers):
        """The file names of the November pages, day 1 first."""
        with self.fake_today(dt.date(2026, 11, 30)):
            days = self.client.get(f'{API}/inspirations', {'month': '2026-11'}, **headers).json()['data']
        # A name that was used before gets an ending: eu1_a8Xk2.png
        return [re.split('[_.]', d['background_url'].rsplit('/', 1)[-1])[0] for d in reversed(days)]

    def test_inspiration_pages_have_their_own_backgrounds(self):
        # A photo of another region changes nothing.
        InspirationPhoto.objects.create(region=self.asia, position=3, image=png('asia-insp3.png'))
        self.assertEqual(self.inspiration_backgrounds()[:3], ['eu1', 'eu2', 'eu3'])

        InspirationPhoto.objects.create(region=self.europe, position=1, image=png('insp1.png'))
        InspirationPhoto.objects.create(region=self.europe, position=3, image=png('insp3.png'))
        InspirationPhoto.objects.create(region=self.europe, language='es', position=3, image=png('insp3es.png'))
        # Only the days with a photo change; the others keep their memory background.
        self.assertEqual(self.inspiration_backgrounds()[:5], ['insp1', 'eu2', 'insp3', 'eu4', 'eu5'])
        spanish = self.inspiration_backgrounds(HTTP_ACCEPT_LANGUAGE='es')
        self.assertEqual(spanish[:3], ['insp1', 'eu2', 'insp3es'])

        self.user.region = self.asia
        self.user.save()
        self.assertEqual(self.inspiration_backgrounds()[:4], ['as1', 'as2', 'asia-insp3', 'as4'])

    def test_inspiration_photos_stay_on_the_inspiration_page(self):
        InspirationPhoto.objects.create(region=self.europe, position=5, image=png('insp5.png'))
        self.client.put(f'{API}/entries/2026-11-05', {'note': 'Hola'}, format='json')
        self.client.post(f'{API}/favorites', {'date': '2026-11-05'}, format='json')
        with self.fake_today(dt.date(2026, 11, 5)):
            page = self.client.get(f'{API}/inspirations').json()['data'][0]
        self.assertIn('insp5', page['background_url'])
        day = self.client.get(f'{API}/days/2026-11-05').json()['data']
        listed = self.client.get(f'{API}/entries', {'month': '2026-11'}).json()['data'][0]
        favorite = self.client.get(f'{API}/favorites').json()['data'][0]
        home = self.client.get(f'{API}/home').json()['data']['memories'][0]
        for url in (page['entry']['background_url'], day['background_url'], listed['background_url'],
                    favorite['background_url'], home['background_image']):
            self.assertIn('eu5', url)

    def test_inspiration_photo_wins_over_the_users_own_background(self):
        self.user.plan = Plan.SILVER
        self.user.save()
        self.assertEqual(self.inspiration_backgrounds()[0], 'eu1')
        UserBackground.objects.create(user=self.user, position=1, image=png('mine1.png'))
        self.assertNotEqual(self.inspiration_backgrounds()[0], 'eu1')  # the user's own
        InspirationPhoto.objects.create(region=self.europe, position=1, image=png('insp1.png'))
        self.assertEqual(self.inspiration_backgrounds()[0], 'insp1')

    def test_saved_memories_follow_the_current_region(self):
        self.client.put(f'{API}/entries/2026-11-05', {'note': 'Hola'}, format='json')
        self.client.post(f'{API}/favorites', {'date': '2026-11-05'}, format='json')
        self.user.region = self.asia
        self.user.save()
        old = self.client.get(f'{API}/days/2026-11-05').json()['data']
        new = self.client.get(f'{API}/days/2026-11-06').json()['data']
        listed = self.client.get(f'{API}/entries', {'month': '2026-11'}).json()['data'][0]
        favorite = self.client.get(f'{API}/favorites').json()['data'][0]
        home = self.client.get(f'{API}/home').json()['data']['memories'][0]
        for url in (old['background_url'], old['entry']['background_url'], listed['background_url'],
                    favorite['background_url'], home['background_image']):
            self.assertIn('as5', url)
        self.assertIn('as6', new['background_url'])
        self.assertEqual(old['entry']['note'], 'Hola')

    def test_paid_user_own_backgrounds_win(self):
        self.user.plan = Plan.SILVER
        self.user.save()
        own = UserBackground.objects.create(user=self.user, position=3, image=png('mine3.png'))
        day = self.client.get(f'{API}/days/2026-11-03').json()['data']
        self.assertIn(own.image.name, day['background_url'])

    def test_own_backgrounds_require_paid_plan(self):
        res = self.client.post(f'{API}/me/backgrounds', {'position': 1, 'image': png()}, format='multipart')
        self.assertEqual(res.status_code, 403)

    def test_basic_plan_media_limits(self):
        url = f'{API}/entries/2026-11-05/media'
        first = self.client.post(url, {'kind': 'photo', 'file': png('a.png')}, format='multipart')
        self.assertEqual(first.status_code, 201)
        self.assertEqual(len(first.json()['data']['media']), 1)
        self.assertTrue(first.json()['data']['cover_url'])

        second = self.client.post(url, {'kind': 'photo', 'file': png('b.png')}, format='multipart')
        self.assertEqual(second.status_code, 403)
        self.assertIn('1 photo per day', second.json()['message'])

        video = self.client.post(f'{API}/entries/2026-11-06/media', {
            'kind': 'video', 'file': png('c.mp4'),
        }, format='multipart')
        self.assertEqual(video.status_code, 403)
        # a rejected upload must not leave an empty entry behind
        self.assertEqual(self.client.get(f'{API}/entries/2026-11-06').status_code, 404)

    def test_audio_upload_limit_and_type_checks(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        def m4a(name='voice.m4a', content_type='audio/mp4'):
            return SimpleUploadedFile(name, b'\x00\x00\x00\x18ftypM4A fake-audio-bytes', content_type=content_type)

        url = f'{API}/entries/2026-11-07/media'
        first = self.client.post(url, {'kind': 'audio', 'file': m4a()}, format='multipart')
        self.assertEqual(first.status_code, 201)
        media = first.json()['data']['media']
        self.assertEqual([m['kind'] for m in media], ['audio'])
        self.assertTrue(media[0]['url'].endswith('.m4a'))
        # audio never becomes the memory's cover photo
        self.assertEqual(first.json()['data']['cover_url'], '')

        # the Basic plan allows one voice memory per day
        second = self.client.post(url, {'kind': 'audio', 'file': m4a('b.m4a')}, format='multipart')
        self.assertEqual(second.status_code, 403)
        self.assertIn('1 audio per day', second.json()['message'])

        # a non-audio file is refused as audio, and leaves nothing behind
        bad = self.client.post(f'{API}/entries/2026-11-08/media', {
            'kind': 'audio', 'file': png('not-audio.png'),
        }, format='multipart')
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.client.get(f'{API}/entries/2026-11-08').status_code, 404)

        # deleting it frees the slot
        self.client.delete(f"{API}/media/{media[0]['id']}")
        again = self.client.post(url, {'kind': 'audio', 'file': m4a('c.m4a')}, format='multipart')
        self.assertEqual(again.status_code, 201)

    def test_paid_plan_allows_more_photos(self):
        self.user.plan = Plan.SILVER
        self.user.save()
        url = f'{API}/entries/2026-11-05/media'
        for i in range(5):
            self.assertEqual(self.client.post(url, {'kind': 'photo', 'file': png(f'{i}.png')}, format='multipart').status_code, 201)
        self.assertEqual(self.client.post(url, {'kind': 'photo', 'file': png('x.png')}, format='multipart').status_code, 403)

    def test_cannot_write_future_days(self):
        with self.fake_today(dt.date(2026, 11, 10)):
            res = self.client.put(f'{API}/entries/2026-11-11', {'note': 'x'}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_entries_by_month_and_media_delete(self):
        self.client.put(f'{API}/entries/2026-10-30', {'note': 'Oct'}, format='json')
        res = self.client.post(f'{API}/entries/2026-11-02/media', {'kind': 'photo', 'file': png()}, format='multipart')
        media_id = res.json()['data']['media'][0]['id']
        nov = self.client.get(f'{API}/entries', {'month': '2026-11'}).json()['data']
        self.assertEqual([e['date'] for e in nov], ['2026-11-02'])
        res = self.client.delete(f'{API}/media/{media_id}')
        self.assertEqual(res.json()['data']['media'], [])

    def month(self):
        return [e['date'] for e in self.client.get(f'{API}/entries', {'month': '2026-11'}).json()['data']]

    def add(self, day, kind='photo'):
        res = self.client.post(f'{API}/entries/{day}/media', {'kind': kind, 'file': png()}, format='multipart')
        return res.json()['data']['media'][-1]['id']

    def test_a_memory_goes_when_nothing_is_left_in_it(self):
        day = '2026-11-02'
        self.client.post(f'{API}/favorites', {'date': day}, format='json')
        res = self.client.delete(f'{API}/media/{self.add(day)}')
        self.assertEqual((res.status_code, res.json()['data']['date'], res.json()['data']['note']), (200, day, ''))
        self.assertTrue(res.json()['data']['background_url'])
        self.assertEqual(self.month(), [])
        self.assertIsNone(self.client.get(f'{API}/days/{day}').json()['data']['entry'])
        self.assertEqual(len(self.client.get(f'{API}/favorites').json()['data']), 1)
        # The day can be used again.
        self.client.put(f'{API}/entries/{day}', {'note': 'Again'}, format='json')
        self.assertEqual(self.month(), [day])

    def test_a_memory_stays_while_something_is_left_in_it(self):
        User.objects.filter(pk=self.user.pk).update(plan=Plan.SILVER)
        self.user.refresh_from_db()
        first, _ = self.add('2026-11-02'), self.add('2026-11-02')
        self.client.delete(f'{API}/media/{first}')
        self.client.put(f'{API}/entries/2026-11-03', {'note': 'Text'}, format='json')
        self.client.delete(f"{API}/media/{self.add('2026-11-03')}")
        self.assertEqual(self.month(), ['2026-11-03', '2026-11-02'])
        # Clearing the note keeps the photo.
        self.client.put(f'{API}/entries/2026-11-02', {'note': ''}, format='json')
        self.assertEqual(self.month(), ['2026-11-03', '2026-11-02'])

    def test_clearing_the_only_note_removes_the_memory(self):
        url = f'{API}/entries/2026-11-02'
        self.client.put(url, {'note': 'Text'}, format='json')
        res = self.client.put(url, {'note': '  '}, format='json')
        self.assertEqual((res.status_code, res.json()['data']['media'], self.month()), (200, [], []))
        self.assertEqual(self.client.put(url, {'note': ''}, format='json').status_code, 200)
        self.assertEqual(self.month(), [])

    def test_empty_memories_from_before_are_removed(self):
        for day, note in ((1, ''), (2, 'Text'), (3, '')):
            entry = DiaryEntry.objects.create(user=self.user, date=dt.date(2026, 11, day), note=note)
        EntryMedia.objects.create(entry=entry, kind='photo', file=png())
        import_module('diary.migrations.0002_delete_empty_memories').delete_empty(apps, None)
        self.assertEqual(self.month(), ['2026-11-03', '2026-11-02'])

    def test_favorites_and_inspirations(self):
        self.client.post(f'{API}/favorites', {'date': '2026-11-03'}, format='json')
        self.client.post(f'{API}/favorites', {'date': '2026-11-03'}, format='json')  # idempotent
        favs = self.client.get(f'{API}/favorites').json()['data']
        self.assertEqual(len(favs), 1)
        self.assertTrue(favs[0]['is_favorite'])

        with self.fake_today(dt.date(2026, 11, 4)):
            pages = self.client.get(f'{API}/inspirations', {'month': '2026-11'}).json()['data']
        self.assertEqual([p['date'] for p in pages], ['2026-11-04', '2026-11-03', '2026-11-02', '2026-11-01'])
        self.assertTrue(pages[1]['is_favorite'])

        self.client.delete(f'{API}/favorites/2026-11-03')
        self.assertEqual(self.client.get(f'{API}/favorites').json()['data'], [])

    def test_other_users_media_is_hidden(self):
        res = self.client.post(f'{API}/entries/2026-11-02/media', {'kind': 'photo', 'file': png()}, format='multipart')
        media_id = res.json()['data']['media'][0]['id']
        other = User.objects.create_user('other@example.com', 'secret-mama-1')
        self.client.force_authenticate(other)
        self.assertEqual(self.client.delete(f'{API}/media/{media_id}').status_code, 404)
