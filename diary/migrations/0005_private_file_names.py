"""Own backgrounds, and diary files from before 0003, kept the name they had on the phone,
which could be guessed. All get a new one: nobody can tell for sure which are old."""

from django.db import migrations, models

import diary.models
from common.private_names import rename_all


def rename(apps, schema_editor):
    rename_all(apps.get_model('diary', 'UserBackground'), 'image')
    rename_all(apps.get_model('diary', 'EntryMedia'), 'file')


class Migration(migrations.Migration):

    dependencies = [
        ('diary', '0004_media_size_and_length'),
    ]

    operations = [
        migrations.AlterField(
            model_name='userbackground',
            name='image',
            field=models.ImageField(upload_to=diary.models.background_path),
        ),
        migrations.RunPython(rename, migrations.RunPython.noop),
    ]
