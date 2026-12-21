from django.db import migrations


def rename_region(apps, schema_editor):
    regions = apps.get_model('content', 'Region').objects.using(schema_editor.connection.alias)
    regions.filter(name='South America').update(name='Serenity')


class Migration(migrations.Migration):
    dependencies = [('content', '0004_dailyquote_language_alter_dailyquote_position_and_more')]
    operations = [migrations.RunPython(rename_region)]
