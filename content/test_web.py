from django.test import TestCase, override_settings

from .models import Faq, Page
from .web import sections


class WebPageTests(TestCase):
    def setUp(self):
        Page.objects.update_or_create(slug='privacy', defaults={
            'title': 'Privacy Policy', 'body': 'Intro.\n\n# Data\n\nWe keep:\n\n- Name\n- <script>x</script>'})

    def test_sections(self):
        self.assertEqual(sections('# A\r\n\r\nOne\ntwo\n- x\n- y'), [
            {'kind': 'heading', 'text': 'A'},
            {'kind': 'text', 'text': 'One two'},
            {'kind': 'list', 'items': ['x', 'y']},
        ])

    def test_legal_page_opens_without_signing_in(self):
        for url in ('/privacy', '/privacy/'):
            response = self.client.get(url)
            self.assertContains(response, '<h2>Data</h2>', html=True)
            self.assertContains(response, '<li>Name</li>', html=True)
            self.assertNotContains(response, '<script>x')

    def test_missing_page(self):
        Page.objects.filter(slug='terms').delete()
        self.assertEqual(self.client.get('/terms').status_code, 404)

    @override_settings(SUPPORT_EMAIL='help@example.com')
    def test_support_shows_the_address_and_active_questions(self):
        Faq.objects.create(question='Shown?', answer='Yes')
        Faq.objects.create(question='Hidden?', answer='No', is_active=False)
        response = self.client.get('/support')
        self.assertContains(response, 'mailto:help@example.com')
        self.assertContains(response, 'Shown?')
        self.assertNotContains(response, 'Hidden?')

    @override_settings(SUPPORT_EMAIL='')
    def test_support_without_an_address(self):
        self.assertNotContains(self.client.get('/support'), 'mailto:')
