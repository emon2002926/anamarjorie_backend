"""Profile photos kept the name they had on the phone, which could be guessed."""

from django.db import migrations, models

import accounts.models
from common.private_names import rename_all


def rename(apps, schema_editor):
    rename_all(apps.get_model('accounts', 'User'), 'avatar')


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0005_basic_silver_gold'),
    ]

    operations = [
        migrations.AlterField(
            model_name='user',
            name='avatar',
            field=models.ImageField(blank=True, upload_to=accounts.models.avatar_path),
        ),
        migrations.RunPython(rename, migrations.RunPython.noop),
    ]
