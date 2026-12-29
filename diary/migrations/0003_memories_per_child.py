"""Every child has a diary of its own. What was written until now goes to the
first child of the account."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models import OuterRef, Subquery

import diary.models


def give_to_first_children(apps, schema_editor):
    Child = apps.get_model('accounts', 'Child')
    DiaryEntry = apps.get_model('diary', 'DiaryEntry')
    DayFavorite = apps.get_model('diary', 'DayFavorite')
    children = Child.objects.filter(user=OuterRef('user')).order_by('order', 'id')
    DiaryEntry.objects.update(child=Subquery(children.values('id')[:1]))
    # The heart of a day with a memory was shown on that memory. The others are of
    # the day's inspiration.
    memories = DiaryEntry.objects.filter(user=OuterRef('user'), date=OuterRef('date'))
    DayFavorite.objects.update(child=Subquery(memories.values('child')[:1]))


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0004_child_photo_and_birthday'),
        ('content', '0008_faq_answers'),
        ('diary', '0002_delete_empty_memories'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='dayfavorite',
            options={'ordering': ['-date', 'child__order', 'id']},
        ),
        migrations.AlterUniqueTogether(name='dayfavorite', unique_together=set()),
        migrations.AlterUniqueTogether(name='diaryentry', unique_together=set()),
        migrations.AddField(
            model_name='dayfavorite',
            name='child',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='favorites', to='accounts.child'),
        ),
        migrations.AddField(
            model_name='diaryentry',
            name='child',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='entries', to='accounts.child'),
        ),
        migrations.RunPython(give_to_first_children, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='entrymedia',
            name='file',
            field=models.FileField(upload_to=diary.models.entry_file_path),
        ),
        migrations.AddConstraint(
            model_name='dayfavorite',
            constraint=models.UniqueConstraint(fields=('child', 'date'), name='one_heart_per_child_and_day'),
        ),
        migrations.AddConstraint(
            model_name='dayfavorite',
            constraint=models.UniqueConstraint(condition=models.Q(('child', None)), fields=('user', 'date'), name='one_heart_per_inspiration'),
        ),
        migrations.AddConstraint(
            model_name='diaryentry',
            constraint=models.UniqueConstraint(fields=('child', 'date'), name='one_entry_per_child_and_day'),
        ),
        migrations.AddConstraint(
            model_name='diaryentry',
            constraint=models.UniqueConstraint(condition=models.Q(('child', None)), fields=('user', 'date'), name='one_entry_per_day_without_child'),
        ),
    ]
