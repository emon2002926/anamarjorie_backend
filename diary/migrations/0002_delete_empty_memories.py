from django.db import migrations


def delete_empty(apps, schema_editor):
    """Days left without a note and files when their last photo was removed."""
    apps.get_model('diary', 'DiaryEntry').objects.filter(note='', media__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [('diary', '0001_initial')]

    operations = [migrations.RunPython(delete_empty, migrations.RunPython.noop)]
