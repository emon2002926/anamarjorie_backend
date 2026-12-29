"""The three plans of December 2026 replace the ones before."""

from django.db import migrations, models

NEW_NAMES = {
    'Basic': ['Free'],
    'Silver': ['Standard', 'Premium', 'Monthly', 'Yearly'],
    'Gold': ['Pro'],
}
CHOICES = [('Basic', 'Basic'), ('Silver', 'Silver'), ('Gold', 'Gold')]


def rename_plans(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    for new, earlier in NEW_NAMES.items():
        User.objects.filter(plan__in=earlier).update(plan=new)
        User.objects.filter(test_plan__in=earlier).update(test_plan=new)


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0004_child_photo_and_birthday'),
    ]

    operations = [
        migrations.AlterField(
            model_name='user',
            name='plan',
            field=models.CharField(choices=CHOICES, default='Basic', max_length=10),
        ),
        migrations.AlterField(
            model_name='user',
            name='test_plan',
            field=models.CharField(blank=True, choices=CHOICES, db_default='', default='', max_length=10),
        ),
        migrations.RunPython(rename_plans, migrations.RunPython.noop),
    ]
