from importlib import import_module
from unittest import mock

from django.apps import apps
from django.db import connection
from django.test import TestCase

from content.management.commands.seed_content import FAQS, PAGES

from .models import Faq, Page
from .spanish import FAQS_ES

migration = import_module('content.migrations.0008_faq_answers')
per_child = import_module('content.migrations.0009_faq_memory_per_child')
new_plans = import_module('content.migrations.0010_basic_silver_gold')


class FaqAnswerTests(TestCase):
    def update(self):
        for change in (migration.update_answers, per_child.update_answer, new_plans.update_texts):
            change(apps, mock.Mock(connection=connection))

    def test_every_earlier_answer_becomes_the_new_one(self):
        new = dict(FAQS)
        for question, english, english_after, spanish, _ in migration.CHANGED:
            # A new server starts with the same texts.
            new_english, new_spanish = new[question], FAQS_ES[question][1]
            for old in (*english, english_after):
                faq = Faq.objects.create(question=question, answer=old, answer_es=spanish)
                self.update()
                faq.refresh_from_db()
                self.assertEqual((faq.answer, faq.answer_es), (new_english, new_spanish))

    def test_an_answer_changed_by_hand_stays(self):
        question, english, _, _, _ = migration.CHANGED[0]
        new_spanish = per_child.SPANISH[1]
        mine = Faq.objects.create(question=question, answer='My own words.', answer_es=migration.CHANGED[0][3])
        other = Faq.objects.create(question='Another question?', answer=english[0])
        self.update()
        mine.refresh_from_db(), other.refresh_from_db()
        self.assertEqual((mine.answer, mine.answer_es, other.answer), ('My own words.', new_spanish, english[0]))

    def test_the_terms_name_the_new_plans(self):
        old = PAGES['terms']['body']
        for before, after in new_plans.TERMS:
            self.assertIn(after, old)
            old = old.replace(after, before)
        page = Page.objects.create(slug='terms', title='Terms', body=f'{old}\n\nMy own words.')
        self.update()
        page.refresh_from_db()
        self.assertEqual(page.body, PAGES['terms']['body'] + '\n\nMy own words.')
        for old in ('Free plan', 'Monthly', 'Yearly'):
            self.assertNotIn(old, page.body)

    def test_nothing_describes_the_old_app(self):
        for text in [a for _, a in FAQS] + [a for _, a in FAQS_ES.values()]:
            for old in ('+ button', 'botón +', 'Memories tab', 'More', 'Más →', 'tap Save', 'toca Guardar', 'Monthly', 'Mensual', 'Yearly', 'Anual',
                        '5 minutes', '5 minutos', 'as many children', 'todos los que quieras'):
                self.assertNotIn(old, text)
