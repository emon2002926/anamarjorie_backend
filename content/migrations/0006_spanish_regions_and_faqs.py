from django.db import migrations, models

from content.spanish import FAQS_ES, REGIONS_ES


def fill_spanish(apps, schema_editor):
    """Only fills texts that are still empty; anything else keeps showing in English."""
    alias = schema_editor.connection.alias
    for name, name_es in REGIONS_ES.items():
        apps.get_model('content', 'Region').objects.using(alias).filter(name=name, name_es='').update(name_es=name_es)
    for question, (question_es, answer_es) in FAQS_ES.items():
        apps.get_model('content', 'Faq').objects.using(alias).filter(
            question=question, question_es='', answer_es=''
        ).update(question_es=question_es, answer_es=answer_es)


class Migration(migrations.Migration):
    dependencies = [('content', '0005_rename_south_america_to_serenity')]
    operations = [
        migrations.AddField(
            model_name='region', name='name_es',
            field=models.CharField('name (Spanish)', blank=True, max_length=60),
        ),
        migrations.AddField(
            model_name='faq', name='question_es',
            field=models.CharField('question (Spanish)', blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='faq', name='answer_es',
            field=models.TextField('answer (Spanish)', blank=True),
        ),
        migrations.RunPython(fill_spanish, migrations.RunPython.noop),
    ]
