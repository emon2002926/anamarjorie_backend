"""The help answers and the Terms page still described the plans before Basic, Silver
and Gold. Only these sentences change: what somebody wrote by hand stays as it is."""

from django.db import migrations

ENGLISH = [
    (
        'Yes. Go to Profile → Children and add as many children as you like.',
        'Yes. Go to Profile → Children to add one. How many children you can have depends on your plan, which you find under Profile → Subscription. Every child has their own memories.',
    ),
    (
        'Recordings can be up to 5 minutes long.',
        'How long a recording can be depends on your plan: you see it before you start.',
    ),
]
SPANISH = [
    (
        'Sí. Ve a Perfil → Hijos y añade todos los que quieras.',
        'Sí. Ve a Perfil → Hijos para añadirlo. Cuántos hijos puedes tener depende de tu plan, que encuentras en Perfil → Suscripción. Cada hijo tiene sus propios recuerdos.',
    ),
    (
        'Las grabaciones pueden durar hasta 5 minutos.',
        'La duración máxima depende de tu plan: la ves antes de empezar.',
    ),
]
TERMS = [
    (
        "Mom's Diary offers a Free plan and paid plans (currently Monthly and Yearly).",
        "Mom's Diary offers a free plan (Basic) and paid plans (currently Silver and Gold).",
    ),
    (
        'but the limits of the Free plan apply to new content.',
        'but the limits of the Basic plan apply to new content.',
    ),
]


def update_texts(apps, schema_editor):
    using = schema_editor.connection.alias
    for faq in apps.get_model('content', 'Faq').objects.using(using).all():
        _replace(faq, 'answer', ENGLISH)
        _replace(faq, 'answer_es', SPANISH)
    for page in apps.get_model('content', 'Page').objects.using(using).filter(slug='terms'):
        _replace(page, 'body', TERMS)


def _replace(row, field, sentences):
    before = text = getattr(row, field)
    for old, new in sentences:
        text = text.replace(old, new)
    if text != before:
        setattr(row, field, text)
        row.save()


class Migration(migrations.Migration):
    dependencies = [('content', '0009_faq_memory_per_child')]
    operations = [migrations.RunPython(update_texts, migrations.RunPython.noop)]
