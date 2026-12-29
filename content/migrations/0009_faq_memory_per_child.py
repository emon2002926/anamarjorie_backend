"""How to write a memory, now that every child has a diary of its own."""

from django.db import migrations

QUESTION = 'How do I write a memory?'
ENGLISH = (
    "Tap the + button on the bottom bar to open today's page, or open any day from the Memories tab. Type your note, and add photos, videos, or audio with the buttons at the bottom of the page. Everything is saved by itself.",
    "On Home, tap your child to open their memories. Tap Add New Memory for today's page, or tap the month to open any other day in the calendar. Type your note, and add photos, videos, or audio with the buttons at the bottom of the page. Everything is saved by itself.",
)
SPANISH = (
    'Toca el botón + de la barra inferior para abrir la página de hoy, o abre cualquier día desde la pestaña Recuerdos. Escribe tu nota y añade fotos, videos o audio con los botones de la parte inferior de la página. Todo se guarda solo.',
    'En Inicio, toca a tu hijo o hija para abrir sus recuerdos. Toca Añadir recuerdo para abrir la página de hoy, o toca el mes para abrir cualquier otro día en el calendario. Escribe tu nota y añade fotos, videos o audio con los botones de la parte inferior de la página. Todo se guarda solo.',
)


def update_answer(apps, schema_editor):
    """An answer somebody changed by hand stays as it is."""
    faqs = apps.get_model('content', 'Faq').objects.using(schema_editor.connection.alias)
    faqs.filter(question=QUESTION, answer=ENGLISH[0]).update(answer=ENGLISH[1])
    faqs.filter(question=QUESTION, answer_es=SPANISH[0]).update(answer_es=SPANISH[1])


class Migration(migrations.Migration):
    dependencies = [('content', '0008_faq_answers')]
    operations = [migrations.RunPython(update_answer, migrations.RunPython.noop)]
