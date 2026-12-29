"""The accounts of before December 2026 get the plan that replaced theirs."""

from importlib import import_module

from django.apps import apps
from django.test import TestCase

from .models import EARLIER_PLANS, User

migration = import_module('accounts.migrations.0005_basic_silver_gold')


class NewPlansTests(TestCase):
    def test_every_earlier_plan_has_a_new_one(self):
        self.assertEqual({old: new for new, all_old in migration.NEW_NAMES.items() for old in all_old}, EARLIER_PLANS)

    def test_the_real_and_the_test_plan_are_renamed(self):
        for i, earlier in enumerate(EARLIER_PLANS):
            User.objects.create_user(f'{i}@example.com', 'long-pass-91', plan=earlier)
            User.objects.create_user(f'test{i}@example.com', 'long-pass-91', test_plan=earlier)
        migration.rename_plans(apps, None)
        for i, new in enumerate(EARLIER_PLANS.values()):
            real, test = (User.objects.get(email=f'{who}{i}@example.com') for who in ('', 'test'))
            self.assertEqual((real.plan, real.test_plan), (new, ''))
            self.assertEqual((test.plan, test.test_plan), ('Basic', new))
