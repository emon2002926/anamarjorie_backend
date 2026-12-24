from importlib import import_module
from unittest import mock

from django.apps import apps
from django.db import connection
from django.test import TestCase

from content.management.commands.seed_content import FAQS

from .models import Faq
from .spanish import FAQS_ES

migration = import_module('content.migrations.0008_faq_answers')


class FaqAnswerTests(TestCase):
    def update(self):
        migration.update_answers(apps, mock.Mock(connection=connection))

    def test_every_earlier_answer_becomes_the_new_one(self):
        new = dict(FAQS)
        for question, english, new_english, spanish, new_spanish in migration.CHANGED:
            # A new server starts with the same texts.
            self.assertEqual((new_english, new_spanish), (new[question], FAQS_ES[question][1]))
            for old in english:
                faq = Faq.objects.create(question=question, answer=old, answer_es=spanish)
                self.update()
                faq.refresh_from_db()
                self.assertEqual((faq.answer, faq.answer_es), (new_english, new_spanish))

    def test_an_answer_changed_by_hand_stays(self):
        question, english, _, _, new_spanish = migration.CHANGED[0]
        mine = Faq.objects.create(question=question, answer='My own words.', answer_es=migration.CHANGED[0][3])
        other = Faq.objects.create(question='Another question?', answer=english[0])
        self.update()
        mine.refresh_from_db(), other.refresh_from_db()
        self.assertEqual((mine.answer, mine.answer_es, other.answer), ('My own words.', new_spanish, english[0]))

    def test_nothing_describes_the_old_app(self):
        for text in [a for _, a in FAQS] + [a for _, a in FAQS_ES.values()]:
            for old in ('More', 'Más →', 'tap Save', 'toca Guardar', 'Monthly', 'Mensual', 'Yearly', 'Anual'):
                self.assertNotIn(old, text)
