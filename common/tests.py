import re
from pathlib import Path

from django.conf import settings
from django.core import mail
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import override_settings

from accounts.models import User
from common.testing import MediaTestCase, png
from content.management.commands.seed_content import FAQS
from content.models import Faq, Region
from content.spanish import FAQS_ES

from .i18n import SPANISH

API = '/api/v1'
ES = {'HTTP_ACCEPT_LANGUAGE': 'es-MX,es;q=0.9'}


class SpanishApiTests(MediaTestCase):
    def setUp(self):
        self.region = Region.objects.create(name='Europe', name_es='Europa')
        self.user = User.objects.create_user('mama@example.com', 'secret-mama-1', region=self.region)

    def message(self, res):
        return res.json()['message']

    def test_errors_and_emails_follow_the_app_language(self):
        body = {'email': 'mama@example.com', 'password': 'nope'}
        spanish = self.client.post(f'{API}/auth/login', body, format='json', **ES)
        self.assertEqual(self.message(spanish), 'El correo o la contraseña no son correctos.')
        # The language does not stick to the next request.
        self.assertEqual(self.message(self.client.post(f'{API}/auth/login', body, format='json')),
                         'Invalid email or password.')

        res = self.client.post(f'{API}/auth/register/send-code', {'email': 'new@example.com'}, format='json', **ES)
        self.assertIn('Enviamos un código', self.message(res))
        self.assertEqual(mail.outbox[-1].subject, 'Verifica tu correo para Diario de Mamá')
        self.assertRegex(mail.outbox[-1].body, r'es \d{5}\.\n\nVence en 15 minutos')
        self.client.post(f'{API}/auth/forgot-password', {'email': 'mama@example.com'}, format='json')
        self.assertRegex(mail.outbox[-1].body, r'code is \d{5}\.\n\nIt expires in 15 minutes')

    def test_field_errors_and_plan_limits(self):
        self.client.force_authenticate(self.user)
        res = self.client.patch(f'{API}/me', {'full_name': ''}, format='json', **ES)
        self.assertRegex(self.message(res), r'^Nombre completo: Este campo')
        url = f'{API}/entries/2026-11-05/media'
        self.client.post(url, {'kind': 'photo', 'file': png('a.png')}, format='multipart', **ES)
        second = self.client.post(url, {'kind': 'photo', 'file': png('b.png')}, format='multipart', **ES)
        self.assertEqual(self.message(second), 'El plan Básico permite 1 foto por día.')
        video = self.client.post(url, {'kind': 'video', 'file': png('c.mp4')}, format='multipart', **ES)
        self.assertEqual(self.message(video), 'Los recuerdos en video no están incluidos en el plan Básico.')

    def test_the_field_is_named_only_where_the_message_needs_it(self):
        self.client.force_authenticate(self.user)
        url = f'{API}/auth/change-password'
        wrong = {'old_password': 'wrong-mama-1', 'new_password': 'another-mama-2'}
        self.assertEqual(self.message(self.client.post(url, wrong, format='json')),
                         'Your current password is incorrect.')
        self.assertEqual(self.message(self.client.post(url, wrong, format='json', **ES)),
                         'Tu contraseña actual no es correcta.')
        short = {'old_password': 'secret-mama-1', 'new_password': 'k7#'}
        self.assertRegex(self.message(self.client.post(url, short, format='json')), r'^This password is too short')
        missing = {'old_password': 'secret-mama-1'}
        self.assertEqual(self.message(self.client.post(url, missing, format='json')),
                         'New password: This field is required.')

        code = {'full_name': 'New', 'email': 'new@example.com', 'password': 'secret-mama-1', 'code': '00000'}
        res = self.client.post(f'{API}/auth/register', code, format='json')
        self.assertEqual(self.message(res), 'Invalid or expired verification code.')
        # The app still gets the field the message is about.
        self.assertEqual(res.json()['errors'], {'code': ['Invalid or expired verification code.']})

    def test_region_names_and_faqs(self):
        Faq.objects.create(question='Why?', answer='Because.', question_es='¿Por qué?', answer_es='Porque sí.')
        Faq.objects.create(question='How?', answer='Like this.', question_es='¿Cómo?', order=1)
        region = self.client.get(f'{API}/regions', **ES).json()['data'][0]
        self.assertEqual((region['name'], region['display_name']), ('Europe', 'Europa'))
        self.assertEqual(self.client.get(f'{API}/regions').json()['data'][0]['display_name'], 'Europe')
        faqs = self.client.get(f'{API}/faqs', **ES).json()['data']
        self.assertEqual([(f['question'], f['answer']) for f in faqs],
                         [('¿Por qué?', 'Porque sí.'), ('How?', 'Like this.')])
        self.assertEqual(self.client.get(f'{API}/faqs').json()['data'][0]['question'], 'Why?')
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get(f'{API}/me', **ES).json()['data']['region']['display_name'], 'Europa')

    def test_admin_panel_stays_in_english(self):
        res = self.client.post('/api/admin/auth/login', {'email': 'a@b.c', 'password': 'x'}, format='json', **ES)
        self.assertEqual(res.json()['error'], 'Invalid email or password.')

    def test_starter_faqs_are_all_translated(self):
        self.assertEqual([q for q, _ in FAQS], list(FAQS_ES))

    def test_every_api_message_has_spanish(self):
        """A new message without Spanish would show in English in the Spanish app."""
        found = set()
        for path in ('accounts/api.py', 'accounts/serializers.py', 'accounts/emails.py',
                     'content/api.py', 'diary/api.py', 'billing/api.py', 'billing/apple.py'):
            code = re.sub(r'""".*?"""', '', (Path(settings.BASE_DIR) / path).read_text(), flags=re.S)
            found |= set(re.findall(r"""['"]([A-Z{][^'"\n]*[a-z}][^'"\n]*\.)['"]""", code))
        found -= {m for m in found if '{kind}.' in m}  # one entry per kind instead
        missing = sorted(m for m in found if m not in SPANISH and not any(m in key for key in SPANISH))
        self.assertEqual(missing, [])


class MediaRangeTests(MediaTestCase):
    def setUp(self):
        self.data = bytes(range(256)) * 1000
        self.url = '/media/' + default_storage.save('entries/clip.mp4', ContentFile(self.data))

    def get(self, value, **headers):
        res = self.client.get(self.url, HTTP_RANGE=value, **headers)
        return res, b''.join(res.streaming_content) if res.streaming else res.content

    def test_whole_file_says_parts_are_possible(self):
        res = self.client.get(self.url)
        self.assertEqual((res.status_code, res['Accept-Ranges']), (200, 'bytes'))
        self.assertEqual(b''.join(res.streaming_content), self.data)

    def test_parts(self):
        size = len(self.data)
        for value, start, end in (('bytes=0-1', 0, 1), ('bytes=100-', 100, size - 1), ('bytes=-500', size - 500, size - 1),
                                  (f'bytes=10-{size * 2}', 10, size - 1)):
            res, body = self.get(value)
            self.assertEqual(res.status_code, 206, value)
            self.assertEqual(res['Content-Range'], f'bytes {start}-{end}/{size}')
            self.assertEqual(int(res['Content-Length']), len(body))
            self.assertEqual(body, self.data[start:end + 1])
            self.assertEqual((res['Content-Type'], res['Cache-Control']), ('video/mp4', 'private, no-cache'))

    def test_impossible_and_unusual_ranges(self):
        self.assertEqual(self.get(f'bytes={len(self.data)}-')[0].status_code, 416)
        for value in ('bytes=-', 'lines=1-2', 'bytes=0-1,5-6', ''):
            self.assertEqual(self.get(value)[0].status_code, 200, value)
        # The file changed since the first part: start over with the whole file.
        self.assertEqual(self.get('bytes=5-9', HTTP_IF_RANGE='Mon, 01 Jan 2001 00:00:00 GMT')[0].status_code, 200)
        self.assertEqual(self.client.get('/media/none.mp4', HTTP_RANGE='bytes=0-1').status_code, 404)


@override_settings(CORS_ALLOWED_ORIGINS=['https://panel.example'])
class MediaForThePanelTests(MediaTestCase):
    def test_only_the_admin_panel_may_read_the_colours_of_a_picture(self):
        url = f"/media/{default_storage.save('regions/photo.png', png())}"
        allowed = self.client.get(url, HTTP_ORIGIN='https://panel.example')
        self.assertEqual(allowed['Access-Control-Allow-Origin'], 'https://panel.example')
        other = self.client.get(url, HTTP_ORIGIN='https://other.example')
        self.assertNotIn('Access-Control-Allow-Origin', other)
